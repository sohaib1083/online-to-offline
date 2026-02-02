import multiprocessing
import os
import shlex
import subprocess
import sys
from contextlib import nullcontext
from functools import partial
from pathlib import Path
from typing import Annotated, Literal

import anyio
import pydantic
import typer
from rich import print

from pm_env.check_permissions import check_scoring_data_permissions
from pm_env.schemas.evaluation_run_config import EvaluationRunConfig
from pm_env.schemas.http_mcp_server_config import HttpMcpServerConfig
from pm_env.schemas.transcript import Event as TaskEvent
from pm_env.tasks import get_tasks
from pm_env.transcript_streaming.stream_transcript_to_mongodb import (
    stream_transcript_to_mongodb,
)
from pm_env.transcript_streaming.stream_transcript_to_stdout import (
    stream_transcript_to_stdout,
)
from pm_env.web.dashboard.cli import app as dashboard_app
from pm_env.web.dashboard.config import DashboardConfig
from pm_env.web.dashboard.streaming_dashboard import serve_streaming_dashboard

Runtime = Literal["podman", "docker"]

app = typer.Typer(add_completion=False)
app.add_typer(dashboard_app, name="dashboard")

_sample_config = EvaluationRunConfig(
    run_id="",
    task_id="",
    model="",
    model_api_key="",
)


@app.command()
def check() -> None:
    """Check that the environment is properly set up."""
    from pm_env.tasks import get_tasks

    tasks = get_tasks(config=_sample_config)

    if len(tasks) == 0:
        print("[bold red]No tasks found in environment.[/bold red]")
        raise typer.Exit(1)

    print(f"[bold blue]Available tasks: {len(tasks)}[/bold blue]")

    from pm_env.mcp_servers.mcp_server import McpServer

    mcp_server = McpServer("")
    mcp_server.register_tools(None)

    print(
        f"[bold blue]Available MCP tools:\n{'\n'.join(f'  - {t}' for t in sorted(mcp_server.registered_tools))}[/bold blue]"
    )

    if os.environ.get("PM_CONTAINERIZED"):
        check_scoring_data_permissions()
        print("[bold blue]Scoring data permissions checked.[/bold blue]")


@app.command()
def create_run_config(
    config_path: Annotated[
        str,
        typer.Argument(help="Path where the config file should be created."),
    ] = "run_config.json",
    model: Annotated[
        str, typer.Option(help="Model name.")
    ] = "claude-sonnet-4-5-20250929",
    model_api_key: Annotated[
        str | None,
        typer.Option(
            help="Model API key. Falls back to `ANTHROPIC_API_KEY` environment variable. Leaves the `model_api_key` field empty if that's also not provided.",
        ),
    ] = None,
) -> None:
    """Create a default evaluation run configuration."""
    from pm_env.schemas.evaluation_run_config import EvaluationRunConfig

    model_api_key = model_api_key or os.environ.get("ANTHROPIC_API_KEY", "")

    task_id = get_tasks(config=_sample_config)[0].id

    config = EvaluationRunConfig(
        run_id="",
        task_id=task_id,
        model=model,
        model_api_key=model_api_key,
        mcp_server_config=HttpMcpServerConfig(),
        transcript_file="out/transcript.json",
        random_seed=0,
        use_hints=True,
    )

    config_path_ = Path(config_path)
    config_path_.write_text(config.model_dump_json(indent=2))

    print(f"[bold blue]Run config written to {config_path_}[/bold blue]")


@app.command()
def list_tasks(
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Output tasks as JSON"),
    ] = False,
) -> None:
    """List all available tasks."""
    import json as json_lib

    tasks = get_tasks(config=_sample_config)

    if json_output:
        task_list = [
            {
                "id": task.id,
                "tools": task.tools if task.tools is not None else [],
                "required_hardware": task.required_hardware,
            }
            for task in tasks
        ]
        print(json_lib.dumps(task_list, indent=2))
    else:
        print("Available tasks:")
        for task in tasks:
            print(f"  - {task.id!r}")


