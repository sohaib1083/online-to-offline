import json
import shlex
from pathlib import Path

from fastmcp.tools.tool import ToolResult
from mcp.types import TextContent
from pm_env.configs.tool_config import ViewLinesConfig
from pm_env.tools.bash import bash


class ViewLinesInFileToolResult(ToolResult):
    def __init__(self, file_path: str, from_line: int, to_line: int, content: str):
        super().__init__(
            structured_content={
                "file_path": file_path,
                "from_line": from_line,
                "to_line": to_line,
                "content": content,
            }
        )


async def view_lines_in_file(
    file_path: Path, from_line: int, to_line: int
) -> ViewLinesInFileToolResult:
    """Read lines `from_line` to `to_line` (both inclusive) from the file at `file_path`.

    Use absolute paths."""

    if from_line < 1:
        raise ValueError("`from_line` must be greater than or equal to 1")

    if to_line < from_line:
        raise ValueError("`to_line` must be greater than or equal to `from_line`")

    if to_line - from_line + 1 > ViewLinesConfig.MAX_LINES:
        raise ValueError(f"Can only view {ViewLinesConfig.MAX_LINES} lines at a time")

    if not file_path.is_absolute():
        raise ValueError("File path must be absolute")

    if not file_path.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")

    # Use bash tool to get async execution and correct permission handling
    bash_tool = bash()

    try:
        escaped_path = shlex.quote(str(file_path))
        escaped_from_line = str(from_line)
        escaped_to_line = str(to_line)
        result = await bash_tool(
            command=f"sed -n '{escaped_from_line},{escaped_to_line}p;{int(escaped_to_line) + 1}q' {escaped_path}"
        )

        assert isinstance(result.content[0], TextContent)
        content = json.loads(result.content[0].text)["stdout"]

        return ViewLinesInFileToolResult(
            file_path=str(file_path),
            from_line=from_line,
            to_line=to_line,
            content=content,
        )
    finally:
        await bash_tool.dispose()
