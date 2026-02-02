import uuid
from collections import deque
from typing import cast

import anyio
import pydantic
import streamlit as st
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
from pydantic import TypeAdapter
from streamlit.delta_generator import DeltaGenerator
from streamlit.runtime.scriptrunner_utils.exceptions import StopException

style = """
    <style>

    /* Style run headers */
    [class*="run_header"] {
        padding: 8px !important;
        border-radius: 4px !important;
    }
    [class*="unfinished_run_header"] {
        background-color: #d3d3d355 !important;
        color: white !important;
    }
    [class*="passed_run_header"] {
        background-color: green !important;
        color: white !important;
    }
    [class*="failed_run_header"] {
        background-color: red !important;
        color: white !important;
    }
    [class*="error_run_header"] {
        background-color: orange !important;
        color: white !important;
    }

    /* Style run containers based on the run status */
    [class*="task_container"] {
        border-radius: 4px !important;
        padding: 8px !important;
    }
    [class*="unfinished_task_container"] {
        border: 1px solid gray !important;
    }
    [class*="passed_task_container"] {
        border: 1px solid green !important;
    }
    [class*="failed_task_container"] {
        border: 1px solid red !important;
    }
    [class*="error_task_container"] {
        border: 1px solid orange !important;
    }

    </style>
"""


async def render_transcript(
    event_column: DeltaGenerator, event_queue: deque[str], shutdown_event: anyio.Event
):
    """Reads events from the queue and updates the UI."""
    events = []

    event_column.markdown(style, unsafe_allow_html=True)

    container = event_column.empty()
    break_when_events_empty = False

    run_state: RunState | None = None

    while True:
        if shutdown_event.is_set():
            break_when_events_empty = True

        try:
            event = cast(Event, TypeAdapter(Event).validate_json(event_queue.popleft()))

            if run_state is None:
                assert isinstance(event, TaskStartedEvent)
                run_state = RunState(event)
            else:
                run_state.apply(event)

            assert run_state is not None

            events.append(event)

            markdowns = []

            i_event = 0

            while i_event < len(events):
                event = events[i_event]

                markdown = convert_event_to_markdown(event)

                if not markdown:
                    i_event += 1
                    continue

                markdowns.append(markdown)

                if isinstance(event, ToolCallStartedEvent):
                    # Merge tool call started and completed events
                    if i_event + 1 < len(events) and isinstance(
                        events[i_event + 1], ToolCallCompletedEvent
                    ):
                        i_event += 1
                        completed_event = events[i_event]
                        tool_call_completed = (
                            convert_tool_call_completed_event_to_markdown(
                                completed_event,
                                is_submit_answers_call=event.tool_call.function.name
                                == "submit_answers",
                            )
                        )
                        tool_call_started = markdowns.pop()
                        markdowns.append(tool_call_completed)
                        markdowns.append(tool_call_started)

                if i_event < len(events) - 1:
                    markdowns.append("---")

                i_event += 1

            if markdowns[-1] == "---":
                markdowns.pop()

            with container.container():
                with st.container(key=get_header_key(run_state)):
                    st.markdown(build_run_header(run_state))

                with st.container(key=get_container_key(run_state)):
                    for markdown in reversed(markdowns):
                        st.markdown(markdown)

        except StopException:
            break
        except IndexError:
            if break_when_events_empty:
                break
            await anyio.sleep(0.1)
        except pydantic.ValidationError:
            pass


def convert_event_to_markdown(event: Event) -> str:
    """Converts an event to a markdown string for display in the dashboard."""
    match event:
        case TaskStartedEvent():
            return convert_task_started_event_to_markdown(event)
        case MessageAddedEvent():
            return convert_message_added_event_to_markdown(event)
        case ToolCallStartedEvent():
            return convert_tool_call_started_event_to_markdown(event)
        case ToolCallCompletedEvent():
            return convert_tool_call_completed_event_to_markdown(event)
        case ScoringEvent():
            return convert_scoring_event_to_markdown(event)
        case ErrorEvent():
            return convert_error_event_to_markdown(event)
        case TaskCompletedEvent():
            return ""
        case MessageChunkEvent():
            return ""
        case StepStartedEvent():
            return ""
        case AnswersSubmittedEvent():
            return ""
        case StepCompletedEvent():
            return ""
        case _:
            event_name = type(event).__name__
            event_str = (
                f"**{event_name}**\n```json\n{event.model_dump_json(indent=2)}\n```"
            )
            return event_str


def build_run_header(run_state: RunState) -> str:
    header = f"**Run ID: {run_state.run_id or 'N/A'}**\n\n"
    header += f"**Task ID: {run_state.task_id}**\n\n"

    if run_state.status == "running":
        progress_bar_step = min(run_state.n_steps, 10)
        progress_bar = "=" * round(
            run_state.current_step / run_state.n_steps * progress_bar_step
        ) + "_" * (
            round(
                (run_state.n_steps - run_state.current_step)
                / run_state.n_steps
                * progress_bar_step
            )
        )
        header += "**Current Step: "
        if run_state.n_steps >= 3:
            header += f"[{progress_bar}] "
        header += f"{run_state.current_step + 1}/{run_state.n_steps}**\n\n"
    elif run_state.status == "passed":
        header += "**Status: Passed**\n\n"
    elif run_state.status == "failed":
        header += "**Status: Failed**\n\n"
    elif run_state.status == "error":
        header += "**Status: Error**\n\n"

    if run_state.status == "running":
        header += f"**Current Score: {run_state.score if run_state.score is not None else 'N/A'}**\n\n"
    elif run_state.status == "error":
        header += f"**Score: {run_state.score if run_state.score is not None else 'N/A'}**\n\n"
    else:
        assert run_state.score is not None
        header += f"**Final Score: {run_state.score}**\n\n"

    return header


def get_container_key(run_state: RunState):
    if run_state.status == "passed":
        return f"passed_task_container_{uuid.uuid4()}"
    elif run_state.status == "failed":
        return f"failed_task_container_{uuid.uuid4()}"
    elif run_state.status == "error":
        return f"error_task_container_{uuid.uuid4()}"
    else:
        return f"unfinished_task_container_{uuid.uuid4()}"


def get_header_key(run_state: RunState):
    if run_state.status == "passed":
        return f"passed_run_header_{uuid.uuid4()}"
    elif run_state.status == "failed":
        return f"failed_run_header_{uuid.uuid4()}"
    elif run_state.status == "error":
        return f"error_run_header_{uuid.uuid4()}"
    else:
        return f"unfinished_run_header_{uuid.uuid4()}"
