from pm_env.schemas.chat import Message
from pm_env.schemas.transcript import (
    AnswersSubmittedEvent,
    ErrorEvent,
    MessageAddedEvent,
    Transcript,
)


def test_retrieving_messages():
    transcript = Transcript(run_id="123")

    transcript.events.append(MessageAddedEvent(message=Message(content="Hello")))

    transcript.events.append(MessageAddedEvent(message=Message(content="World")))

    messages = transcript.messages

    assert messages == [Message(content="Hello"), Message(content="World")]


def test_retrieve_answers():
    transcript = Transcript(run_id="123")

    transcript.events.append(AnswersSubmittedEvent(answers={"a": "b"}))
    transcript.events.append(AnswersSubmittedEvent(answers={"a": "c"}))

    assert transcript.answers == {"a": "c"}


def test_error_event_backwards_compatibility():
    """Test that ErrorEvent without traceback field can be deserialized (backwards compatibility)."""
    # Simulate old ErrorEvent without traceback field
    error_event = ErrorEvent(
        exception_type="ValueError",
        message="Something went wrong",
    )

    assert error_event.exception_type == "ValueError"
    assert error_event.message == "Something went wrong"
    assert error_event.traceback is None


def test_error_event_with_traceback():
    """Test that ErrorEvent with traceback field works correctly."""
    error_event = ErrorEvent(
        exception_type="RuntimeError",
        message="Test error",
        traceback="Traceback (most recent call last):\n  File ...",
    )

    assert error_event.exception_type == "RuntimeError"
    assert error_event.message == "Test error"
    assert error_event.traceback == "Traceback (most recent call last):\n  File ..."
