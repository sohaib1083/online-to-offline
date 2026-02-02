from collections.abc import Sequence
from typing import override

from pydantic import TypeAdapter
from textual.app import ComposeResult
from textual.containers import Container, Vertical, VerticalScroll
from textual.reactive import reactive
from textual.widgets import ListItem, ListView, RichLog, Static

from pm_env.schemas.evaluation_run_config import EvaluationRunConfig
from pm_env.schemas.run_state import RunState
from pm_env.schemas.transcript import (
    AnswersSubmittedEvent,
    ErrorEvent,
    Event,
    MessageAddedEvent,
    MessageChunkEvent,
    ScoringEvent,
    StepCompletedEvent,
    StepStartedEvent,
    TaskCompletedEvent,
    TaskStartedEvent,
    ToolCallCompletedEvent,
    ToolCallStartedEvent,
)
from pm_env.web.dashboard.error_event_to_markdown import (
    convert_error_event_to_markdown,
)
from pm_env.web.dashboard.message_added_event_to_markdown import (
    convert_message_added_event_to_markdown,
)
from pm_env.web.dashboard.scoring_event_to_markdown import (
    convert_scoring_event_to_markdown,
)
from pm_env.web.dashboard.task_started_event_to_markdown import (
    convert_task_started_event_to_markdown,
)
from pm_env.web.dashboard.tool_call_completed_event_to_markdown import (
    convert_tool_call_completed_event_to_markdown,
)
from pm_env.web.dashboard.tool_call_started_event_to_markdown import (
    convert_tool_call_started_event_to_markdown,
)


class NavItem(ListItem):
    """A unified navigation item for sidebar (Main console or Run)."""

    def __init__(
        self,
        icon: str,
        label: str,
        item_type: str = "main",  # "main" or "run"
        run_index: int | None = None,
        config: EvaluationRunConfig | None = None,
    ):
        super().__init__()
        self.icon: str = icon
        self.label: str = label
        self.item_type: str = item_type
        self.run_index: int | None = run_index
        self.config: EvaluationRunConfig | None = config
        self.status: str = "hidden" if item_type == "run" else "visible"
        self.loading_frame: int = 0

        # Apply initial status class
        if item_type == "run":
            self.add_class("status-running")
        elif item_type == "main":
            self.add_class("status-transparent")

    @override
    def compose(self) -> ComposeResult:
        yield Static(
            f"{self.icon} {self.label}",
            classes="nav-item-content",
        )

    def get_status_icon(self) -> str:
        """Get the status indicator for this item."""
        if self.item_type == "main":
            return "💻"

        # For runs
        if self.status == "hidden":
            return ""
        elif self.status == "connecting" or self.status == "connected":
            # Animated loading indicator while connecting or running
            loading_frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
            return loading_frames[self.loading_frame % len(loading_frames)]
        elif self.status == "completed":
            return "✓"
        elif self.status == "failed":
            return "✗"
        return "?"

    def update_status(self, status: str) -> None:
        """Update the status and refresh the display."""
        if self.item_type != "run":
            return

        old_status = self.status
        self.status = status

        # Show/hide the item based on status
        if old_status == "hidden" and status != "hidden":
            self.remove_class("hidden")
        elif status == "hidden":
            self.add_class("hidden")

        # Update the content
        self._update_content()

    def update_color(self, run_status: str) -> None:
        """Update the background color based on run status."""
        if self.item_type != "run":
            return

        # Remove all status classes
        self.remove_class(
            "status-running", "status-passed", "status-failed", "status-error"
        )

        # Add appropriate class
        if run_status == "running":
            self.add_class("status-running")
        elif run_status == "passed":
            self.add_class("status-passed")
        elif run_status == "failed":
            self.add_class("status-failed")
        elif run_status == "error":
            self.add_class("status-error")

        # Force refresh to make color change visible immediately
        self.refresh()

    def animate_loading(self) -> None:
        """Advance the loading animation frame."""
        if self.item_type == "run" and self.status in ("connecting", "connected"):
            self.loading_frame += 1
            self._update_content()

    def _update_content(self) -> None:
        """Update the displayed content."""
        content = self.query_one(".nav-item-content", Static)
        icon = self.get_status_icon()
        content.update(f"{icon} {self.label}")


