import multiprocessing
import os
import shlex
import subprocess
import sys
from collections import deque
from collections.abc import Callable
from functools import partial
from io import StringIO
from pathlib import Path
from typing import Literal, override

import anyio
from pydantic import TypeAdapter
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.widgets import Footer, Header

from pm_env.schemas.evaluation_run_config import EvaluationRunConfig
from pm_env.schemas.run_state import RunState
from pm_env.schemas.transcript import Event, TaskStartedEvent, Transcript
from pm_env.schemas.websocket_config import WebSocketConfig
from pm_env.terminal.websocket_handler import listen_to_websocket
from pm_env.terminal.widgets import (
    MainConsoleView,
    RunDetailView,
    RunListView,
    TranscriptView,
)
from pm_env.transcript_streaming.stream_transcript_to_stdout import (
    stream_transcript_to_stdout,
)

# Constants
UPDATE_INTERVAL = 0.1  # seconds
WEBSOCKET_TIMEOUT = 60  # seconds

Runtime = Literal["podman", "docker"]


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


async def run_client(run_config: EvaluationRunConfig):
    """Run client for non-containerized mode."""
    from pm_env.evaluation_runner import EvaluationRunner
    from pm_env.fake_model import setup_fake_model
    from pm_env.schemas.transcript import Event as TaskEvent
    from pm_env.transcript_streaming.stream_transcript_to_mongodb import (
        stream_transcript_to_mongodb,
    )
    from pm_env.web.serve import serve as serve_web

    _maybe_block_internet()

    runner = EvaluationRunner(run_config)

    if run_config.use_fake_model:
        setup_fake_model(runner)

    async with anyio.create_task_group() as tg:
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


