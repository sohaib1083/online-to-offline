from pm_env.schemas.chat import ChatCompletionMessageToolCall, Function
from pm_env.schemas.transcript import ToolCallStartedEvent
from pm_env.web.dashboard.tool_call_started_event_to_markdown import (
    convert_tool_call_started_event_to_markdown,
)


def test_tool_call_with_invalid_json_does_not_crash():
    """Test that tool calls with invalid JSON arguments are handled gracefully."""
    tool_call = ChatCompletionMessageToolCall(
        id="test_id",
        function=Function(
            name="bash",
            arguments='{"command": "cat > /wor',  # Invalid JSON - unclosed string
        ),
        type="function",
    )
    event = ToolCallStartedEvent(tool_call=tool_call)

    # This should not raise JSONDecodeError
    result = convert_tool_call_started_event_to_markdown(event)

    assert "bash" in result
    assert "Invalid" in result or "Error" in result