class RunListView(ListView):
    """Sidebar showing all evaluation runs."""

    def __init__(
        self,
        configs: Sequence[EvaluationRunConfig],
        initial_index: int = 0,
        show_main_console: bool = True,
    ):
        super().__init__(initial_index=initial_index)
        self.configs: Sequence[EvaluationRunConfig] = configs
        self.show_main_console: bool = show_main_console
        self.run_items: list[NavItem] = []
        self.main_item: NavItem | None = None
        self.total_runs: int = len(configs)

    @override
    def compose(self) -> ComposeResult:
        # Add main console as first item if enabled
        if self.show_main_console:
            self.main_item = NavItem(
                icon="💻",
                label=f"Main (0/{len(self.configs)})",
                item_type="main",
            )
            yield self.main_item

        for i, config in enumerate(self.configs):
            item = NavItem(
                icon="",
                label=f"Run {config.run_id}",
                item_type="run",
                run_index=i,
                config=config,
            )
            self.run_items.append(item)
            # Items start hidden until runs are kicked off
            item.add_class("hidden")
            yield item

    def update_run_status(self, run_index: int, status: str) -> None:
        """Update the status of a specific run."""
        if 0 <= run_index < len(self.run_items):
            self.run_items[run_index].update_status(status)

    def update_run_color(self, run_index: int, run_status: str) -> None:
        """Update the color of a specific run based on its status."""
        if 0 <= run_index < len(self.run_items):
            self.run_items[run_index].update_color(run_status)

            # Update main console counter if run is completed
            if run_status in ("passed", "failed", "error") and self.main_item:
                completed = sum(
                    1
                    for item in self.run_items
                    if item.status in ("passed", "failed", "error", "completed")
                )
                # Update the main item's label with new counter
                content = self.main_item.query_one(".nav-item-content", Static)
                content.update(f"💻 Main ({completed}/{self.total_runs})")


class RunHeader(Container):
    """Fixed header showing metadata for the selected run."""

    run_index: reactive[int | None] = reactive(None)

    def __init__(
        self,
        configs: Sequence[EvaluationRunConfig],
        *,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ):
        super().__init__(name=name, id=id, classes=classes)
        self.configs: Sequence[EvaluationRunConfig] = configs

    @override
    def compose(self) -> ComposeResult:
        yield Static("", id="run-header-content", markup=False)

    def on_mount(self) -> None:
        """Update display when widget is mounted."""
        if self.run_index is not None:
            self.watch_run_index(self.run_index)

    def watch_run_index(self, run_index: int | None) -> None:
        """Update header when selected run changes."""
        content_widget = self.query_one("#run-header-content", Static)

        if run_index is None:
            content_widget.update("No run selected")
            return

        if 0 <= run_index < len(self.configs):
            config = self.configs[run_index]
            content = (
                f"ID: {config.run_id}  |  "
                f"Task: {config.task_id}  |  "
                f"Model: {config.model}  |  "
                f"Seed: {config.random_seed}"
            )
            content_widget.update(content)

    def update_from_run_state(
        self,
        run_state: RunState,
        view_mode: str = "json",  # pyright: ignore[reportUnusedParameter]
    ) -> None:
        """Update header with information from RunState."""
        content_widget = self.query_one("#run-header-content", Static)

        parts = [
            f"ID: {run_state.run_id}",
            f"Task: {run_state.task_id}",
            f"Seed: {run_state.random_seed}",
        ]

        if run_state.status == "running":
            if run_state.n_steps >= 1:
                parts.append(f"Step: {run_state.current_step + 1}/{run_state.n_steps}")
            parts.append(
                f"Score: {run_state.score if run_state.score is not None else 'N/A'}"
            )
        elif run_state.status == "passed":
            parts.append("Status: ✓ Passed")
            parts.append(
                f"Score: {run_state.score if run_state.score is not None else 'N/A'}"
            )
        elif run_state.status == "failed":
            parts.append("Status: ✗ Failed")
            parts.append(
                f"Score: {run_state.score if run_state.score is not None else 'N/A'}"
            )
        elif run_state.status == "error":
            parts.append("Status: ⚠ Error")
            parts.append(
                f"Score: {run_state.score if run_state.score is not None else 'N/A'}"
            )

        content_widget.update("  |  ".join(parts))


