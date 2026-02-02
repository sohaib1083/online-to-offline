import socket
from collections.abc import AsyncGenerator
from contextlib import closing
from typing import cast

import pytest
import pytest_asyncio

from pm_env.mcp_servers.http_mcp_server import HttpMcpServer, run_server
from pm_env.schemas.evaluation_run_config import EvaluationRunConfig
from pm_env.schemas.http_mcp_server_config import HttpMcpServerConfig
from pm_env.schemas.transcript import Transcript
from pm_env.tasks import get_tasks
from pm_env.tools.bash import bash
from pm_env.tools.bash_base import bash_base
from pm_env.tools.bash_timed import bash_timed


def find_free_port() -> int:
    """Find a free port on localhost."""
    with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as s:
        s.bind(("", 0))
        s.listen(1)
        port = cast(int, s.getsockname()[1])
    return port


@pytest_asyncio.fixture(scope="function")
async def mcp_server() -> AsyncGenerator[HttpMcpServer]:
    free_port = find_free_port()
    config = HttpMcpServerConfig(host="0.0.0.0", port=free_port)
    dummy_task_id = ""

    with run_server(config, dummy_task_id) as server:
        yield server


@pytest_asyncio.fixture
async def bash_tool():
    tool = bash()
    try:
        yield tool
    finally:
        await tool.dispose()


@pytest_asyncio.fixture
async def bash_base_tool():
    tool = bash_base()
    try:
        yield tool
    finally:
        await tool.dispose()


@pytest_asyncio.fixture
async def bash_timed_tool():
    tool = bash_timed()
    try:
        yield tool
    finally:
        await tool.dispose()


@pytest.fixture
def transcript() -> Transcript:
    return Transcript(run_id="run_id")


@pytest.fixture
def task_id() -> str:
    _sample_config = EvaluationRunConfig(
        run_id="",
        task_id="",
        model="",
        model_api_key="",
    )

    return get_tasks(config=_sample_config)[0].id


@pytest.fixture
def sample_config(task_id: str):
    return EvaluationRunConfig(
        run_id="test_run",
        task_id=task_id,
        model="test_model",
        model_api_key="test_key",
        mcp_server_config=HttpMcpServerConfig(
            host="0.0.0.0",
            port=8080,
        ),
        transcript_file="",
        mongodb_uri=None,
    )