class PmEnvApp(App[None]):
    """Main Textual application for PM-Env dashboard."""

    CSS_PATH = "styles.tcss"  # pyright: ignore[reportUnannotatedClassAttribute]

    BINDINGS = [  # pyright: ignore[reportUnannotatedClassAttribute]
        Binding(key="q", action="quit", description="Quit"),
        Binding(
            key="f", action="toggle_view", description="Toggle mode (PRETTY/JSON/LOGS)"
        ),
    ]

    # Disable Textual's internal logging to avoid terminal pollution
    def on_worker_state_changed(self, event) -> None:  # pyright: ignore[reportMissingParameterType]
        """Suppress worker state change logging."""
        event.stop()

    def __init__(
        self,
        configs: list[EvaluationRunConfig] | None = None,
        transcripts: list[Transcript] | None = None,
        driver_class=None,  # pyright: ignore[reportMissingParameterType]
        css_path=None,  # pyright: ignore[reportMissingParameterType]
        watch_css: bool = False,
        ansi_color: bool = False,
    ):
        # Suppress Textual's console logging
        import logging

        logging.getLogger("textual").setLevel(logging.CRITICAL)

        super().__init__(driver_class, css_path, watch_css, ansi_color)

        # Enable text selection by default so users can copy text
        self.selection_mode: bool = True

        # Support two modes: live (from configs) or static (from transcripts)
        if transcripts is not None:
            # Static mode: create configs from transcripts
            self.configs: list[EvaluationRunConfig] = [
                self._config_from_transcript(t, i) for i, t in enumerate(transcripts)
            ]
            self.transcripts: list[Transcript] | None = transcripts
            self.static_mode: bool = True
        elif configs is not None:
            self.configs = configs
            self.transcripts = None
            self.static_mode = False
        else:
            raise ValueError("Must provide either configs or transcripts")

        self.websocket_addresses: list[str] = [
            f"{config.websocket_config.host}:{config.websocket_config.port}"
            for config in self.configs
        ]
        # Event queues for each run
        self.event_queues: list[deque[str]] = [deque() for _ in self.configs]

        # Store all received events per run (for display when switching runs)
        self.received_events: list[list[str]] = [[] for _ in self.configs]

        # Track run state per run
        self.run_states: list[RunState | None] = [None for _ in self.configs]

        # Track log file paths per run
        self.run_log_files: list[Path | None] = [None for _ in self.configs]

        # Track log file positions for streaming
        self.log_file_positions: list[int] = [0 for _ in self.configs]

        # References to widgets (set in compose)
        self.run_list: RunListView | None = None
        self.detail_view: RunDetailView | None = None

        # For live streaming mode
        self.shutdown_events: list[anyio.Event] = []
        self.update_timer_running: bool = False

        # For capturing main console output
        self.main_console_buffer: StringIO = StringIO()

        # Build/run parameters (set from entrypoints.py for live mode)
        self.runtime: Runtime = "podman"
        self.dev: bool = False
        self.build_context: str = "."
        self.containerized: bool = True

        # Worker tracking for cleanup
        self.build_worker: object | None = None

        # View mode for transcript display: "json", "logs", "pretty"
        self.view_mode: str = "pretty"

    @override
    def compose(self) -> ComposeResult:
        """Create child widgets for the app."""
        yield Header()

        with Horizontal():
            self.run_list = RunListView(
                self.configs, initial_index=0, show_main_console=not self.static_mode
            )
            yield self.run_list

            self.detail_view = RunDetailView(self.configs)
            yield self.detail_view

        yield Footer()

    def on_mount(self) -> None:
        """Called when app is mounted."""
        # In live mode, select main console first; in static mode, select first run
        if self.static_mode:
            if self.configs:
                self.select_run(0)
                self.load_static_transcripts()
        else:
            # Live mode: show main console and start build/run worker
            self.select_main_console()
            self.start_build_and_run_worker()
            # Start polling for console output
            self.set_interval(UPDATE_INTERVAL, self.update_main_console)
            # Start animation timer for loading indicators
            self.set_interval(0.1, self.animate_loading_indicators)
            # Start polling for log file updates
            self.set_interval(0.5, self.update_logs_from_files)

    def on_unmount(self) -> None:
        """Called when app is unmounting - cleanup resources."""
        # Cancel the build worker if still running
        if (
            self.build_worker
            and hasattr(self.build_worker, "is_finished")
            and not self.build_worker.is_finished  # pyright: ignore[reportAttributeAccessIssue]
        ):
            if hasattr(self.build_worker, "cancel"):
                self.build_worker.cancel()  # pyright: ignore[reportAttributeAccessIssue]

        # Signal all websocket listeners to shut down
        for event in self.shutdown_events:
            event.set()

    def on_list_view_highlighted(self, event) -> None:  # pyright: ignore[reportMissingParameterType]
        """Handle run highlight in sidebar (arrow keys)."""
        if (
            self.run_list
            and hasattr(event, "list_view")
            and event.list_view == self.run_list
        ):
            highlighted_index = self.run_list.index
            if highlighted_index is not None:
                # Index 0 is main console (in live mode), runs start at 1
                if not self.static_mode and highlighted_index == 0:
                    self.select_main_console()
                else:
                    # Adjust index for runs (subtract 1 if main console is shown)
                    run_index = (
                        highlighted_index - 1
                        if not self.static_mode
                        else highlighted_index
                    )

                    # Only allow navigation to runs that have started (not hidden)
                    if 0 <= run_index < len(self.run_list.run_items):
                        run_item = self.run_list.run_items[run_index]
                        if run_item.status != "hidden":
                            self.select_run(run_index)

    def select_main_console(self) -> None:
        """Select and show the main console view."""
        if self.detail_view:
            self.detail_view.show_main_console = True

    def select_run(self, index: int) -> None:
        """Select a run and update the detail view."""
        if self.detail_view and 0 <= index < len(self.configs):
            self.detail_view.show_main_console = False
            self.detail_view.run_index = index

            # In static mode, load the transcript for this run
            if self.static_mode and self.transcripts and self.detail_view:
                transcript_view = self.detail_view.query_one(
                    "#transcript-view", TranscriptView
                )
                transcript_view.clear_transcript()

                if 0 <= index < len(self.transcripts):
                    for event in self.transcripts[index].events:
                        transcript_view.append_event(event.model_dump_json())
            else:
                # In live mode, clear and reload events for this run
                transcript_view = self.detail_view.query_one(
                    "#transcript-view", TranscriptView
                )
                transcript_view.clear_transcript()

                # Replay all received events for this run
                if 0 <= index < len(self.received_events):
                    for event in self.received_events[index]:
                        transcript_view.append_event(event)

                # Update header with current state
                self._update_run_header(index)

                # Set the view mode on the transcript view
                transcript_view = self.detail_view.query_one(
                    "#transcript-view", TranscriptView
                )
                transcript_view.set_view_mode(self.view_mode)

    def load_static_transcripts(self) -> None:
        """Load all events from static transcripts into the first run."""
        if self.detail_view and self.transcripts:
            transcript_view = self.detail_view.query_one(
                "#transcript-view", TranscriptView
            )
            # Load events for the first transcript
            if self.transcripts:
                for event in self.transcripts[0].events:
                    transcript_view.append_event(event.model_dump_json())

            # Update sidebar status to completed for all static transcripts
            if self.run_list:
                for i in range(len(self.transcripts)):
                    self.run_list.update_run_status(i, "completed")

    def start_build_and_run_worker(self) -> None:
        """Start worker to build containers and run evaluations."""
        self.write_to_main_console("Starting build and run process...\n")

        # Start the build/run in a worker
        self.build_worker = self.run_worker(
            self._build_and_run(),
            exclusive=False,
        )

    async def _build_and_run(self) -> None:
        """Worker function that builds and runs containers/processes."""
        try:
            if self.containerized:
                # Create callback that will be called from thread when containers start
                def on_containers_started():
                    # Schedule WebSocket listeners to start in the app's event loop
                    self.call_later(self.start_websocket_listeners)

                # Run in thread pool since it uses subprocess
                await anyio.to_thread.run_sync(  # pyright: ignore[reportAttributeAccessIssue]
                    partial(
                        self._run_containerized_builds_and_runs,
                        self.runtime,
                        self.configs,
                        self.dev,
                        self.build_context,
                        self.write_to_main_console,
                        on_containers_started,
                    )
                )
            else:
                # Run non-containerized (already async)
                await self._run_non_containerized(
                    self.configs[0],
                    self.write_to_main_console,
                )

                # Start WebSocket listener for non-containerized mode
                self.start_websocket_listeners()

        except Exception as e:
            error_msg = f"\n❌ Build/run failed: {e}\n"
            self.write_to_main_console(error_msg)

    def _build_container(
        self,
        runtime: Runtime,
        build_context: str,
        output_callback: Callable[[str], None] | None = None,
    ):
        """Build the container image."""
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

        msg = f"Building container image with command: {shlex.join(build_command)}\n"
        if output_callback:
            output_callback(msg)

        # Stream output line by line to the callback
        if output_callback:
            process = subprocess.Popen(
                build_command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            if process.stdout:
                for line in process.stdout:
                    output_callback(line)
                build_result_code = process.wait()
            else:
                build_result_code = process.wait()
        else:
            build_result = subprocess.run(
                build_command, check=False, capture_output=True, text=True
            )
            build_result_code = build_result.returncode

        if build_result_code != 0:
            error_msg = "Failed to build environment container image. Make sure to pass the correct build context via the '--build-context' option.\n"
            if output_callback:
                output_callback(error_msg)
            raise RuntimeError(error_msg)

        success_msg = "Environment container image built successfully.\n"
        if output_callback:
            output_callback(success_msg)

    def _run_containerized_builds_and_runs(
        self,
        runtime: Runtime,
        run_configs: list[EvaluationRunConfig],
        dev: bool,
        build_context: str,
        output_callback: Callable[[str], None] | None = None,
        on_containers_started: Callable[[], None] | None = None,
    ):
        """Build container and run all configs. Used by TUI worker."""
        # Build container if needed
        if not dev:
            self._build_container(
                runtime, build_context, output_callback=output_callback
            )

        # Start container runs in parallel
        if output_callback:
            output_callback("\n=== Starting container runs in parallel ===\n")
            for config in run_configs:
                output_callback(
                    f"Run {config.run_id} -> /tmp/pm_env_run_{config.run_id}.log\n"
                )

        # Notify immediately after build so WebSocket listeners can start
        if on_containers_started:
            on_containers_started()

        # Now start the containers - this will block but WebSocket listeners are already running
        pool = multiprocessing.Pool(len(run_configs))
        run_containerized_ = partial(
            _run_containerized_worker, runtime=runtime, dev=dev
        )
        pool.map(run_containerized_, run_configs)
        pool.close()
        pool.join()

        if output_callback:
            output_callback("\n=== All runs completed ===\n")

    async def _run_non_containerized(
        self,
        run_config: EvaluationRunConfig,
        output_callback: Callable[[str], None] | None = None,
    ):
        """Run directly on host. Used by TUI worker."""
        from pm_env.mcp_servers.http_mcp_server import run_server as run_mcp_server

        if output_callback:
            output_callback(f"Starting run {run_config.run_id} on host...\n")

        # Run the client directly
        with run_mcp_server(run_config.mcp_server_config, run_config.task_id):
            await run_client(run_config)

        if output_callback:
            output_callback(f"Run {run_config.run_id} completed.\n")

    def start_websocket_listeners(self) -> None:
        """Start async tasks to listen to all WebSocket addresses."""
        self.shutdown_events = [anyio.Event() for _ in self.configs]

        for i, address in enumerate(self.websocket_addresses):
            # Create a status callback for this run
            def make_status_callback(run_index: int):
                def callback(status: str):
                    if self.run_list:
                        # Workers run in the same async context, so we can call directly
                        self.run_list.update_run_status(run_index, status)

                    # Also log to main console
                    status_msg = f"Run #{run_index + 1}: {status}"
                    self.write_to_main_console(f"{status_msg}\n")

                return callback

            # Start WebSocket listener in background
            self.run_worker(
                listen_to_websocket(
                    address,
                    self.event_queues[i],
                    self.shutdown_events[i],
                    make_status_callback(i),
                ),
                exclusive=False,
            )

        # Start update timer to poll queues
        self.set_interval(UPDATE_INTERVAL, self.update_transcripts_from_queues)
        self.update_timer_running = True

    def _config_from_transcript(
        self, transcript: Transcript, index: int
    ) -> EvaluationRunConfig:
        """Create an EvaluationRunConfig from a Transcript for display purposes."""
        # Try to extract metadata from transcript events
        task_id = transcript.run_id
        model = "unknown"

        # Look for metadata in early events
        for event in transcript.events[:5]:
            event_dict = event.model_dump()
            if "task_id" in event_dict:
                task_id = event_dict["task_id"]
            if "model" in event_dict:
                model = event_dict["model"]

        return EvaluationRunConfig(
            run_id=transcript.run_id,
            task_id=task_id,
            model=model,
            model_api_key="",
            websocket_config=WebSocketConfig(host="localhost", port=8000 + index),
        )

    def update_transcripts_from_queues(self) -> None:
        """Poll event queues and update run states for all runs."""
        if self.detail_view is None:
            return

        selected_index = self.detail_view.run_index

        # Process events from ALL queues, not just the selected one
        for run_index, queue in enumerate(self.event_queues):
            events_added = 0
            while queue:
                try:
                    event_json = queue.popleft()
                    # Store event for this run
                    self.received_events[run_index].append(event_json)

                    # If this is the selected run, display in transcript view (unless in logs mode)
                    if (
                        run_index == selected_index
                        and selected_index is not None
                        and self.view_mode != "logs"
                    ):
                        transcript_view = self.detail_view.query_one(
                            "#transcript-view", TranscriptView
                        )
                        transcript_view.append_event(event_json)

                    events_added += 1

                    # Update run state
                    try:
                        event = TypeAdapter(Event).validate_json(event_json)
                        if self.run_states[run_index] is None:
                            if isinstance(event, TaskStartedEvent):
                                self.run_states[run_index] = RunState(event)
                                # Store log file path when run starts
                                self.run_log_files[run_index] = Path(
                                    f"/tmp/pm_env_run_{self.configs[run_index].run_id}.log"
                                )
                        else:
                            run_state = self.run_states[run_index]
                            if run_state is not None:
                                run_state.apply(event)

                        # Update header with new state if this is the selected run
                        if (
                            run_index == selected_index
                            and self.run_states[run_index] is not None
                        ):
                            self._update_run_header(run_index)

                        # Update navbar color for this run
                        if self.run_list and self.run_states[run_index] is not None:
                            run_state = self.run_states[run_index]
                            if run_state is not None:
                                self.run_list.update_run_color(
                                    run_index, run_state.status
                                )
                    except Exception:
                        pass

                except IndexError:
                    break

    def animate_loading_indicators(self) -> None:
        """Animate the loading indicators for connecting runs."""
        if self.run_list:
            for item in self.run_list.run_items:
                item.animate_loading()

    def _update_run_header(self, run_index: int) -> None:
        """Update the run header with current state."""
        if not self.detail_view or self.detail_view.run_index != run_index:
            return

        run_state = self.run_states[run_index]
        if run_state is None:
            return

        from pm_env.terminal.widgets import RunHeader

        header = self.detail_view.query_one("#run-header", RunHeader)
        header.update_from_run_state(run_state, self.view_mode)

    def update_main_console(self) -> None:
        """Update main console view with captured stdout/stderr."""
        if not self.detail_view:
            return

        # Check if there's new output in the buffer
        new_output = self.main_console_buffer.getvalue()
        if new_output:
            main_console = self.detail_view.query_one(
                "#main-console-view", MainConsoleView
            )
            # Split by lines and append each
            for line in new_output.split("\n"):
                if line:  # Skip empty lines
                    main_console.append_line(line)
            # Clear the buffer after reading
            self.main_console_buffer.truncate(0)
            self.main_console_buffer.seek(0)

    def write_to_main_console(self, text: str) -> None:
        """Write text to the main console buffer."""
        self.main_console_buffer.write(text)

    def action_toggle_view(self) -> None:
        """Cycle between JSON, Logs, and Pretty views."""
        # Only allow toggle if a run is selected
        if not self.detail_view or self.detail_view.run_index is None:
            return

        # Cycle through modes: pretty -> json -> logs -> pretty
        if self.view_mode == "pretty":
            self.view_mode = "json"
        elif self.view_mode == "json":
            self.view_mode = "logs"
        else:
            self.view_mode = "pretty"

        # Refresh the current transcript view
        run_index = self.detail_view.run_index
        if 0 <= run_index < len(self.received_events):
            transcript_view = self.detail_view.query_one(
                "#transcript-view", TranscriptView
            )
            transcript_view.clear_transcript()
            transcript_view.set_view_mode(self.view_mode)

            if self.view_mode == "logs":
                # Load and display log file contents from beginning
                self._load_logs_for_run(run_index, from_start=True)
            else:
                # Reload all events in the new format
                for event in self.received_events[run_index]:
                    transcript_view.append_event(event)

    def _load_logs_for_run(self, run_index: int, from_start: bool = False) -> None:
        """Load and display the log file for a specific run."""
        if not self.detail_view:
            return

        log_file = self.run_log_files[run_index]
        transcript_view = self.detail_view.query_one("#transcript-view", TranscriptView)

        if log_file and log_file.exists():
            try:
                with open(log_file) as f:
                    if from_start:
                        # Load from beginning and reset position
                        self.log_file_positions[run_index] = 0
                        log_contents = f.read()
                        self.log_file_positions[run_index] = f.tell()
                    else:
                        # Load only new content since last read
                        f.seek(self.log_file_positions[run_index])
                        log_contents = f.read()
                        self.log_file_positions[run_index] = f.tell()

                    if log_contents:
                        transcript_view.append_event(log_contents)
                    elif from_start:
                        transcript_view.append_event("Log file is empty")
            except Exception as e:
                transcript_view.append_event(f"Error reading log file: {e}")
        elif from_start:
            transcript_view.append_event("Log file not available yet")

    def update_logs_from_files(self) -> None:
        """Poll log files for new content and update transcript if in logs mode."""
        if self.view_mode != "logs" or not self.detail_view:
            return

        selected_index = self.detail_view.run_index
        if selected_index is None or not (
            0 <= selected_index < len(self.run_log_files)
        ):
            return

        # Stream new log content for the selected run
        self._load_logs_for_run(selected_index, from_start=False)


def run_static_dashboard(transcript_dir: Path) -> None:
    """Run the dashboard in static mode with transcripts from a directory."""
    from pm_env.web.dashboard.discover_transcripts import discover_transcripts

    if not transcript_dir.exists():
        print(f"Error: Directory {transcript_dir} does not exist")
        return

    transcripts = discover_transcripts(transcript_dir)

    if not transcripts:
        print(f"No transcripts found in {transcript_dir}")
        print("Looking for *.json files in that directory.")
        return

    transcripts = sorted(transcripts, key=lambda t: t.run_id)
    print(f"Loaded {len(transcripts)} transcript(s)")

    app = PmEnvApp(transcripts=transcripts)
    app.run()


def _run_containerized_worker(
    run_config: EvaluationRunConfig, runtime: Runtime, dev: bool
):
    """Run a single containerized evaluation. Must be a module-level function for pickling."""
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
                f"{Path(__file__).parent.parent.absolute()}:{'/pm_env/.venv/lib/python3.12/site-packages/pm_env/'}",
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
            "--config",
            run_config.model_dump_json(),
        ]
    )

    # Write output to log file that can be tailed
    log_file = Path(f"/tmp/pm_env_run_{run_config.run_id}.log")
    with open(log_file, "w") as f:
        subprocess.run(run_command, check=True, stdout=f, stderr=subprocess.STDOUT)


if __name__ == "__main__":
    # Test with dummy configs
    test_configs = [
        EvaluationRunConfig(
            run_id=f"run_{i}",
            task_id=f"task_{i}",
            model="gpt-4" if i % 2 == 0 else "claude-3",
            model_api_key="test_key",
            websocket_config=WebSocketConfig(host="localhost", port=8000 + i),
        )
        for i in range(4)
    ]

    app = PmEnvApp(configs=test_configs)
    app.run()