class MainConsoleView(VerticalScroll):
    """Scrollable view showing main console output (stdout/stderr)."""

    def __init__(
        self,
        *,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
        disabled: bool = False,
    ):
        super().__init__(name=name, id=id, classes=classes, disabled=disabled)
        self.auto_scroll: bool = True

    @override
    def compose(self) -> ComposeResult:
        yield Static("", id="console-content", markup=False)

    def append_line(self, line: str) -> None:
        """Append a line to the console output."""
        content = self.query_one("#console-content", Static)
        # Get the current text content
        current = str(content.render())

        if current == "":
            content.update(line)
        else:
            content.update(f"{current}\n{line}")

        if self.auto_scroll:
            self.scroll_end(animate=False)

    def clear_console(self) -> None:
        """Clear the console content."""
        self.query_one("#console-content", Static).update("")


class TranscriptView(VerticalScroll):
    """Scrollable view showing the transcript of a run."""

    def __init__(
        self,
        *,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
        disabled: bool = False,
    ):
        super().__init__(name=name, id=id, classes=classes, disabled=disabled)
        self.auto_scroll: bool = True
        self.view_mode: str = "pretty"  # "json", "logs", or "pretty"

    @override
    def compose(self) -> ComposeResult:
        # Static content for JSON/Logs mode (hidden by default since we start in pretty mode)
        yield Static(
            "Waiting for connection...",
            id="transcript-content",
            markup=False,
            classes="hidden",
        )
        # Container for individual RichLog widgets in pretty mode (visible by default)
        with VerticalScroll(id="transcript-events-container"):
            yield Static("Waiting for connection...", classes="initial-message")

    def set_view_mode(self, view_mode: str) -> None:
        """Set the view mode: json, logs, or pretty."""
        self.view_mode = view_mode
        # Show/hide appropriate widget based on mode
        static_content = self.query_one("#transcript-content", Static)
        events_container = self.query_one(
            "#transcript-events-container", VerticalScroll
        )

        if view_mode == "pretty":
            static_content.add_class("hidden")
            events_container.remove_class("hidden")
        else:
            static_content.remove_class("hidden")
            events_container.add_class("hidden")

        # Update the view mode
        self.view_mode = view_mode

    def append_event(self, event: str) -> None:
        """Append a new event to the transcript."""
        # Format based on current mode
        if self.view_mode == "json":
            # JSON mode with indentation - use Static widget
            content = self.query_one("#transcript-content", Static)
            current = str(content.render())

            try:
                import json

                event_obj = json.loads(event)
                formatted_event = json.dumps(event_obj, indent=2)
            except Exception:
                formatted_event = event

            if current == "Waiting for connection...":
                content.update(formatted_event)
            else:
                content.update(f"{current}\n\n{formatted_event}")

        elif self.view_mode == "logs":
            # Logs mode - use Static widget
            content = self.query_one("#transcript-content", Static)
            current = str(content.render())

            if current == "Waiting for connection...":
                content.update(event)
            else:
                content.update(f"{current}\n\n{event}")

        else:
            # Pretty view mode - create individual RichLog widget per event
            events_container = self.query_one(
                "#transcript-events-container", VerticalScroll
            )

            try:
                import json

                event_obj = TypeAdapter(Event).validate_json(event)
                formatted_event = self._convert_event_to_markdown(event_obj)

                if formatted_event:
                    # Debug: log the markdown content
                    with open("/tmp/pm_env_markdown_debug.log", "a") as f:
                        f.write("\n=== EVENT MARKDOWN ===\n")
                        f.write(f"Event type: {type(event_obj).__name__}\n")
                        f.write(f"Content:\n{formatted_event}\n")
                        f.write("=== END ===\n\n")

                    # Remove initial message if it exists
                    try:
                        initial_msg = events_container.query_one(
                            ".initial-message", Static
                        )
                        initial_msg.remove()
                    except Exception:
                        pass

                    # Check if user is at the bottom before adding
                    is_at_bottom = events_container.scroll_y >= (
                        events_container.max_scroll_y - 1
                    )

                    # Create a RichLog widget for this event
                    from rich.markdown import Markdown as RichMarkdown

                    event_log = RichLog(
                        auto_scroll=False,
                        markup=True,
                        wrap=True,
                        highlight=False,
                        classes="event-richlog",
                    )

                    # Mount the widget first
                    events_container.mount(event_log)

                    # Simple approach: extract only the FIRST header, render rest as markdown
                    lines = formatted_event.split("\n")
                    first_header = None
                    content_start_idx = 0

                    # Find first header line
                    for i, line in enumerate(lines):
                        if line.startswith("#"):
                            hash_count = len(line) - len(line.lstrip("#"))
                            first_header = line[hash_count:].strip()
                            content_start_idx = i + 1
                            break

                    # Render first header as bold text if found
                    if first_header:
                        event_log.write(f"[bold]{first_header}[/bold]\n")

                    # Render rest as markdown (preserves code blocks)
                    content = "\n".join(lines[content_start_idx:])
                    if content.strip():
                        md = RichMarkdown(
                            content,
                            justify="left",
                            code_theme="monokai",
                            inline_code_lexer="text",
                            inline_code_theme="monokai",
                        )
                        event_log.write(md)

                    # If user was at bottom, scroll to keep them there
                    if is_at_bottom:
                        events_container.scroll_end(animate=False)

            except Exception as e:
                # If parsing fails, log and skip
                with open("/tmp/pm_env_markdown_debug.log", "a") as f:
                    f.write(f"\n=== ERROR ===\n{type(e).__name__}: {e}\n")
                    import traceback

                    f.write(traceback.format_exc())
                    f.write("=== END ERROR ===\n\n")

    def clear_transcript(self) -> None:
        """Clear the console content."""
        static_content = self.query_one("#transcript-content", Static)
        events_container = self.query_one(
            "#transcript-events-container", VerticalScroll
        )

        static_content.update("Waiting for connection...")
        # Remove all event RichLogs and add initial message back
        events_container.remove_children()
        events_container.mount(
            Static("Waiting for connection...", classes="initial-message")
        )

    def _convert_event_to_markdown(self, event: Event) -> str:
        """Convert an event to markdown format using existing conversion functions."""
        markdown = ""
        match event:
            case TaskStartedEvent():
                markdown = convert_task_started_event_to_markdown(event)
            case MessageAddedEvent():
                markdown = convert_message_added_event_to_markdown(event)
            case ToolCallStartedEvent():
                markdown = convert_tool_call_started_event_to_markdown(event)
            case ToolCallCompletedEvent():
                markdown = convert_tool_call_completed_event_to_markdown(event)
            case ScoringEvent():
                markdown = convert_scoring_event_to_markdown(event)
            case ErrorEvent():
                markdown = convert_error_event_to_markdown(event)
            case (
                TaskCompletedEvent()
                | MessageChunkEvent()
                | StepCompletedEvent()
                | StepStartedEvent()
                | AnswersSubmittedEvent()
            ):
                return ""  # Skip these events
            case _:
                # For unknown events, show minimal info
                markdown = f"**{type(event).__name__}**"

        # Ensure proper spacing for markdown lists by adding blank line before and after
        if markdown:
            markdown = "\n" + markdown + "\n"
        return markdown


