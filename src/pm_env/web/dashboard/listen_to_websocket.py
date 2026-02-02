import json
import time
from collections import deque

import anyio
import websockets
from loguru import logger
from streamlit.runtime.scriptrunner_utils.exceptions import StopException


async def listen_to_websocket(
    address: str, event_queue: deque[str], shutdown_event: anyio.Event
):
    """Listens to a websocket and writes incoming events to the queue."""
    url = f"ws://{address}/events"
    start_time = time.time()
    timeout = 10

    while True:
        try:
            async with websockets.connect(url) as websocket:
                logger.info(f"Connected to websocket at {url}")
                async for message in websocket:
                    try:
                        event_data = message
                        event_queue.append(str(event_data))
                    except json.JSONDecodeError:
                        pass
                break
        except (KeyboardInterrupt, websockets.ConnectionClosedError, StopException):
            shutdown_event.set()
            return
        except Exception:
            if time.time() - start_time > timeout:
                logger.error(
                    f"Failed to connect to websocket at {url} within {timeout}s timeout"
                )
                shutdown_event.set()
                return

            await anyio.sleep(1)
