import os

import anyio
import anyio.streams.memory
import uvicorn
from litestar import (
    Litestar,
    get,
    websocket,
)
from litestar.config.cors import CORSConfig
from litestar.response import Redirect
from pm_env.schemas.transcript import Event as TaskEvent
from pm_env.schemas.websocket_config import WebSocketConfig
from pm_env.web.websocket_broadcaster import (
    WebsocketBroadcaster,
)

websocket_broadcaster = WebsocketBroadcaster()

events_route = websocket("/events")(websocket_broadcaster.add_websocket_client)


@get("/health")
async def health() -> bytes:
    return b""


@get("/")
async def root() -> Redirect:
    """Redirect root to the Streamlit app"""
    return Redirect("http://localhost:8501")


_route_handlers = [
    health,
    events_route,
    root,
]

app = Litestar(
    route_handlers=_route_handlers,
    debug=os.environ.get("ENV", "prod") == "dev",
    cors_config=CORSConfig(
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
    ),
)


async def serve(
    config: WebSocketConfig,
    event_stream: anyio.streams.memory.MemoryObjectReceiveStream[TaskEvent],
):
    async with (
        websocket_broadcaster,
        anyio.create_task_group() as tg,
    ):
        server_config = uvicorn.Config(app, host=config.host, port=config.port)
        server = uvicorn.Server(server_config)
        tg.start_soon(server.serve)

        try:
            async for event in event_stream:
                await websocket_broadcaster.queue_event_for_broadcasting(event)
            await websocket_broadcaster.wait_for_broadcasting_to_complete()
        finally:
            await server.shutdown()

        tg.cancel_scope.cancel()
