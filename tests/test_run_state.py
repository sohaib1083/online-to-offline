import pytest
from pm_env.schemas.run_state import RunState
from pm_env.schemas.scoring import Scoring
from pm_env.schemas.transcript import (
    MetadataEvent,
    ScoringEvent,
    StepStartedEvent,
    TaskCompletedEvent,
    TaskPreHookCompletedEvent,
    TaskStartedEvent,
)


@pytest.fixture
def run_state():
    return RunState(
        task_started_event=TaskStartedEvent(
            run_id="run_id",
            task_id="task_id",
            random_seed=0,
            n_steps=42,
        )
    )


def test_init(run_state: RunState):
    assert run_state.run_id == "run_id"
    assert run_state.task_id == "task_id"
    assert run_state.random_seed == 0
    assert run_state.n_steps == 42
    assert run_state.status == "running"
    assert run_state.start_time
    assert run_state.score is None


def test_metadata_event(run_state: RunState):
    metadata = {"key": "value"}
    run_state.apply(MetadataEvent(metadata=metadata))

    assert run_state.metadata == metadata


def test_task_pre_hook_completed_event(run_state: RunState):
    metadata = {"key": "value"}
    run_state.apply(TaskPreHookCompletedEvent(metadata=metadata))

    assert run_state.metadata == metadata


def test_step_started_event(run_state: RunState):
    run_state.apply(StepStartedEvent(step=5))

    assert run_state.current_step == 5


def test_scoring_event(run_state: RunState):
    score = 0.5
    run_state.apply(
        ScoringEvent(scoring=Scoring(score=score, metadata={}, continue_task=True))
    )

    assert run_state.score == score


def test_task_completed_event(run_state: RunState):
    run_state.apply(TaskCompletedEvent(status="passed"))

    assert run_state.status == "passed"
