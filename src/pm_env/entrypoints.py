"""Main entrypoint router that switches between legacy and TUI versions."""

import sys

import typer


def create_app() -> typer.Typer:
    """Create the appropriate typer app based on --tui flag."""
    use_tui = "--tui" in sys.argv

    if use_tui:
        # Remove --tui from argv so it doesn't interfere with subcommands
        sys.argv.remove("--tui")
        from pm_env.entrypoints_tui import app

        return app
    else:
        from pm_env.entrypoints_legacy import app

        return app


# Create the app instance
app = create_app()

if __name__ == "__main__":
    app()
