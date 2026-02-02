from pathlib import Path

import pytest
from pm_env.evaluation_runner import EvaluationRunner
from pm_env.fake_model import setup_fake_model
from pm_env.mcp_servers.http_mcp_server import HttpMcpServer
from pm_env.schemas.evaluation_run_config import EvaluationRunConfig
from pm_env.schemas.http_mcp_server_config import HttpMcpServerConfig
from pm_env.schemas.run_state import RunState
from pm_env.schemas.transcript import ErrorEvent, TaskCompletedEvent, TaskStartedEvent


@pytest.mark.asyncio
async def test_fake_model(mcp_server: HttpMcpServer, tmp_path: Path):
    transcript_file = tmp_path / "transcript.json"

    config = EvaluationRunConfig(
        run_id="",
        task_id="offline-rl-dataset-creation",
        model="fake-model",
        model_api_key="fake-api-key",
        mcp_server_config=HttpMcpServerConfig(port=mcp_server.config.port),
        transcript_file=transcript_file.as_posix(),
    )

    runner = EvaluationRunner(config)

    setup_fake_model(runner)

    run_state: RunState | None = None
    async for event in runner.run():
        if not run_state:
            assert isinstance(event, TaskStartedEvent)
            run_state = RunState(event)
        else:
            run_state.apply(event)

    assert run_state is not None
    assert run_state.score == 1.0


@pytest.mark.asyncio
async def test_raises_error_if_not_enough_messages_defined(
    mcp_server: HttpMcpServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transcript_file = tmp_path / "transcript.json"

    config = EvaluationRunConfig(
        run_id="",
        task_id="offline-rl-dataset-creation",
        model="fake-model",
        model_api_key="fake-api-key",
        mcp_server_config=HttpMcpServerConfig(port=mcp_server.config.port),
        transcript_file=transcript_file.as_posix(),
    )

    runner = EvaluationRunner(config)

    monkeypatch.setattr("pm_env.fake_model.messages", [])
    setup_fake_model(runner)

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
    assert "Not enough messages defined for fake model." in error_event.message

    assert task_completed_event is not None
    assert task_completed_event.status == "error"
