import json
import shlex
from pathlib import Path

from fastmcp.tools.tool import ToolResult
from mcp.types import TextContent
from pm_env.tools.bash import bash


async def replace_in_file(file_path: Path, old: str, new: str) -> ToolResult:
    """Replace all occurrences of `old` with `new` in the file at `file_path`.

    Use absolute paths.
    """
    if not file_path.is_absolute():
        raise ValueError(f"File path must be absolute: {file_path}")

    if not file_path.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")

    # Use bash tool to get async execution and correct permission handling
    bash_tool = bash()

    try:
        escaped_path = shlex.quote(str(file_path))

        result: ToolResult = await bash_tool(command=f"cat {escaped_path}")
        assert isinstance(result.content[0], TextContent)
        old_content = json.loads(result.content[0].text)["stdout"]

        new_content = old_content.replace(old, new)

        # Use here-document for safe content handling
        temp_file = f"/tmp/replace_temp_{hash(str(escaped_path))}"
        escaped_temp_path = shlex.quote(temp_file)

        with open(escaped_temp_path, "w", encoding="utf-8") as outfile:
            outfile.write(new_content)

        command = f"mv {escaped_temp_path} {escaped_path}"
        await bash_tool(command=command)

        return ToolResult(structured_content={"result": "Replacement successful"})
    finally:
        await bash_tool.dispose()
