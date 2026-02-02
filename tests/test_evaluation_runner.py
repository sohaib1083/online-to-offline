from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
from mcp.types import TextContent
from pm_env.evaluation_runner import (
    EvaluationRunner,
    _submit_answers,  # pyright: ignore[reportPrivateUsage]
)
from pm_env.mcp_servers.http_mcp_server import HttpMcpServer
from pm_env.schemas.chat import ChatCompletionMessageToolCall, Function
from pm_env.schemas.evaluation_run_config import EvaluationRunConfig
from pm_env.schemas.http_mcp_server_config import HttpMcpServerConfig
from pm_env.schemas.transcript import (
    ErrorEvent,
    StepStartedEvent,
    TaskCompletedEvent,
    TaskPreHookCompletedEvent,
    ToolCallCompletedEvent,
    Transcript,
)
from pm_env.task import Task


@pytest.fixture
def sample_config():
    return EvaluationRunConfig(
        run_id="test_run",
        task_id="offline-rl-dataset-creation",
        model="test_model",
        model_api_key="test_key",
        mcp_server_config=HttpMcpServerConfig(
            host="0.0.0.0",
            port=8080,
        ),
        transcript_file="",
        mongodb_uri=None,
    )


@pytest.mark.asyncio
async def test_raises_error_if_task_not_found(
    sample_config: EvaluationRunConfig, mcp_server: HttpMcpServer
):
    config = sample_config

    config.task_id = "nonexistent-task"
    config.mcp_server_config.port = mcp_server.config.port

    runner = EvaluationRunner(config)

    events = []
    async for event in runner.run():
        events.append(event)

    assert len(events) == 2

    error_event = events[0]
    assert isinstance(error_event, ErrorEvent)
    assert error_event.exception_type == "ValueError"

    task_completed_event = events[1]
    assert isinstance(task_completed_event, TaskCompletedEvent)
    assert task_completed_event.status == "error"


def test_submit_answers_raises_error_if_wrong_argument_format():
    tool_call = ChatCompletionMessageToolCall(
        id="1",
        function=Function(name="submit_answers", arguments='["key", "value"]'),
        type="function",
    )

    result, _ = _submit_answers(tool_call)

    assert result.isError is True


def test_submit_answers_converts_values_to_strings():
    tool_call = ChatCompletionMessageToolCall(
        id="1",
        function=Function(name="submit_answers", arguments='{"key": 2}'),
        type="function",
    )

    _, answers = _submit_answers(tool_call)

    assert answers == {"key": "2"}


@pytest.mark.asyncio
async def test_no_crash_on_empty_steps(
    monkeypatch: pytest.MonkeyPatch,
    sample_config: EvaluationRunConfig,
    mcp_server: HttpMcpServer,
):
    monkeypatch.setattr(
        "pm_env.evaluation_runner.load_task",
        lambda _: Task(  # pyright: ignore[reportUnknownLambdaType]
            id="empty-task",
            tools=[],
            steps=[],
        ),
    )

    sample_config.task_id = "empty-task"
    sample_config.mcp_server_config.port = mcp_server.config.port

    runner = EvaluationRunner(sample_config)

    event = None
    async for event in runner.run():
        pass

    assert event
    assert isinstance(event, TaskCompletedEvent)
    assert event.status == "passed"


@pytest.mark.asyncio
async def test_task_pre_hook_gets_executed(
    monkeypatch: pytest.MonkeyPatch,
    sample_config: EvaluationRunConfig,
    mcp_server: HttpMcpServer,
    tmp_path: Path,
):
    monkeypatch.setattr(
        "pm_env.evaluation_runner.load_task",
        lambda _: Task(  # pyright: ignore[reportUnknownLambdaType]
            id="pre-hook-task",
            tools=[],
            steps=[],
            pre_hook=lambda task: {"task_id": task.id},
        ),
    )

    transcript_file = tmp_path / "transcript.json"

    sample_config.task_id = "pre-hook-task"
    sample_config.mcp_server_config.port = mcp_server.config.port
    sample_config.transcript_file = transcript_file.as_posix()

    runner = EvaluationRunner(sample_config)

    passed = False
    async for event in runner.run():
        if isinstance(event, TaskPreHookCompletedEvent) and event.metadata == {
            "task_id": "pre-hook-task"
        }:
            passed = True

    assert passed is True


@pytest.mark.asyncio
async def test_exception_before_transcript_initialized(
    monkeypatch: pytest.MonkeyPatch,
    sample_config: EvaluationRunConfig,
    mcp_server: HttpMcpServer,
):
    def mock_load_task(_):
        raise ValueError("Task loading failed")

    monkeypatch.setattr("pm_env.evaluation_runner.load_task", mock_load_task)

    sample_config.task_id = "any-task"
    sample_config.mcp_server_config.port = mcp_server.config.port

    runner = EvaluationRunner(sample_config)

    events = []
    async for event in runner.run():
        events.append(event)

    assert len(events) == 2

    error_event = events[0]
    assert isinstance(error_event, ErrorEvent)
    assert error_event.exception_type == "ValueError"
    assert error_event.message == "Task loading failed"

    task_completed_event = events[1]
    assert isinstance(task_completed_event, TaskCompletedEvent)
    assert task_completed_event.status == "error"


