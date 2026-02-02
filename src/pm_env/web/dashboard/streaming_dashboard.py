import argparse
import subprocess
import sys
import time
import uuid
from collections import deque
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

import anyio
from pm_env.web.dashboard.config import DashboardConfig
from pm_env.web.dashboard.initialize_dashboard import initialize_dashboard
from pm_env.web.dashboard.listen_to_websocket import listen_to_websocket
from pm_env.web.dashboard.render_transcript import render_transcript


@asynccontextmanager
async def serve_streaming_dashboard(
    config: DashboardConfig,
) -> AsyncGenerator[None]:
    websocket_addresses = ",".join(config.websocket_addresses)
    dashboard_complete_file = Path(f"/tmp/dashboard_complete-{uuid.uuid4()}")

    streamlit_process: subprocess.Popen[bytes] | None = None
    try:
        streamlit_process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                __file__,
                "--server.address",
                config.dashboard_host,
                "--server.port",
                str(config.dashboard_port),
                "--server.headless",
                "true",
                "--browser.gatherUsageStats",
                "false",
                "--",
                "--websocket-addresses",
                websocket_addresses,
                "--completion-file",
                dashboard_complete_file,
            ],
        )
        yield

        # Wait for the dashboard to complete event streaming
        start_time = time.time()
        while time.time() - start_time < 10:
            if dashboard_complete_file.is_file():
                break
            await anyio.sleep(0.1)
    finally:
        if streamlit_process:
            streamlit_process.terminate()
            streamlit_process.wait()


async def main():
    parser = argparse.ArgumentParser(description="Evaluation Run Events Dashboard")
    parser.add_argument(
        "--websocket-addresses",
        required=True,
        help="One or more (comma-separated) websocket addresses in the form <host>:<port>",
    )
    parser.add_argument(
        "--completion-file",
        required=True,
        help="A file that the dashboard will create after reading all events from all runs.",
    )
    args = parser.parse_args()

    websocket_addresses: list[str] = args.websocket_addresses.split(",")
    completion_file = Path(args.completion_file)

    if completion_file.exists():
        completion_file.unlink()

    n_runs = len(websocket_addresses)
    transcript_columns = initialize_dashboard(n_runs=n_runs)

    # Each websocket streams the events of one evaluation run.
    # The events of each run get displayed in a separate column.
    # All events of one run get pushed into one queue.
    # One update loop per run is responsible for retrieving events
    # from its queue and updating the corresponding event column.
    event_queues = [deque() for _ in range(n_runs)]
    shutdown_events = [anyio.Event() for _ in range(n_runs)]

    async with anyio.create_task_group() as tg:
        for websocket_address, event_queue, event_column, shutdown_event in zip(
            websocket_addresses, event_queues, transcript_columns, shutdown_events
        ):
            tg.start_soon(
                listen_to_websocket, websocket_address, event_queue, shutdown_event
            )
            tg.start_soon(render_transcript, event_column, event_queue, shutdown_event)

    Path(completion_file).touch()


if __name__ == "__main__":
    anyio.run(main)
