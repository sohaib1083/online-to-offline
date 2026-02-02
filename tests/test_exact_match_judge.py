from pm_env.judges.exact_match_judge import ExactMatchJudge
from pm_env.schemas.transcript import AnswersSubmittedEvent, Transcript


def test_good_case(transcript: Transcript) -> None:
    expected_results = ExactMatchJudge({"a": "1", "b": "2"})

    transcript.events.append(AnswersSubmittedEvent(answers={"a": "1", "b": "2"}))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 1
    assert scoring.metadata == {}
    assert scoring.continue_task is True


def test_single_tag_not_found(transcript: Transcript) -> None:
    expected_results = ExactMatchJudge({"a": "1", "b": "2"})

    transcript.events.append(AnswersSubmittedEvent(answers={"a": "1"}))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 0
    assert scoring.metadata == {"b": "Answer not found in transcript."}
    assert scoring.continue_task is False


def test_multiple_tags_not_found(transcript: Transcript) -> None:
    expected_results = ExactMatchJudge({"a": "1", "b": "2", "c": "3"})

    transcript.events.append(AnswersSubmittedEvent(answers={"a": "1"}))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 0
    assert scoring.metadata == {
        "b": "Answer not found in transcript.",
        "c": "Answer not found in transcript.",
    }
    assert scoring.continue_task is False


def test_metadata_on_wrong_result(transcript: Transcript) -> None:
    expected_results = ExactMatchJudge({"a": "1", "b": "2"})

    transcript.events.append(AnswersSubmittedEvent(answers={"a": "1", "b": "3"}))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 0
    assert scoring.metadata == {"b": "Expected 2, but got 3."}
    assert scoring.continue_task is False


def test_expected_results_get_converted_to_strings_before_comparison(
    transcript: Transcript,
) -> None:
    expected = ExactMatchJudge({"a": 1, "b": 2})

    transcript.events.append(AnswersSubmittedEvent(answers={"a": "1", "b": "2"}))

    scoring = expected.evaluate(transcript)

    assert scoring.score == 1
    assert scoring.metadata == {}
    assert scoring.continue_task is True


def test_empty_answer_matching(transcript: Transcript) -> None:
    expected = ExactMatchJudge({"a": ""})

    transcript.events.append(AnswersSubmittedEvent(answers={"a": ""}))

    scoring = expected.evaluate(transcript)

    assert scoring.score == 1
    assert scoring.metadata == {}
    assert scoring.continue_task is True
