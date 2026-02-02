import json

import pytest
import typer
from pm_env.entrypoints_legacy import list_tasks, run


def test_raises_error_if_trying_to_run_multiple_runs_without_containerization(
    capsys: pytest.CaptureFixture[str],
):
    with pytest.raises(typer.Abort):
        run(config="", containerized=False, n_parallel=2)

    _, stderr = capsys.readouterr()
    assert "Cannot run multiple runs without containerization." in stderr


def test_raises_error_if_trying_to_mount_dev_files_without_containerization(
    capsys: pytest.CaptureFixture[str],
):
    with pytest.raises(typer.Abort):
        run(config="", containerized=False, dev=True)

    _, stderr = capsys.readouterr()
    assert "Cannot use the `--dev` option without containerization." in stderr


def test_list_tasks_human_readable_output(capsys: pytest.CaptureFixture[str]):
    list_tasks(json_output=False)

    stdout, _ = capsys.readouterr()
    assert "Available tasks:" in stdout
    assert "offline-rl-dataset-creation" in stdout


def test_list_tasks_json_output(capsys: pytest.CaptureFixture[str]):
    list_tasks(json_output=True)

    stdout, _ = capsys.readouterr()
    tasks = json.loads(stdout)

    assert isinstance(tasks, list)
    assert len(tasks) > 0

    task = tasks[0]
    assert "id" in task
    assert "tools" in task
    assert isinstance(task["id"], str)
    assert isinstance(task["tools"], list)
