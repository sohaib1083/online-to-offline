from dataclasses import dataclass
from typing import override

from pm_env.load_task import load_task
from pm_env.mcp_servers.discover_tools import discover_tools
from pm_env.mcp_servers.mcp_server import McpServer
from pm_env.schemas.chat import Message
from pm_env.schemas.evaluation_run_config import EvaluationRunConfig
from pm_env.schemas.http_mcp_server_config import HttpMcpServerConfig
from pm_env.schemas.scoring import Scoring
from pm_env.schemas.transcript import (
    AnswersSubmittedEvent,
    MessageAddedEvent,
    Transcript,
)
from pm_env.task import Task
from pm_env.tasks import configure_tools
from pydantic import Field


def get_config(task_id: str, use_hints: bool) -> EvaluationRunConfig:
    return EvaluationRunConfig(
        run_id="",
        task_id=task_id,
        model="",
        model_api_key="",
        random_seed=0,
        mcp_server_config=HttpMcpServerConfig(),
        transcript_file=None,
        use_hints=use_hints,
    )


@dataclass(kw_only=True, frozen=True)
class Grade:
    """The grade to return within the mcp.grade_problem tool."""

    subscores: dict[str, float]
    weights: dict[str, float]
    metadata: dict[str, str] | None = None


class TaigaMcpServer(McpServer):
    """An MCP server that enables executing evaluation runs on the Taiga platform."""

    def __init__(self):
        super().__init__("Taiga MCP Server")
        self._register_taiga_tools()
        # We don't register tools through the `register_tools` tool, so we
        # remove it. This prevents it from being exposed to the model.
        self.server.remove_tool("register_tools")
        self.pm_transcript: Transcript = Transcript(run_id="")
        self.task: Task | None = None

    @override
    def run(self):
        self.server.run(transport="stdio")

    def _register_taiga_tools(self):
        @self.server.tool()
        async def setup_problem(  # pyright: ignore[reportUnusedFunction]
            problem_id: str = Field(description="The id of the problem to solve"),  # pyright: ignore[reportCallInDefaultInitializer]
            use_hinted_problem: bool = Field(
                description="If true, setup a 'hinted' version of the problem which gives more guidance",
                default=True,
            ),  # pyright: ignore[reportCallInDefaultInitializer]
        ) -> str:
            """Starts the environment and returns the problem statement"""

            # Taiga requests unhinted problems append "_unhinted" to problem_id
            if not use_hinted_problem:
                problem_id = problem_id.split("_unhinted")[0]

            self.task = load_task(get_config(problem_id, use_hints=use_hinted_problem))
            configure_tools(
                self.task.id
            )  # update tool configuration before importing them
            if self.task.pre_hook is not None:
                self.task.pre_hook(self.task)

            required_tools = self.task.tools

            if required_tools is None:
                required_tools = discover_tools()

            if required_tools and "submit_answers" in required_tools:
                # We have to special-case (catch calls) to `submit_answers` because it is
                # only a stub in `pm_env.tools`.
                required_tools.remove("submit_answers")
                self.server.tool()(self.submit_answers)

            self.register_tools(required_tools)

            prompt = "\n\n".join(step.instructions for step in self.task.steps)

            return prompt

        @self.server.tool()
        async def grade_problem(  # pyright: ignore[reportUnusedFunction]
            problem_id: str,
            transcript: str = Field(  # pyright: ignore[reportCallInDefaultInitializer]
                description="The entire transcript produced by the model and its tool calls"
            ),
            use_hinted_problem: bool = Field(
                description="If true, setup a 'hinted' version of the problem which gives more guidance",
                default=True,
            ),  # pyright: ignore[reportCallInDefaultInitializer]
        ) -> Grade:
            """Check your solution for grading. Returns a Grade object making sure to include all components that make up the score as subscores."""
            # Our judges work on *our* definition of a transcript that contains messages and (potentially) answers.
            # To grade a problem, we create a transcript object, stuff the transcript that we receive from Taiga into a message
            # inside it, add the answers that we tracked via the calls to `submit_answers`, and then call the judges
            # for each step one by one.

            # Taiga requests unhinted problems append "_unhinted" to problem_id
            if not use_hinted_problem:
                problem_id = problem_id.split("_unhinted")[0]

            # taiga mcp servers may be restarted during tasks, so we may need to re-run the task pre_hook.
            if self.task is None:
                self.task = load_task(
                    get_config(problem_id, use_hints=use_hinted_problem)
                )
                if self.task.pre_hook is not None:
                    self.task.pre_hook(self.task)

            self.pm_transcript.events.append(
                MessageAddedEvent(message=Message(content=transcript))
            )

            scoring: Scoring | None = None

            for step in self.task.steps:
                scoring = step.judge.evaluate(self.pm_transcript)

                if not scoring.continue_task:
                    break

            assert scoring is not None

            grade = Grade(
                subscores={"score": scoring.score},
                weights={"score": 1.0},
                metadata=scoring.metadata,
            )

            return grade

    def submit_answers(self, answers: dict[str, str]) -> str:
        """Each entry in `answers` is one answer. Can be called multiple times to add more answers.

        Example for the question "What is the capital of France? How big is the population?":
            submit_answers({"capital": "Paris", "population": "11.3 million"})
        """
        self.pm_transcript.events.append(AnswersSubmittedEvent(answers=answers))
        return "Submitted successfully"


def run_server():
    server = TaigaMcpServer()
    server.run()


if __name__ == "__main__":
    run_server()
