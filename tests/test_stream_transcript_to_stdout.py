import json
from io import StringIO
from unittest.mock import patch

import pytest
from pm_env.schemas.chat import ChatCompletionMessageToolCall, Function
from pm_env.schemas.transcript import ToolCallStartedEvent
from pm_env.transcript_streaming.stream_transcript_to_stdout import (
    stream_transcript_to_stdout,
)


@pytest.mark.asyncio
async def test_bash_tool_call_with_valid_json():
    """Test that bash tool calls with valid JSON are printed correctly."""
    tool_call = ChatCompletionMessageToolCall(
        id="test_id",
        function=Function(
            name="bash",
            arguments='{"command": "echo hello"}',
        ),
        type="function",
    )
    event = ToolCallStartedEvent(tool_call=tool_call)

    async def event_generator():
        yield event

    with patch("sys.stdout", new_callable=StringIO) as mock_stdout:
        await stream_transcript_to_stdout(event_generator())
        output = mock_stdout.getvalue()

    assert "🔧 Calling Bash:" in output
    assert "echo hello" in output


@pytest.mark.asyncio
async def test_bash_tool_call_with_invalid_json():
    """Test that bash tool calls with invalid JSON are handled gracefully."""
    # This simulates the guard case from the user's example
    tool_call = ChatCompletionMessageToolCall(
        id="test_id",
        function=Function(
            name="bash",
            arguments='{"command": "cat > /wor',  # Invalid JSON - unclosed string
        ),
        type="function",
    )
    event = ToolCallStartedEvent(tool_call=tool_call)

    async def event_generator():
        yield event

    with patch("sys.stdout", new_callable=StringIO) as mock_stdout:
        await stream_transcript_to_stdout(event_generator())
        output = mock_stdout.getvalue()

    assert "🔧 Calling Bash:" in output
    assert "Invalid arguments:" in output
    assert '{"command": "cat > /wor' in output


@pytest.mark.asyncio
async def test_bash_tool_call_with_missing_command_key():
    """Test that bash tool calls with valid JSON but missing command key are handled."""
    tool_call = ChatCompletionMessageToolCall(
        id="test_id",
        function=Function(
            name="bash",
            arguments='{"other_field": "value"}',  # Valid JSON but no "command" key
        ),
        type="function",
    )
    event = ToolCallStartedEvent(tool_call=tool_call)

    async def event_generator():
        yield event

    with patch("sys.stdout", new_callable=StringIO) as mock_stdout:
        await stream_transcript_to_stdout(event_generator())
        output = mock_stdout.getvalue()

    assert "🔧 Calling Bash:" in output
    assert "Invalid arguments:" in output
    assert '{"other_field": "value"}' in output


@pytest.mark.asyncio
async def test_bash_tool_call_with_multiline_command():
    """Test that bash tool calls with multiline commands print each line."""
    multiline_command = "echo line1\necho line2\necho line3"
    tool_call = ChatCompletionMessageToolCall(
        id="test_id",
        function=Function(
            name="bash",
            arguments=json.dumps({"command": multiline_command}),
        ),
        type="function",
    )
    event = ToolCallStartedEvent(tool_call=tool_call)

    async def event_generator():
        yield event

    with patch("sys.stdout", new_callable=StringIO) as mock_stdout:
        await stream_transcript_to_stdout(event_generator())
        output = mock_stdout.getvalue()

    assert "🔧 Calling Bash:" in output
    assert "echo line1" in output
    assert "echo line2" in output
    assert "echo line3" in output


@pytest.mark.asyncio
async def test_bash_tool_call_with_empty_json():
    """Test that bash tool calls with empty JSON object are handled."""
    tool_call = ChatCompletionMessageToolCall(
        id="test_id",
        function=Function(
            name="bash",
            arguments="{}",  # Valid JSON but empty
        ),
        type="function",
    )
    event = ToolCallStartedEvent(tool_call=tool_call)

    async def event_generator():
        yield event

    with patch("sys.stdout", new_callable=StringIO) as mock_stdout:
        await stream_transcript_to_stdout(event_generator())
        output = mock_stdout.getvalue()

    assert "🔧 Calling Bash:" in output
    assert "Invalid arguments:" in output
    assert "{}" in output


@pytest.mark.asyncio
async def test_non_bash_tool_call():
    """Test that non-bash tool calls use the default formatting."""
    tool_call = ChatCompletionMessageToolCall(
        id="test_id",
        function=Function(
            name="other_tool",
            arguments='{"param": "value"}',
        ),
        type="function",
    )
    event = ToolCallStartedEvent(tool_call=tool_call)

    async def event_generator():
        yield event

    with patch("sys.stdout", new_callable=StringIO) as mock_stdout:
        await stream_transcript_to_stdout(event_generator())
        output = mock_stdout.getvalue()

    assert "🔧 Calling tool: other_tool" in output
    assert '{"param": "value"}' in output


@pytest.mark.asyncio
async def test_bash_tool_call_with_completely_malformed_json():
    """Test bash tool calls with completely malformed JSON."""
    tool_call = ChatCompletionMessageToolCall(
        id="test_id",
        function=Function(
            name="bash",
            arguments="not json at all {[}]",  # Completely invalid
        ),
        type="function",
    )
    event = ToolCallStartedEvent(tool_call=tool_call)

    async def event_generator():
        yield event

    with patch("sys.stdout", new_callable=StringIO) as mock_stdout:
        await stream_transcript_to_stdout(event_generator())
        output = mock_stdout.getvalue()

    assert "🔧 Calling Bash:" in output
    assert "Invalid arguments:" in output
    assert "not json at all {[}]" in output


@pytest.mark.asyncio
async def test_bash_tool_call_with_empty_string_arguments():
    """Test bash tool calls when arguments is an empty string."""
    tool_call = ChatCompletionMessageToolCall(
        id="test_id",
        function=Function(
            name="bash",
            arguments="",  # Empty string - will be parsed as empty object by json.loads
        ),
        type="function",
    )
    event = ToolCallStartedEvent(tool_call=tool_call)

    async def event_generator():
        yield event

    with patch("sys.stdout", new_callable=StringIO) as mock_stdout:
        await stream_transcript_to_stdout(event_generator())
        output = mock_stdout.getvalue()

    assert "🔧 Calling Bash:" in output
    assert "Invalid arguments:" in output