@app.command()
def run(
    config: Annotated[
        str,
        typer.Option(
            "--config",
            "-c",
            help="JSON-serialized `EvaluationRunConfig` or path to a file containing one.",
        ),
    ],
    containerized: Annotated[
        bool,
        typer.Option(
            help="Whether to execute the run inside a podman/docker container."
        ),
    ] = True,
    runtime: Annotated[
        Runtime,
        typer.Option(help="Runtime to use for containerization."),
    ] = "podman",
    build_context: Annotated[
        str, typer.Option(help="Path to the build context for the container.")
    ] = ".",
    n_parallel: Annotated[
        int,
        typer.Option(
            "--n-parallel",
            "-n",
            help="Number of parallel runs. Can only be >1 when running containerized.",
        ),
    ] = 1,
    dashboard_host: Annotated[
        str,
        typer.Option(
            help="Host to serve the dashboard. Set to 'None' to disable the dashboard."
        ),
    ] = "0.0.0.0",
    dashboard_port: Annotated[
        int,
        typer.Option(help="Port to serve the dashboard."),
    ] = 8000,
    dev: Annotated[
        bool,
        typer.Option(
            help="Skips container building and directly mounts `src/pm_env` into the container."
            + "This allows iterating quickly on an environment. "
            + "Can only be used when running containerized. "
            + "Still requires rebuilding the container if dependencies or env/scoring data change."
        ),
    ] = False,
) -> None:
    """Execute an evaluation run."""
    from pm_env.mcp_servers.http_mcp_server import run_server as run_mcp_server

    if n_parallel > 1 and not containerized:
        _print_and_abort("Cannot run multiple runs without containerization.")

    if dev and not containerized:
        _print_and_abort("Cannot use the `--dev` option without containerization.")

    run_configs = _build_configs(_parse_config(config), n_parallel)

    dashboard_config = _get_dashboard_config(
        dashboard_host, dashboard_port, run_configs
    )

    if not containerized:
        with run_mcp_server(run_configs[0].mcp_server_config, run_configs[0].task_id):
            anyio.run(_run_client, run_configs[0], dashboard_config)
    else:
        if not dev:
            _build_container(runtime, build_context)

        anyio.run(
            _run_containerized_parallel, runtime, run_configs, dashboard_config, dev
        )


def _parse_config(config: str) -> EvaluationRunConfig:  # pyright: ignore[reportReturnType]
    # Try parsing `config` directly.
    # If that fails, check if it's a file.
    # If it's a file, try parsing it."""
    try:
        return EvaluationRunConfig.model_validate_json(config)
    except pydantic.ValidationError:
        pass

    if not Path(config).is_file():
        _print_and_abort(
            "Failed to load evaluation run configuration.  "
            + f"{config!r} is not a valid configuration and does not point to an existing file."
        )

    try:
        return EvaluationRunConfig.model_validate_json(Path(config).read_text())
    except pydantic.ValidationError:
        _print_and_abort(
            "Failed to load evaluation run configuration. "
            + f"{config!r} does not contain a valid configuration."
        )


def _build_container(runtime: Runtime, build_context: str):
    build_command: list[str] = []

    # Our current CI setup requires sudo
    if os.environ.get("CI"):
        build_command.append("sudo")

    build_command.extend([runtime, "build"])

    if runtime == "podman":
        # Required for bind mounts on MacOS using the podman machine
        build_command.extend(["--security-opt", "label=disable"])

    if runtime == "docker":
        # Docker defaults to `Dockerfile`
        build_command.extend(["--file", "Containerfile"])

    build_command.extend(["--tag", "pm_env", build_context])

    print(
        f"[bold blue]Building container image with command: {shlex.join(build_command)!r}[/bold blue]"
    )

    build_result = subprocess.run(build_command, check=False)

    if build_result.returncode != 0:
        _print_and_abort(
            "Failed to build environment container image. "
            + "Make sure to pass the correct build context via the '--build-context' option."
        )

    typer.secho("Environment container image built successfully.", fg=typer.colors.BLUE)


