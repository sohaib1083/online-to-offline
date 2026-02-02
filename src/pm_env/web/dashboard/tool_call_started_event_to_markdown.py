import json
from textwrap import dedent

from pm_env.schemas.transcript import ToolCallStartedEvent
from pm_env.web.dashboard.markdown_utils import add_code_block_to_markdown


def convert_tool_call_started_event_to_markdown(event: ToolCallStartedEvent):
    if event.tool_call.function.name == "submit_answers":
        return _convert_submit_answers_call_to_markdown(event)

    markdown = dedent(f"""
        #### 🔧 {event.tool_call.function.name}

        """)

    if event.tool_call.function.arguments:
        try:
            arguments = json.loads(event.tool_call.function.arguments)
        except json.JSONDecodeError:
            markdown += "**Invalid arguments**\n"
            markdown += add_code_block_to_markdown(event.tool_call.function.arguments)
            return markdown

        language = None

        if "command" in arguments and arguments["command"].startswith("python -c"):
            language = "python"

        for key, value in arguments.items():
            markdown += f"**{key}**\n"
            markdown += add_code_block_to_markdown(str(value), language or "")

    return markdown


def _convert_submit_answers_call_to_markdown(event: ToolCallStartedEvent):
    markdown = dedent("""
        #### 📨 Submitting answers

        """)

    arguments = json.loads(event.tool_call.function.arguments or "{}")

    if not isinstance(arguments, dict):
        markdown += "**❗ Invalid answer format**\n"
        markdown += add_code_block_to_markdown(str(arguments))
        markdown += "\n"

    if len(arguments) == 1 and "answers" in arguments:
        answers = arguments["answers"]
    else:
        answers = arguments

    if answers:
        for key, value in answers.items():
            markdown += f"**{key}**\n"
            markdown += add_code_block_to_markdown(str(value))
            markdown += "\n\n"

    return markdown
