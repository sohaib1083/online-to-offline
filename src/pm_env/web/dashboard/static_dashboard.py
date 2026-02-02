import argparse
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

import anyio
from pm_env.schemas.transcript import (
    Transcript,
)
from pm_env.web.dashboard.discover_transcripts import discover_transcripts
from pm_env.web.dashboard.initialize_dashboard import initialize_dashboard
from pm_env.web.dashboard.render_transcript import render_transcript


def serve_static_dashboard(
    transcript_dir: Path, host: str = "127.0.0.1", port: int = 8000
) -> None:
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
                host,
                "--server.port",
                str(port),
                "--server.headless",
                "true",
                "--browser.gatherUsageStats",
                "false",
                "--",
                "--transcript-dir",
                str(transcript_dir),
            ],
        )

        time.sleep(9999999)

    finally:
        if streamlit_process:
            streamlit_process.terminate()
            streamlit_process.wait()


async def main():
    parser = argparse.ArgumentParser(description="Evaluation Run Events Dashboard")
    parser.add_argument(
        "--transcript-dir",
        required=True,
        help="A directory containing transcripts to display.",
    )
    args = parser.parse_args()

    transcripts = discover_transcripts(Path(args.transcript_dir))
    transcripts = sorted(transcripts, key=lambda t: t.run_id)

    n_transcripts = len(transcripts)

    transcript_columns = initialize_dashboard(n_runs=n_transcripts)

    async with anyio.create_task_group() as tg:
        for transcript, column in zip(transcripts, transcript_columns):
            event_queue = deque()
            shutdown_event = anyio.Event()

            tg.start_soon(render_transcript, column, event_queue, shutdown_event)
            tg.start_soon(
                write_transcript_to_queue, transcript, event_queue, shutdown_event
            )


async def write_transcript_to_queue(
    transcript: Transcript, event_queue: deque[str], shutdown_event: anyio.Event
):
    for event in transcript.events:
        event_queue.append(event.model_dump_json())

    shutdown_event.set()


if __name__ == "__main__":
    anyio.run(main)
