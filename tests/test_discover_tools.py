import pytest
from pm_env.mcp_servers.discover_tools import discover_tools


@pytest.mark.asyncio
async def test_tool_discovery():
    tools = discover_tools()

    assert "bash" in tools
    assert "replace_in_file" in tools
    assert "view_lines_in_file" in tools