def _run_containerized(run_config: EvaluationRunConfig, runtime: Runtime, dev: bool):
    run_command: list[str] = []

    # Our current CI setup requires sudo
    if os.environ.get("CI"):
        run_command.append("sudo")

    run_command.extend(
        [
            runtime,
            "run",
            "--rm",
            "--cap-add=NET_ADMIN",
            "--publish",
            f"{run_config.websocket_config.port}:{run_config.websocket_config.port}",
        ]
    )

    if sys.stdin.isatty():
        run_command.extend(["--tty", "--interactive"])

    if dev:
        run_command.extend(
            [
                "--volume",
                f"{Path(__file__).parent.absolute()}:{'/pm_env/.venv/lib/python3.13/site-packages/pm_env/'}",
            ]
        )

    # Mount TPU devices which are exposed as /dev/vfio/[0-9]
    if Path("/dev/vfio/vfio").exists():
        run_command.extend(["--device=/dev/vfio/vfio:/dev/vfio/vfio"])

    vfio_path = Path("/dev/vfio")
    if vfio_path.exists():
        for device in sorted(vfio_path.glob("[0-9]*")):
            run_command.extend([f"--device={device}:{device}"])

    if run_config.transcript_file:
        file_path = Path(run_config.transcript_file).absolute()
        file_path.parent.mkdir(parents=True, exist_ok=True)
        run_command.extend(
            [
                "--mount",
                f"type=bind,source={file_path.parent},target=/out",
            ]
        )
        run_config = run_config.model_copy(
            update={"transcript_file": f"/out/{file_path.name}"}
        )

    run_command.append("localhost/pm_env" if runtime == "podman" else "pm_env")

    run_command.extend(
        [
            "/pm_env/.venv/bin/pm_env",
            "run",
            "--no-containerized",
            "--dashboard-host",
            "None",
            "--config",
            run_config.model_dump_json(),
        ]
    )

    subprocess.run(run_command, check=True)


async def _run_containerized_parallel(
    runtime: Runtime,
    run_configs: list[EvaluationRunConfig],
    dashboard_config: DashboardConfig | None,
    dev: bool,
):
    async with _get_dashboard_context(dashboard_config):
        with multiprocessing.Pool(len(run_configs)) as pool:
            run_containerized_ = partial(_run_containerized, runtime=runtime, dev=dev)
            pool.map(run_containerized_, run_configs)


def _build_configs(run_config: EvaluationRunConfig, n: int):
    if n == 1:
        return [run_config]

    # Create n variations of the run configuration.
    # If the original websocket port is x, the first
    # run will use x, the second one x+1, and so on.
    return [
        run_config.model_copy(
            update={
                "run_id": f"{run_config.run_id}-{i}",
                "websocket_config": run_config.websocket_config.model_copy(
                    update={
                        "port": run_config.websocket_config.port + i,
                    }
                ),
                "transcript_file": f"{run_config.transcript_file.rstrip('.json')}_{i}.json"
                if run_config.transcript_file
                else None,
            }
        )
        for i in range(n)
    ]