@pytest.mark.asyncio
async def test_exception_after_transcript_initialized(
    monkeypatch: pytest.MonkeyPatch,
    sample_config: EvaluationRunConfig,
    mcp_server: HttpMcpServer,
    tmp_path: Path,
):
    async def mock_execute_step(self, step, mcp_client):  # pyright: ignore[reportMissingParameterType, reportUnusedParameter]
        raise RuntimeError("Step execution failed")
        yield  # pyright: ignore[reportUnreachable]

    monkeypatch.setattr(EvaluationRunner, "_execute_step", mock_execute_step)

    transcript_file = tmp_path / "transcript.json"

    sample_config.mcp_server_config.port = mcp_server.config.port
    sample_config.transcript_file = transcript_file.as_posix()

    runner = EvaluationRunner(sample_config)

    events = []
    async for event in runner.run():
        events.append(event)

    error_event = None
    task_completed_event = None
    for event in events:
        if isinstance(event, ErrorEvent):
            error_event = event
        if isinstance(event, TaskCompletedEvent):
            task_completed_event = event

    assert error_event is not None
    assert error_event.exception_type == "RuntimeError"
    assert error_event.message == "Step execution failed"

    assert task_completed_event is not None
    assert task_completed_event.status == "error"

    assert transcript_file.is_file()
    transcript = Transcript.model_validate_json(transcript_file.read_text())

    error_events_in_transcript = [
        e for e in transcript.events if isinstance(e, ErrorEvent)
    ]
    assert len(error_events_in_transcript) == 1
    assert error_events_in_transcript[0].exception_type == "RuntimeError"
    assert error_events_in_transcript[0].message == "Step execution failed"


@pytest.mark.asyncio
async def test_keyboard_interrupt_handling(
    monkeypatch: pytest.MonkeyPatch,
    sample_config: EvaluationRunConfig,
    mcp_server: HttpMcpServer,
    tmp_path: Path,
):
    async def mock_execute_step(self, step, mcp_client):  # pyright: ignore[reportMissingParameterType, reportUnusedParameter]
        raise KeyboardInterrupt()
        yield  # pyright: ignore[reportUnreachable]

    monkeypatch.setattr(EvaluationRunner, "_execute_step", mock_execute_step)

    transcript_file = tmp_path / "transcript.json"

    sample_config.mcp_server_config.port = mcp_server.config.port
    sample_config.transcript_file = transcript_file.as_posix()

    runner = EvaluationRunner(sample_config)

    events = []
    async for event in runner.run():
        events.append(event)

    error_event = None
    task_completed_event = None
    for event in events:
        if isinstance(event, ErrorEvent):
            error_event = event
        if isinstance(event, TaskCompletedEvent):
            task_completed_event = event

    assert error_event is not None
    assert error_event.exception_type == "KeyboardInterrupt"
    assert error_event.message == ""

    assert task_completed_event is not None
    assert task_completed_event.status == "error"

    assert transcript_file.is_file()
    transcript = Transcript.model_validate_json(transcript_file.read_text())

    error_events_in_transcript = [
        e for e in transcript.events if isinstance(e, ErrorEvent)
    ]
    assert len(error_events_in_transcript) == 1
    assert error_events_in_transcript[0].exception_type == "KeyboardInterrupt"


@pytest.mark.asyncio
async def test_transcript_not_saved_when_error_before_initialization(
    monkeypatch: pytest.MonkeyPatch,
    sample_config: EvaluationRunConfig,
    mcp_server: HttpMcpServer,
    tmp_path: Path,
):
    def mock_load_task(_):
        raise ValueError("Task loading failed")

    monkeypatch.setattr("pm_env.evaluation_runner.load_task", mock_load_task)

    transcript_file = tmp_path / "transcript.json"

    sample_config.task_id = "any-task"
    sample_config.mcp_server_config.port = mcp_server.config.port
    sample_config.transcript_file = transcript_file.as_posix()

    runner = EvaluationRunner(sample_config)

    events = []
    async for event in runner.run():
        events.append(event)

    assert len(events) == 2
    assert isinstance(events[0], ErrorEvent)
    assert isinstance(events[1], TaskCompletedEvent)

    assert not transcript_file.exists()


@pytest.mark.asyncio
async def test_step_counting_starts_at_zero(
    sample_config: EvaluationRunConfig,
    mcp_server: HttpMcpServer,
):
    sample_config.mcp_server_config.port = mcp_server.config.port

    runner = EvaluationRunner(sample_config)

    passed = False

    async for event in runner.run():
        if isinstance(event, StepStartedEvent):
            assert event.step >= 0
            passed = True

    assert passed, "Step counting did not start at zero"


