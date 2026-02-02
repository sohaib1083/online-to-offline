from pathlib import Path

import pytest
from mcp.types import CallToolResult
from pm_env.schemas.transcript import ToolCallCompletedEvent
from pm_env.tools.view_lines_in_file import view_lines_in_file
from pm_env.web.dashboard.tool_call_completed_event_to_markdown import (
    convert_tool_call_completed_event_to_markdown,
)


@pytest.mark.asyncio
async def test_does_not_crash_when_used_with_view_lines_in_file_tool(tmp_path: Path):
    test_file = tmp_path / "test_file.txt"

    test_file.write_text("\n".join(str(x) for x in range(1, 10)))

    result = await view_lines_in_file(test_file, from_line=2, to_line=6)

    convert_tool_call_completed_event_to_markdown(
        ToolCallCompletedEvent(
            tool_call_id="",
            result=CallToolResult(
                content=[], structuredContent=result.structured_content
            ),
        )
    )
