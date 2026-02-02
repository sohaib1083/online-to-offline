from pm_env.schemas.transcript import ToolCallCompletedEvent
from pm_env.web.dashboard.markdown_utils import add_code_block_to_markdown


def convert_tool_call_completed_event_to_markdown(
    event: ToolCallCompletedEvent, is_submit_answers_call: bool = False
):
    if is_submit_answers_call and not event.result.isError:
        return ""

    markdown = "##### Result\n\n"

    if event.result.structuredContent:
        for key, value in event.result.structuredContent.items():
            markdown += f"**{key}**\n"
            markdown += add_code_block_to_markdown(value)

    return markdown
