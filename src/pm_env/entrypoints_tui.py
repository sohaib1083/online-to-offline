import os
from pathlib import Path
from typing import Annotated

import anyio
import pydantic
import typer
from rich import print

from pm_env.check_permissions import check_scoring_data_permissions
from pm_env.schemas.evaluation_run_config import EvaluationRunConfig
from pm_env.schemas.http_mcp_server_config import HttpMcpServerConfig
from pm_env.tasks import get_tasks

app = typer.Typer(add_completion=False)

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

    from pm_env.tasks import get_tasks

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
def dashboard(
    transcript_dir: Annotated[
        Path, typer.Argument(help="Path to a directory containing transcript files.")
    ],
):
    from pm_env.terminal.app import run_static_dashboard

    run_static_dashboard(transcript_dir)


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
        str,
        typer.Option(help="Runtime to use for containerization (podman or docker)."),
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

    # We're on the host - always launch TUI
    if n_parallel > 1 and not containerized:
        _print_and_abort("Cannot run multiple runs without containerization.")

    if dev and not containerized:
        _print_and_abort("Cannot use the `--dev` option without containerization.")

    # Check if we're running inside a container (as a worker)
    if "PM_CONTAINERIZED" in os.environ or "CI" in os.environ or containerized is False:
        # We're inside a container executing a run - don't launch TUI
        # Just run the client and stream to WebSocket
        run_config = _parse_config(config)
        with run_mcp_server(run_config.mcp_server_config, run_config.task_id):
            from pm_env.terminal.app import run_client

            anyio.run(run_client, run_config)
        return

    run_configs = _build_configs(_parse_config(config), n_parallel)

    # Always launch TUI
    from pm_env.terminal.app import PmEnvApp

    app = PmEnvApp(configs=run_configs)

    # Pass the build/run parameters to the app
    from typing import Literal, cast

    app.runtime = cast(Literal["podman", "docker"], runtime)
    app.dev = dev
    app.build_context = build_context
    app.containerized = containerized

    # Launch TUI - this blocks until user quits
    app.run()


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


def _print_and_abort(message: str):
    typer.secho(
        message,
        fg=typer.colors.RED,
        err=True,
    )
    raise typer.Abort()


if __name__ == "__main__":
    app()