def _maybe_block_internet():
    if "PM_CONTAINERIZED" in os.environ:
        # Setup firewall so model user can't access external internet.
        # Allow access to metadata server and internal networks for TPU/GCP services.
        # Can't do this in dockerfile because network capabilities are not
        # enabled during container image creation.

        # IPv4 rules: allow localhost, metadata servers, private networks, and Tailscale
        firewall_rules = [
            # Allow localhost
            "iptables -A OUTPUT -m owner --uid-owner model -d 127.0.0.0/8 -j ACCEPT",
            # Allow GCP/AWS metadata server (both use 169.254.169.254)
            "iptables -A OUTPUT -m owner --uid-owner model -d 169.254.169.254 -j ACCEPT",
            # Allow link-local addresses (169.254.0.0/16) for metadata and other services
            "iptables -A OUTPUT -m owner --uid-owner model -d 169.254.0.0/16 -j ACCEPT",
            # Allow private networks (RFC 1918)
            "iptables -A OUTPUT -m owner --uid-owner model -d 10.0.0.0/8 -j ACCEPT",
            "iptables -A OUTPUT -m owner --uid-owner model -d 172.16.0.0/12 -j ACCEPT",
            "iptables -A OUTPUT -m owner --uid-owner model -d 192.168.0.0/16 -j ACCEPT",
            # Allow Tailscale network (100.64.0.0/10) for artifact cache access
            "iptables -A OUTPUT -m owner --uid-owner model -d 100.64.0.0/10 -j ACCEPT",
            # Reject everything else
            "iptables -A OUTPUT -m owner --uid-owner model -j REJECT",
        ]

        # IPv6 rules: allow localhost, link-local, and unique local addresses
        firewall_rules_v6 = [
            # Allow localhost
            "ip6tables -A OUTPUT -m owner --uid-owner model -d ::1 -j ACCEPT",
            # Allow AWS IPv6 metadata server (IMDSv2)
            "ip6tables -A OUTPUT -m owner --uid-owner model -d fd00:ec2::254 -j ACCEPT",
            # Allow link-local (fe80::/10)
            "ip6tables -A OUTPUT -m owner --uid-owner model -d fe80::/10 -j ACCEPT",
            # Allow unique local (fd00::/8) - includes AWS metadata
            "ip6tables -A OUTPUT -m owner --uid-owner model -d fd00::/8 -j ACCEPT",
            # Reject everything else
            "ip6tables -A OUTPUT -m owner --uid-owner model -j REJECT",
        ]

        # Apply all firewall rules
        for rule in firewall_rules + firewall_rules_v6:
            result = subprocess.run(
                rule,
                capture_output=True,
                shell=True,
                text=True,
            )
            assert not result.stderr, (
                f"failed to apply firewall rule '{rule}': {result.stderr}"
            )


async def _run_client(
    run_config: EvaluationRunConfig, dashboard_config: DashboardConfig | None
):
    from pm_env.evaluation_runner import EvaluationRunner
    from pm_env.fake_model import setup_fake_model
    from pm_env.web.serve import serve as serve_web

    _maybe_block_internet()

    runner = EvaluationRunner(run_config)

    if run_config.use_fake_model:
        setup_fake_model(runner)

    async with (
        anyio.create_task_group() as tg,
        _get_dashboard_context(dashboard_config),
    ):
        web_send, web_recv = anyio.create_memory_object_stream[TaskEvent]()
        stdout_send, stdout_recv = anyio.create_memory_object_stream[TaskEvent]()
        mongodb_send, mongodb_recv = None, None

        tg.start_soon(stream_transcript_to_stdout, stdout_recv)
        tg.start_soon(serve_web, run_config.websocket_config, web_recv)

        if run_config.mongodb_uri is not None:
            mongodb_send, mongodb_recv = anyio.create_memory_object_stream[TaskEvent]()
            tg.start_soon(
                stream_transcript_to_mongodb, mongodb_recv, run_config.mongodb_uri
            )

        # Stream events to all outputs
        async for event in runner.run():
            await stdout_send.send(event)
            await web_send.send(event)
            if mongodb_send is not None:
                await mongodb_send.send(event)

        await stdout_send.aclose()
        await web_send.aclose()
        if mongodb_send is not None:
            await mongodb_send.aclose()


def _get_dashboard_config(host: str, port: int, run_configs: list[EvaluationRunConfig]):
    if host.lower() == "none":
        return None

    return DashboardConfig(
        dashboard_host="0.0.0.0",
        dashboard_port=port,
        websocket_addresses=[
            f"{config.websocket_config.host}:{config.websocket_config.port}"
            for config in run_configs
        ],
    )


def _get_dashboard_context(dashboard_config: DashboardConfig | None):
    if dashboard_config is None:
        return nullcontext()

    return serve_streaming_dashboard(dashboard_config)


def _print_and_abort(message: str):
    typer.secho(
        message,
        fg=typer.colors.RED,
        err=True,
    )
    raise typer.Abort()


if __name__ == "__main__":
    app()
