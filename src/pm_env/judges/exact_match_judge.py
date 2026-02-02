from typing import Any, Final, override

from pm_env.judges.judge import Judge
from pm_env.schemas.scoring import Metadata, Score, Scoring
from pm_env.schemas.transcript import Transcript


class ExactMatchJudge(Judge):
    """Answers from the transcript must exactly match the expected values.

    Values get converted to strings before comparison.
    """

    def __init__(self, expected: dict[str, Any]) -> None:
        self.expected: Final = expected

    @override
    def evaluate(self, transcript: Transcript) -> Scoring:
        score: Score = 1.0
        metadata: Metadata = {}

        for key, value in self.expected.items():
            failure_reason = _check_exact_value(transcript, key, value)

            if failure_reason:
                score = 0.0
                metadata[key] = failure_reason

        return Scoring(score, metadata, score == 1.0)


def _check_exact_value(transcript: Transcript, key: str, expected: str) -> str | None:
    """Checks if an answer in the `transcript` matches the `expected` value.

    Returns None if it matches, or an error message if it does not.
    """
    value = transcript.answers.get(key)

    if value is None:
        return "Answer not found in transcript."
    else:
        if value == str(expected):
            return None
        else:
            return f"Expected {expected}, but got {value}."