class RunDetailView(Vertical):
    """Right side panel showing details and transcript for selected run."""

    run_index: reactive[int | None] = reactive(None)
    show_main_console: reactive[bool] = reactive(False)

    def __init__(
        self,
        configs: Sequence[EvaluationRunConfig],
        *,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
        disabled: bool = False,
    ):
        super().__init__(name=name, id=id, classes=classes, disabled=disabled)
        self.configs: Sequence[EvaluationRunConfig] = configs

    @override
    def compose(self) -> ComposeResult:
        yield RunHeader(self.configs, id="run-header")
        yield MainConsoleView(id="main-console-view", classes="hidden")
        yield TranscriptView(id="transcript-view")

    def on_mount(self) -> None:
        """Update display when widget is mounted."""
        if self.run_index is not None:
            self.watch_run_index(self.run_index)

    def watch_run_index(self, run_index: int | None) -> None:
        """Update detail view when selected run changes."""
        header = self.query_one("#run-header", RunHeader)
        transcript = self.query_one("#transcript-view", TranscriptView)

        header.run_index = run_index
        transcript.clear_transcript()

    def watch_show_main_console(self, show_main: bool) -> None:
        """Toggle between main console and transcript view."""
        main_console = self.query_one("#main-console-view", MainConsoleView)
        transcript = self.query_one("#transcript-view", TranscriptView)
        header = self.query_one("#run-header", RunHeader)

        if show_main:
            # Show main console, hide transcript and header
            main_console.remove_class("hidden")
            transcript.add_class("hidden")
            header.add_class("hidden")
        else:
            # Show transcript, hide main console
            main_console.add_class("hidden")
            transcript.remove_class("hidden")
            header.remove_class("hidden")
