# need to import like this so monkeypatching get_env_data_dir works
import os

import pm_env.judges.executable_judge
from _pytest.monkeypatch import MonkeyPatch
from pm_env.schemas.transcript import Transcript


def test_continue(transcript: Transcript, monkeypatch: MonkeyPatch) -> None:
    test_dir_abs_path = os.path.dirname(os.path.abspath(__file__))
    monkeypatch.setattr(
        pm_env.judges.executable_judge,
        "get_env_data_dir",
        lambda: f"{test_dir_abs_path}/resources/test_env_data",
    )

    subprocess_run_args = [
        "python",
        f"{test_dir_abs_path}/resources/executable_judge_testing_script.py",
        "--color",
        "green",
        "test_continue.json",
    ]

    executable_judge = pm_env.judges.executable_judge.ExecutableJudge(
        subprocess_run_args, continue_threshold=42
    )

    evaluation = executable_judge.evaluate(transcript)
    assert evaluation.score == 42
    assert evaluation.metadata["color"] == "green"
    assert (
        evaluation.metadata["number"] == "123"
    )  # make sure int 42 was converted to str
    assert evaluation.continue_task
    assert not os.path.exists("test_continue.json")


def test_no_continue(transcript: Transcript, monkeypatch: MonkeyPatch) -> None:
    test_dir_abs_path = os.path.dirname(os.path.abspath(__file__))
    monkeypatch.setattr(
        pm_env.judges.executable_judge,
        "get_env_data_dir",
        lambda: f"{test_dir_abs_path}/resources/test_env_data",
    )

    subprocess_run_args = [
        "python",
        f"{test_dir_abs_path}/resources/executable_judge_testing_script.py",
        "test_no_continue.json",
    ]

    executable_judge = pm_env.judges.executable_judge.ExecutableJudge(
        subprocess_run_args, continue_threshold=43
    )

    evaluation = executable_judge.evaluate(transcript)
    assert evaluation.score == 42
    assert evaluation.metadata["color"] == "blue"
    assert evaluation.metadata["number"] == "123"
    assert not evaluation.continue_task
    assert not os.path.exists("test_no_continue.json")


def test_subprocess_failure(transcript: Transcript) -> None:
    subprocess_run_args = [
        "whoami",
        "jack black",
    ]

    executable_judge = pm_env.judges.executable_judge.ExecutableJudge(
        subprocess_run_args, continue_threshold=1
    )

    evaluation = executable_judge.evaluate(transcript)
    assert evaluation.score == 0
    assert not evaluation.continue_task
    assert "CalledProcessError" in evaluation.metadata
    assert "stderr" in evaluation.metadata
    assert not evaluation.metadata["stderr"] == ""
    assert "stdout" in evaluation.metadata
    assert evaluation.metadata["stdout"] == ""


def test_invalid_subprocess_command(transcript: Transcript) -> None:
    subprocess_run_args = [
        "asdfjk",
        "ajskdflj",
        "asjdkf",
    ]

    executable_judge = pm_env.judges.executable_judge.ExecutableJudge(
        subprocess_run_args, continue_threshold=1
    )

    evaluation = executable_judge.evaluate(transcript)
    assert evaluation.score == 0
    assert not evaluation.continue_task
    assert "FileNotFoundError" in evaluation.metadata


def test_invalid_json(transcript: Transcript, monkeypatch: MonkeyPatch) -> None:
    test_dir_abs_path = os.path.dirname(os.path.abspath(__file__))
    monkeypatch.setattr(
        pm_env.judges.executable_judge,
        "get_env_data_dir",
        lambda: f"{test_dir_abs_path}/resources/test_env_data",
    )
    subprocess_run_args = [
        "python",
        f"{test_dir_abs_path}/resources/executable_judge_testing_script.py",
        "--invalid_json",
        "test_invalid_subprocess_run_args.json",
    ]

    executable_judge = pm_env.judges.executable_judge.ExecutableJudge(
        subprocess_run_args, continue_threshold=1
    )

    evaluation = executable_judge.evaluate(transcript)
    assert evaluation.score == 0
    assert not evaluation.continue_task
    assert "json_read_error" in evaluation.metadata
    assert not os.path.exists("test_invalid_subprocess_run_args.json")


def test_stdout_captured_on_success(
    transcript: Transcript, monkeypatch: MonkeyPatch
) -> None:
    """Test that stdout from successful scoring script is captured in metadata."""
    test_dir_abs_path = os.path.dirname(os.path.abspath(__file__))
    monkeypatch.setattr(
        pm_env.judges.executable_judge,
        "get_env_data_dir",
        lambda: f"{test_dir_abs_path}/resources/test_env_data",
    )

    subprocess_run_args = [
        "python",
        f"{test_dir_abs_path}/resources/executable_judge_testing_script.py",
        "--print-message",
        "Hello from scoring script",
        "test_stdout.json",
    ]

    executable_judge = pm_env.judges.executable_judge.ExecutableJudge(
        subprocess_run_args, continue_threshold=0
    )

    evaluation = executable_judge.evaluate(transcript)
    assert evaluation.score == 42
    assert "stdout" in evaluation.metadata
    assert "Hello from scoring script" in evaluation.metadata["stdout"]
