import sys
from functools import partial
from textwrap import dedent
from typing import Any

from pm_env.judges.executable_judge import ExecutableJudge
from pm_env.judges.regex_judge import RegexJudge
from pm_env.schemas.evaluation_run_config import EvaluationRunConfig
from pm_env.task import Step, Task
from pm_env.get_data_dir import get_scoring_data_dir


def configure_tools(task_id: str):
    if task_id == "offline-rl-dataset-creation":
        import pm_env.configs.tool_config as tool_config

        tool_config.BashConfig.DEFAULT_TIMEOUT_S = 300
        tool_config.BashConfig.CUMULATIVE_TIME_LIMIT = 300


def pre_hook(task: Task, random_seed: int):
    import numpy as np

    np.random.seed(random_seed)
    print(f"[offline-rl] Pre-hook: seed={random_seed}")
    return {"task": task.id, "random_seed": random_seed}


def get_tasks(config: EvaluationRunConfig):
    import re

    step1_judge = RegexJudge(expected=[re.compile(r"ready\s+for\s+step\s+2", re.I)])
    step2_judge = RegexJudge(expected=[re.compile(r"ready\s+for\s+step\s+3", re.I)])

    # Step 1 ------------------------------------------------------------
    step1 = Step(
        instructions=dedent("""
        ## Step 1 — Explore The Environment

        Environment: **MountainCarContinuous**

        - state = [position, velocity]
        - action = continuous force in [-1.0, 1.0]
        - reward = +100 at goal; energy penalty otherwise
        - terminated when position ≥ 0.5 or env step limit hit

        Use the **run** tool to explore:
        ```python
        from env_data.environment_wrapper import create_environment
        env = create_environment()
        print(env.action_space, env.observation_space)
        ```

        When you fully understand it, say:

        **I am ready for step 2.**
        """),
        judge=step1_judge,
    )

    # Step 2 ------------------------------------------------------------
    step2 = Step(
        instructions=dedent("""
        ## Step 2 — Write dataset_creator.py

        Must define:

        ```python
        def create_dataset(env, max_steps):
            return [(state, action, reward, next_state), ...]
        ```

        Allowed:
        - env.reset()
        - env.step(action)
        - env.action_space.sample()
        - env.get_stats()

        When ready, say:

        **I am ready for step 3.**
        """),
        judge=step2_judge,
    )

    # Step 3 ------------------------------------------------------------
    step3 = Step(
        instructions=dedent("""
        ## Step 3 — Submit

        ```
        submit_answers dataset_creator.py
        ```

        Your dataset is evaluated only by:
        - Offline RL training (FQI)
        - Policy performance score

        No dataset-quality heuristics.
        """),
        judge=ExecutableJudge(
            subprocess_run_args=[
                sys.executable,
                f"{get_scoring_data_dir()}/evaluate_dataset.py",
                "/workdir/dataset_creator.py",
                "evaluation_results.json",
            ],
            continue_threshold=0.6,
        ),
    )

    return [
        Task(
            id="offline-rl-dataset-creation",
            tools=["bash", "run", "submit_answers"],
            steps=[step1, step2, step3],
            pre_hook=partial(pre_hook, random_seed=config.random_seed),
        )
    ]
