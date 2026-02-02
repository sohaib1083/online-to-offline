import json
from pathlib import Path

import pytest
from mcp.types import TextContent
from pm_env.tools.view_lines_in_file import view_lines_in_file


@pytest.mark.asyncio
async def test_raises_error_if_file_path_is_not_absolute():
    with pytest.raises(ValueError, match="File path must be absolute"):
        await view_lines_in_file(Path("relative/path"), from_line=1, to_line=2)


@pytest.mark.asyncio
async def test_raises_error_if_file_does_not_exist(tmp_path: Path):
    file_path = tmp_path / "nonexistent.txt"

    with pytest.raises(FileNotFoundError):
        await view_lines_in_file(file_path, from_line=1, to_line=2)


@pytest.mark.asyncio
async def test_raises_error_if_from_line_is_less_than_1(tmp_path: Path):
    file_path = tmp_path / "test.txt"
    file_path.write_text("Line 1\nLine 2\nLine 3")

    with pytest.raises(
        ValueError, match="`from_line` must be greater than or equal to 1"
    ):
        await view_lines_in_file(file_path, from_line=0, to_line=2)


@pytest.mark.asyncio
async def test_raises_error_if_to_line_is_less_than_from_line(tmp_path: Path):
    file_path = tmp_path / "test.txt"
    file_path.write_text("Line 1\nLine 2\nLine 3")

    with pytest.raises(
        ValueError, match="`to_line` must be greater than or equal to `from_line`"
    ):
        await view_lines_in_file(file_path, from_line=2, to_line=1)


@pytest.mark.asyncio
async def test_read_all_lines(tmp_path: Path):
    file_path = tmp_path / "test.txt"
    file_path.write_text("Line 1\nLine 2\nLine 3")

    result = await view_lines_in_file(file_path, from_line=1, to_line=3)

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["file_path"] == str(file_path)
    assert json.loads(result.content[0].text)["from_line"] == 1
    assert json.loads(result.content[0].text)["to_line"] == 3
    assert json.loads(result.content[0].text)["content"] == "Line 1\nLine 2\nLine 3"


@pytest.mark.asyncio
async def test_lines_in_the_middle(tmp_path: Path):
    file_path = tmp_path / "test.txt"
    file_path.write_text("Line 1\nLine 2\nLine 3\nLine 4")

    result = await view_lines_in_file(file_path, from_line=2, to_line=3)

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["file_path"] == str(file_path)
    assert json.loads(result.content[0].text)["from_line"] == 2
    assert json.loads(result.content[0].text)["to_line"] == 3
    assert json.loads(result.content[0].text)["content"] == "Line 2\nLine 3\n"


@pytest.mark.asyncio
async def test_to_line_larger_then_number_of_lines(tmp_path: Path):
    file_path = tmp_path / "test.txt"
    file_path.write_text("Line 1\nLine 2\nLine 3")

    result = await view_lines_in_file(file_path, from_line=1, to_line=4)

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["file_path"] == str(file_path)
    assert json.loads(result.content[0].text)["from_line"] == 1
    assert json.loads(result.content[0].text)["to_line"] == 4
    assert json.loads(result.content[0].text)["content"] == "Line 1\nLine 2\nLine 3"


@pytest.mark.asyncio
async def test_raises_error_if_requesting_too_many_lines(tmp_path: Path):
    file_path = tmp_path / "test.txt"
    file_path.write_text("Line 1\nLine 2\nLine 3")

    with pytest.raises(ValueError, match="Can only view 1000 lines at a time"):
        await view_lines_in_file(file_path, from_line=1, to_line=1001)
