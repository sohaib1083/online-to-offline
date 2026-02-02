import re

from pm_env.judges.regex_judge import RegexJudge
from pm_env.schemas.chat import Message
from pm_env.schemas.transcript import (
    AnswersSubmittedEvent,
    MessageAddedEvent,
    Transcript,
)


def test_single_key_not_found(transcript: Transcript) -> None:
    expected_results = RegexJudge({"a": re.compile("1"), "b": re.compile("2")})

    transcript.events.append(AnswersSubmittedEvent(answers={"a": "1"}))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 0
    assert scoring.metadata == {"b": "Answer not found in transcript."}
    assert scoring.continue_task is False


def test_multiple_keys_not_found(transcript: Transcript) -> None:
    expected_results = RegexJudge(
        {"a": re.compile("1"), "b": re.compile("2"), "c": re.compile("3")}
    )

    transcript.events.append(AnswersSubmittedEvent(answers={"a": "1"}))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 0
    assert scoring.metadata == {
        "b": "Answer not found in transcript.",
        "c": "Answer not found in transcript.",
    }
    assert scoring.continue_task is False


def test_answer_values_match(transcript: Transcript):
    expected_results = RegexJudge({"a": re.compile(r".*23"), "b": re.compile(r"2")})

    transcript.events.append(AnswersSubmittedEvent(answers={"a": "123", "b": "2"}))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 1
    assert scoring.metadata == {}
    assert scoring.continue_task is True


def test_answer_value_mismatch(transcript: Transcript):
    expected_results = RegexJudge({"key": re.compile(r".*word.*")})

    transcript.events.append(AnswersSubmittedEvent(answers={"key": "hello world"}))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 0
    assert scoring.metadata == {"key": "'.*word.*' does not match 'hello world'."}
    assert scoring.continue_task is False


def test_answer_value_match_multiline(transcript: Transcript):
    expected_results = RegexJudge({"key": re.compile(r".*hello.*world.*", re.DOTALL)})

    transcript.events.append(AnswersSubmittedEvent(answers={"key": "\nhello\nworld\n"}))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 1
    assert scoring.metadata == {}
    assert scoring.continue_task is True


def test_general_value_match(transcript: Transcript):
    expected_results = RegexJudge([re.compile(r".*23")])

    transcript.events.append(MessageAddedEvent(message=Message(content="203049823984")))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 1
    assert scoring.metadata == {}
    assert scoring.continue_task is True


def test_general_value_mismatch(transcript: Transcript):
    expected_results = RegexJudge([re.compile(r"123")])

    transcript.events.append(MessageAddedEvent(message=Message(content="203049823984")))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 0
    assert scoring.metadata == {"123": "Transcript contains no match."}
    assert scoring.continue_task is False


def test_general_value_mismatch_for_mutliple_values(transcript: Transcript):
    expected_results = RegexJudge(
        [re.compile(r"123"), re.compile(r"456"), re.compile(r"20304")]
    )

    transcript.events.append(MessageAddedEvent(message=Message(content="203049823984")))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 0
    assert scoring.metadata == {
        "123": "Transcript contains no match.",
        "456": "Transcript contains no match.",
    }
    assert scoring.continue_task is False


def test_general_value_match_multiline(transcript: Transcript):
    expected_results = RegexJudge([re.compile(r".*2.*3", re.DOTALL)])

    transcript.events.append(MessageAddedEvent(message=Message(content="\n2\n03\n")))

    scoring = expected_results.evaluate(transcript)

    assert scoring.score == 1
    assert scoring.metadata == {}
    assert scoring.continue_task is True


def test_empty_answer_matching(transcript: Transcript) -> None:
    expected = RegexJudge({"a": re.compile(".*")})

    transcript.events.append(AnswersSubmittedEvent(answers={"a": ""}))

    scoring = expected.evaluate(transcript)

    assert scoring.score == 1
    assert scoring.metadata == {}
    assert scoring.continue_task is True
