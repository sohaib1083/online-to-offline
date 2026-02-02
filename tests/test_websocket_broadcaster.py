from unittest.mock import AsyncMock, Mock

import anyio
import pytest
from litestar import WebSocket
from litestar.exceptions.websocket_exceptions import WebSocketDisconnect
from pm_env.schemas.transcript import TaskStartedEvent
from pm_env.web.websocket_broadcaster import (
    SEND_EVENT_LOOP_INTERVAL_S,
    WebsocketBroadcaster,
)


@pytest.fixture
def mock_websocket():
    ws = Mock(spec=WebSocket)
    ws.accept = AsyncMock()
    ws.receive = AsyncMock()
    ws.send_text = AsyncMock()
    ws.close = AsyncMock()
    return ws


@pytest.fixture
def sample_event():
    return TaskStartedEvent(
        run_id="test_run", task_id="test_task", random_seed=12, n_steps=10
    )


@pytest.mark.asyncio
async def test_add_websocket_client_accepts_connection(mock_websocket: AsyncMock):
    broadcaster = WebsocketBroadcaster()

    # Mock receive to immediately raise WebSocketDisconnect
    mock_websocket.receive.side_effect = WebSocketDisconnect(detail="Test disconnect")

    await broadcaster.add_websocket_client(mock_websocket)

    mock_websocket.accept.assert_called_once()
    assert mock_websocket not in broadcaster._cursors  # pyright: ignore[reportPrivateUsage]


@pytest.mark.asyncio
async def test_add_websocket_client_when_broadcasting_stopped(
    mock_websocket: AsyncMock,
):
    broadcaster = WebsocketBroadcaster()

    # Start and end broadcasting
    async with broadcaster:
        pass

    # Try to add a client after broadcasting has stopped
    await broadcaster.add_websocket_client(mock_websocket)

    mock_websocket.close.assert_called_once_with(reason="Broadcasting finished")
    mock_websocket.accept.assert_not_called()


@pytest.mark.asyncio
async def test_broadcast_events_waits_for_clients(sample_event: TaskStartedEvent):
    broadcaster = WebsocketBroadcaster()
    await broadcaster.queue_event_for_broadcasting(sample_event)

    # Start broadcasting without clients
    async with broadcaster:
        await anyio.sleep(SEND_EVENT_LOOP_INTERVAL_S * 2)
        # Event should still be in queue
        assert len(broadcaster._events) == 1  # pyright: ignore[reportPrivateUsage]


@pytest.mark.asyncio
async def test_broadcast_events_sends_to_clients(
    mock_websocket: AsyncMock, sample_event: TaskStartedEvent
):
    disconnect_event = anyio.Event()

    async def mock_receive():
        # Wait for the disconnect signal, then disconnect
        await disconnect_event.wait()
        raise WebSocketDisconnect(detail="Test disconnect")

    mock_websocket.receive.side_effect = mock_receive

    async with WebsocketBroadcaster() as broadcaster, anyio.create_task_group() as tg:
        await broadcaster.queue_event_for_broadcasting(sample_event)

        tg.start_soon(broadcaster.add_websocket_client, mock_websocket)

        # Wait for the event to be broadcast
        await anyio.sleep(0.2)

        disconnect_event.set()
        await anyio.sleep(0.1)

    # Should have sent the event as JSON
    mock_websocket.send_text.assert_called_once()
    call_args = mock_websocket.send_text.call_args[0][0]
    assert isinstance(call_args, bytes)

    assert len(broadcaster._events) == 1  # pyright: ignore[reportPrivateUsage]
