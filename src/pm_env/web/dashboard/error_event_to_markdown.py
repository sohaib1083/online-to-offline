from textwrap import dedent

from pm_env.schemas.transcript import ErrorEvent
from pm_env.web.dashboard.markdown_utils import add_code_block_to_markdown


def convert_error_event_to_markdown(event: ErrorEvent) -> str:
    markdown = dedent(f"""
        ### 💥 Error

        **Exception Type:** `{event.exception_type}`

        **Message:**
        """)

    markdown += add_code_block_to_markdown(event.message)

    return markdown
