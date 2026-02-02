from textwrap import dedent

from pm_env.schemas.transcript import TaskStartedEvent


def convert_task_started_event_to_markdown(event: TaskStartedEvent):
    markdown = dedent(f"""
        #### Run Started

        ID: {event.run_id if event.run_id else "N/A"}

        Task: {event.task_id}
        """)

    return markdown
