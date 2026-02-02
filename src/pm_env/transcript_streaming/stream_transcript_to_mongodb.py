import datetime as dt
import warnings
from collections.abc import AsyncIterator
from typing import Any

import anyio
from bson import CodecOptions, ObjectId
from pm_env.schemas.run_state import RunState
from pm_env.schemas.transcript import (
    Event,
    MessageChunkEvent,
    TaskCompletedEvent,
    TaskStartedEvent,
    Transcript,
)
from pymongo import AsyncMongoClient
from pymongo.asynchronous.collection import AsyncCollection

type DictCollection = dict[str, Any]


async def stream_transcript_to_mongodb(events: AsyncIterator[Event], mongodb_uri: str):
    # https://github.com/fastapi/sqlmodel/discussions/1369
    warnings.filterwarnings(
        "ignore",
        message=".*Accessing the 'model_fields' attribute on the instance is deprecated.*",
    )
    warnings.filterwarnings(
        "ignore",
        message=".*The `dict` method is deprecated; use `model_dump` instead.*",
    )

    database = AsyncMongoClient(
        mongodb_uri,
        uuidrepresentation="standard",
    ).get_database("pm_db")

    evaluation_runs: AsyncCollection[DictCollection] = database.get_collection(
        "evaluation_runs", CodecOptions(tz_aware=True)
    )

    transcripts: AsyncCollection[DictCollection] = database.get_collection(
        "transcripts", CodecOptions(tz_aware=True)
    )

    run_state: RunState | None = None

    async for event in events:
        if isinstance(event, MessageChunkEvent):
            continue

        if run_state is None:
            assert isinstance(event, TaskStartedEvent)
            run_state = RunState(event)
        else:
            run_state.apply(event)

        assert run_state is not None

        await _process_event(evaluation_runs, transcripts, run_state, event)


async def _process_event(
    evaluation_runs: AsyncCollection[DictCollection],
    transcripts: AsyncCollection[DictCollection],
    run_state: RunState,
    event: Event,
):
    async with anyio.create_task_group() as tg:
        tg.start_soon(_update_transcript, transcripts, run_state.run_id, event)
        tg.start_soon(_update_run_state, evaluation_runs, run_state, event)


async def _update_transcript(
    transcripts: AsyncCollection[DictCollection], run_id: str, event: Event
):
    if isinstance(event, TaskStartedEvent):
        await transcripts.insert_one(Transcript(run_id=event.run_id).model_dump())

    await transcripts.update_one(
        {"run_id": run_id},
        {"$push": {"events": event.model_dump()}},
    )


async def _update_run_state(
    evaluation_runs: AsyncCollection[DictCollection],
    run_state: RunState,
    event: Event,
):
    # Only update on events that affect EvaluationRun fields
    if not isinstance(event, TaskStartedEvent | TaskCompletedEvent):
        return

    timestamp = dt.datetime.now(dt.UTC)

    update_op: dict[str, Any] = {
        "$set": {
            "status": run_state.status,
            "last_updated_at": timestamp,
        },
    }

    if isinstance(event, TaskStartedEvent):
        update_op["$set"]["started_at"] = timestamp

    if isinstance(event, TaskCompletedEvent):
        update_op["$set"]["score"] = run_state.score
        update_op["$set"]["completed_at"] = timestamp

        run = await evaluation_runs.find_one({"_id": ObjectId(run_state.run_id)})

        if run and "started_at" in run and run["started_at"]:
            execution_time_seconds = (timestamp - run["started_at"]).total_seconds()
            update_op["$set"]["execution_time_seconds"] = execution_time_seconds

    await evaluation_runs.update_one(
        {"_id": ObjectId(run_state.run_id)},
        update_op,
    )
