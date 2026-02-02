from pathlib import Path
from typing import Annotated

import typer
from pm_env.web.dashboard.static_dashboard import serve_static_dashboard

app = typer.Typer()


@app.callback(invoke_without_command=True)
def dashboard(
    transcript_dir: Annotated[
        Path, typer.Argument(help="Path to a directory containing transcript files.")
    ],
    host: Annotated[str, typer.Option(help="Host address")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="Port number")] = 8000,
):
    """Display transcripts in a dashboard."""
    serve_static_dashboard(transcript_dir, host, port)
