import json
import os
import subprocess
import tempfile
from typing import Final, override

from pm_env.get_data_dir import get_env_data_dir
from pm_env.judges.judge import Judge
from pm_env.schemas.scoring import Scoring
from pm_env.schemas.transcript import Transcript


class ExecutableJudge(Judge):
    """
    Runs an arbitrary executable from the model's working
    directory.

    Example use cases:
    1. Ask student to train a RL agent on CartPolev1 and save the agent to
    to 'agent.pt2'. Then you can use ExecutableJudge with a custom testing
    script to load this agent, run it on the CartPole environment, and
    evaluate performance.
    2. Ask model to curate a subset of a dataset for improved training to
    target a specific capability (i.e. subset CommonCrawl for math capabilities).
    Ask the model to save the dataset subset to a local file. Test by running
    your own optimized training script on this dataset subset, and then
    evaling however you see fit. (This way the model can 'submit' a large
    amount of data without using a lot of tokens to do so).

    Check out the 'executable-judge-example' in the example environments repo for
    example usage.

    Note this judge does not look at the model transcript at all.
    """

    def __init__(
        self,
        subprocess_run_args: list[str],
        continue_threshold: float = -1,
    ) -> None:
        """
        subprocess_run_args should contain all args for your executable
        (including the executable itself)
        i.e., if your testing executable is a python script saved to scoring_dir/:

        subprocess_run_args =
        [
          sys.executable,
          f'{get_scoring_data_dir()}/my_testing_script.py',
          'my_arg1',
          'executable_output_file.json',
        ]
        IMPORTANT NOTE 1:
        Note the usage of 'sys.executable' above instead of 'python' - this ensures
        your script is with the correct python interpreter (in the correct virtual
        environment).

        IMPORTANT NOTE 2:
        Your executable should always take a filepath (executable_output_file.json) as its final
        argument, and then save the testing results to that file in the following format:
        { 'score' : <score>,
          'metadata': <metadata dictionary> }
        ExecutableJudge will in fact modify this path to point to a file
        within a temporary directory, so that it is deleted after judging is finished.

        Note that the values of the metadata dictionary must support .__str__()

        The task is continued if the score is greater than or equal to continue_threshold.
        """
        self.subprocess_run_args: Final = subprocess_run_args
        self.continue_threshold: Final = continue_threshold

    @override
    def evaluate(self, transcript: Transcript) -> Scoring:
        with tempfile.TemporaryDirectory() as temp_dir:
            self.subprocess_run_args[-1] = (
                f"{temp_dir}/{os.path.basename(self.subprocess_run_args[-1])}"
            )

            try:
                result = subprocess.run(
                    self.subprocess_run_args,
                    cwd=get_env_data_dir(),
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=300,  # 5 minutes timeout for scoring
                )
            except subprocess.CalledProcessError as e:
                score = 0
                metadata = {
                    "CalledProcessError": str(e),
                    "stderr": e.stderr,
                    "stdout": e.stdout,
                }
                continue_task = False
                return Scoring(score, metadata, continue_task)
            except subprocess.TimeoutExpired as e:
                score = 0
                metadata = {
                    "TimeoutError": f"Evaluation timed out after 5 minutes: {str(e)}",
                    "stderr": e.stderr.decode("utf-8") if e.stderr else "",
                    "stdout": e.stdout.decode("utf-8") if e.stdout else "",
                }
                continue_task = False
                return Scoring(score, metadata, continue_task)
            except FileNotFoundError as e:
                score = 0
                metadata = {"FileNotFoundError": str(e)}
                continue_task = False
                return Scoring(score, metadata, continue_task)

            try:
                with open(self.subprocess_run_args[-1]) as f:
                    results = json.load(f)
                    continue_task = results["score"] >= self.continue_threshold
                    # Add stdout to metadata if it was captured
                    metadata = {k: str(v) for k, v in results["metadata"].items()}
                    if result.stdout:
                        metadata["stdout"] = result.stdout
                    return Scoring(
                        results["score"],
                        metadata,
                        continue_task,
                    )
            except (json.JSONDecodeError, UnicodeDecodeError, OSError, KeyError) as e:
                score = 0
                metadata = {"json_read_error": str(e)}
                continue_task = False
                return Scoring(score, metadata, continue_task)
