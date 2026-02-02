"""Contains functionality to stream evaluation run events via a websocket."""

import time
from typing import Any

import anyio
from anyio.abc import TaskGroup
from litestar import WebSocket
from litestar.datastructures import State
from litestar.exceptions.websocket_exceptions import WebSocketDisconnect
from loguru import logger
from pm_env.schemas.transcript import Event

SEND_EVENT_LOOP_INTERVAL_S = 0.1


class WebsocketBroadcaster:
    def __init__(self) -> None:
        self._events: list[Event] = []

        # Each websocket client gets a cursor to keep track of the last event sent
        self._cursors: dict[WebSocket[Any, Any, State], int] = {}

        self._stop_broadcasting_immediately: bool = False

        # Stop broadcasting as soon as there are no more events to send
        self._stop_broadcasting_when_all_caught_up: bool = False

        self._finished_broadcasting: bool = False

        self._task_group: TaskGroup | None = None

    async def add_websocket_client(self, socket: WebSocket[Any, Any, State]) -> None:
        """Add a WebSocket client to the list of connected clients.
        Keep the connection open until the client disconnects.
        """
        if self._stop_broadcasting_immediately:
            await socket.close(reason="Broadcasting finished")
            return

        await socket.accept()
        self._cursors[socket] = 0

        while True:
            try:
                await socket.receive()
            except WebSocketDisconnect:
                self._cursors.pop(socket)
                break
            except KeyboardInterrupt:
                raise

    async def queue_event_for_broadcasting(self, event: Event):
        self._events.append(event)

    async def wait_for_broadcasting_to_complete(self, timeout_s: float = 10):
        """Sets the sending loop to exit as soon as all events have been broadcast.

        Returns after at most `timeout_s` seconds.
        """
        self._stop_broadcasting_when_all_caught_up = True
        start_time = time.time()

        while time.time() - start_time < timeout_s and not self._finished_broadcasting:
            await anyio.sleep(0.1)

    async def __aenter__(self):
        self._task_group = anyio.create_task_group()
        tg = await self._task_group.__aenter__()
        tg.start_soon(self.broadcast_events)
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any):
        self._stop_broadcasting_immediately = True
        for client in self._cursors:
            try:
                await client.close()
            except Exception as e:
                logger.exception(f"Error closing WebSocket client: {e}")
        if self._task_group:
            await self._task_group.__aexit__(exc_type, exc_val, exc_tb)

    async def broadcast_events(self):
        """Broadcast events to all connected WebSocket clients.

        Each client receives all past events if connecting late.
        """
        assert self._task_group is not None

        while not self._stop_broadcasting_immediately:
            async with anyio.create_task_group() as tg:
                for client in self._cursors:
                    tg.start_soon(self._send_outstanding_events_to_client, client)

            if self._stop_broadcasting_when_all_caught_up:
                caught_up = list(
                    self._client_caught_up(client) for client in self._cursors
                )
                if all(caught_up):
                    break

            await anyio.sleep(SEND_EVENT_LOOP_INTERVAL_S)

        self._finished_broadcasting = True

    async def _send_outstanding_events_to_client(
        self, client: WebSocket[Any, Any, State]
    ):
        while (
            client in self._cursors
            and not self._stop_broadcasting_immediately
            and self._cursors[client] < len(self._events)
        ):
            try:
                event = self._events[self._cursors[client]]
                await client.send_text(event.model_dump_json().encode("utf-8"))
                self._cursors[client] += 1

            except Exception as e:
                if client not in self._cursors:
                    # Ignore error if client disconnected
                    continue
                logger.exception(f"Error broadcasting event to client: {e}")

    def _client_caught_up(self, client: WebSocket[Any, Any, State]) -> bool:
        if client not in self._cursors:
            return True
        return self._cursors[client] == len(self._events)
