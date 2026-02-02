from collections.abc import AsyncIterator

from anyio.streams.memory import MemoryObjectSendStream
from pm_env.schemas.transcript import (
    Event,
)


async def stream_transcript_to_memory_stream(
    event_stream: AsyncIterator[Event],
    memory_stream: MemoryObjectSendStream[Event],
):
    async for event in event_stream:
        await memory_stream.send(event)
