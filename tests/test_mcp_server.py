import json
from pathlib import Path

import pytest
from fastmcp import Client
from mcp.types import TextContent
from pm_env.mcp_servers.http_mcp_server import HttpMcpServer
from pm_env.mcp_servers.mcp_server import McpServer
from pm_env.schemas.http_mcp_server_config import HttpMcpServerConfig


def test_raises_error_if_tool_not_found():
    mcp_server = McpServer("")

    with pytest.raises(RuntimeError, match="Tool 'nonexistent-tool' not found"):
        mcp_server.register_tools(["nonexistent-tool"])


@pytest.mark.asyncio
async def test_mcp_server_register_function_tool(tmp_path: Path):
    mcp_server = McpServer("")
    mcp_server.register_tools(["replace_in_file"])

    assert mcp_server.registered_tools == {"replace_in_file"}

    file = tmp_path / "test.txt"
    file.write_text("Hello, world!")

    async with Client(mcp_server.server) as client:
        # Valid tool call
        result = await client.call_tool(
            "replace_in_file",
            {"file_path": str(file), "old": "world", "new": "universe"},
        )
        assert result.data["result"] == "Replacement successful"
        assert result.is_error is False

        # Invalid tool call
        result = await client.call_tool_mcp(
            "replace_in_file", {"file": 12, "old": "world", "new": "universe"}
        )
        assert result.isError is True


@pytest.mark.asyncio
async def test_register_class_tool():
    mcp_server = HttpMcpServer(config=HttpMcpServerConfig())
    mcp_server.register_tools(["bash"])

    async with Client(mcp_server.server) as client:
        result = await client.call_tool("bash", arguments={"command": "Hello world"})

        assert isinstance(result.content[0], TextContent)
        assert json.loads(result.content[0].text)["stdout"] == ""
