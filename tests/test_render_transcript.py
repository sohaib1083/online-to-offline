import pytest
from pm_env.schemas.run_state import RunState
from pm_env.schemas.transcript import TaskStartedEvent
from pm_env.web.dashboard.render_transcript import (
    build_run_header,
    get_container_key,
    get_header_key,
)


@pytest.fixture
def run_state():
    return RunState(
        TaskStartedEvent(run_id="run_123", task_id="task_456", random_seed=0, n_steps=2)
    )


def test_get_container_key_with_passed_status(run_state: RunState):
    run_state.status = "passed"
    key = get_container_key(run_state)
    assert key.startswith("passed_task_container_")


def test_get_container_key_with_failed_status(run_state: RunState):
    run_state.status = "failed"
    key = get_container_key(run_state)
    assert key.startswith("failed_task_container_")


def test_get_container_key_with_error_status(run_state: RunState):
    run_state.status = "error"
    key = get_container_key(run_state)
    assert key.startswith("error_task_container_")


def test_get_container_key_with_running_status(run_state: RunState):
    run_state.status = "running"
    key = get_container_key(run_state)
    assert key.startswith("unfinished_task_container_")


def test_get_header_key_with_passed_status(run_state: RunState):
    run_state.status = "passed"
    key = get_header_key(run_state)
    assert key.startswith("passed_run_header_")


def test_get_header_key_with_failed_status(run_state: RunState):
    run_state.status = "failed"
    key = get_header_key(run_state)
    assert key.startswith("failed_run_header_")


def test_get_header_key_with_error_status(run_state: RunState):
    run_state.status = "error"
    key = get_header_key(run_state)
    assert key.startswith("error_run_header_")


def test_get_header_key_with_running_status(run_state: RunState):
    run_state.status = "running"
    key = get_header_key(run_state)
    assert key.startswith("unfinished_run_header_")


def test_build_run_header_with_passed_status(run_state: RunState):
    run_state.status = "passed"
    run_state.score = 1.0
    header = build_run_header(run_state)
    assert "Run ID: run_123" in header
    assert "Task ID: task_456" in header
    assert "Status: Passed" in header
    assert "Final Score: 1.0" in header


def test_build_run_header_with_failed_status(run_state: RunState):
    run_state.status = "failed"
    run_state.score = 0.0
    header = build_run_header(run_state)
    assert "Run ID: run_123" in header
    assert "Task ID: task_456" in header
    assert "Status: Failed" in header
    assert "Final Score: 0.0" in header


def test_build_run_header_with_error_status(run_state: RunState):
    run_state.status = "error"
    run_state.score = 0.5
    header = build_run_header(run_state)
    assert "Run ID: run_123" in header
    assert "Task ID: task_456" in header
    assert "Status: Error" in header
    assert "Score: 0.5" in header


def test_build_run_header_with_error_status_and_no_score(run_state: RunState):
    run_state.status = "error"
    header = build_run_header(run_state)
    assert "Run ID: run_123" in header
    assert "Task ID: task_456" in header
    assert "Status: Error" in header
    assert "Score: N/A" in header


def test_build_run_header_with_running_status(run_state: RunState):
    run_state.status = "running"
    run_state.score = 0.5
    header = build_run_header(run_state)
    assert "Run ID: run_123" in header
    assert "Task ID: task_456" in header
    assert "Current Step:" in header
    assert "1/2" in header
    assert "Current Score: 0.5" in header
    assert "Status:" not in header


def test_build_run_header_with_running_status_and_no_score(run_state: RunState):
    run_state.status = "running"
    header = build_run_header(run_state)
    assert "Run ID: run_123" in header
    assert "Task ID: task_456" in header
    assert "Current Score: N/A" in header