@pytest.mark.asyncio
async def test_json_decode_error_handling_in_execute_tool_calls():
    """Test that invalid JSON in tool call arguments is handled gracefully."""
    runner = EvaluationRunner(
        EvaluationRunConfig(
            run_id="test_run",
            task_id="test_task",
            model="test_model",
            model_api_key="test_key",
            mcp_server_config=HttpMcpServerConfig(host="0.0.0.0", port=8080),
            transcript_file="",
            mongodb_uri=None,
        )
    )

    # Create a tool call with invalid JSON arguments
    tool_call = ChatCompletionMessageToolCall(
        id="test_id",
        function=Function(
            name="bash",
            arguments='{"command": "cat > /wor',  # Invalid JSON - unclosed string
        ),
        type="function",
    )

    # Create a mock MCP client
    mock_mcp_client = Mock()
    mock_mcp_client.call_tool_mcp = AsyncMock()

    events = []
    async for event in runner._execute_tool_calls([tool_call], mock_mcp_client):  # pyright: ignore[reportPrivateUsage]
        events.append(event)

    # Should have 3 events: ToolCallStartedEvent, ToolCallCompletedEvent, and MessageAddedEvent
    assert len(events) == 3

    # Verify the completed event contains an error result
    completed_event = events[1]
    assert isinstance(completed_event, ToolCallCompletedEvent)
    assert completed_event.result.isError is True
    assert isinstance(completed_event.result.content[0], TextContent)
    assert "Invalid arguments" in completed_event.result.content[0].text
    assert '{"command": "cat > /wor' in completed_event.result.content[0].text

    # Verify that call_tool_mcp was NOT called due to JSON error
    mock_mcp_client.call_tool_mcp.assert_not_called()


@pytest.mark.asyncio
async def test_json_decode_error_with_submit_answers():
    """Test that submit_answers tool call is not affected by JSON decode error handling."""
    runner = EvaluationRunner(
        EvaluationRunConfig(
            run_id="test_run",
            task_id="test_task",
            model="test_model",
            model_api_key="test_key",
            mcp_server_config=HttpMcpServerConfig(host="0.0.0.0", port=8080),
            transcript_file="",
            mongodb_uri=None,
        )
    )

    # Create a submit_answers tool call with valid JSON
    tool_call = ChatCompletionMessageToolCall(
        id="test_id",
        function=Function(
            name="submit_answers",
            arguments='{"answer": "42"}',
        ),
        type="function",
    )

    # Create a mock MCP client (should not be used for submit_answers)
    mock_mcp_client = Mock()
    mock_mcp_client.call_tool_mcp = AsyncMock()

    events = []
    async for event in runner._execute_tool_calls([tool_call], mock_mcp_client):  # pyright: ignore[reportPrivateUsage]
        events.append(event)

    # Should have 4 events: ToolCallStartedEvent, ToolCallCompletedEvent, AnswersSubmittedEvent, and MessageAddedEvent
    assert len(events) == 4

    # Verify call_tool_mcp was not called (submit_answers is handled separately)
    mock_mcp_client.call_tool_mcp.assert_not_called()


@pytest.mark.asyncio
async def test_guard_case_malformed_json_cat_redirect():
    """Test the specific guard case: '{"command": "cat > /wor' triggers proper error handling."""
    runner = EvaluationRunner(
        EvaluationRunConfig(
            run_id="test_run",
            task_id="test_task",
            model="test_model",
            model_api_key="test_key",
            mcp_server_config=HttpMcpServerConfig(host="0.0.0.0", port=8080),
            transcript_file="",
            mongodb_uri=None,
        )
    )

    # This is the exact guard case that should trigger the error handling
    tool_call = ChatCompletionMessageToolCall(
        id="guard_test_id",
        function=Function(
            name="bash",
            arguments='{"command": "cat > /wor',  # Unclosed string - the guard case
        ),
        type="function",
    )

    # Create a mock MCP client
    mock_mcp_client = Mock()
    mock_mcp_client.call_tool_mcp = AsyncMock()

    events = []
    async for event in runner._execute_tool_calls([tool_call], mock_mcp_client):  # pyright: ignore[reportPrivateUsage]
        events.append(event)

    # Verify the error was caught and handled
    assert len(events) == 3

    # Check the ToolCallCompletedEvent has the error
    completed_event = events[1]
    assert isinstance(completed_event, ToolCallCompletedEvent)
    assert completed_event.result.isError is True
    assert isinstance(completed_event.result.content[0], TextContent)
    assert "Error: Invalid arguments" in completed_event.result.content[0].text
    assert '{"command": "cat > /wor' in completed_event.result.content[0].text

    # Verify MCP client was never called due to JSON parsing failure
    mock_mcp_client.call_tool_mcp.assert_not_called()
