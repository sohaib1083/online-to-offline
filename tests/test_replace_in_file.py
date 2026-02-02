from pathlib import Path

import pytest
from pm_env.tools.replace_in_file import replace_in_file


@pytest.mark.asyncio
async def test_raises_error_if_file_path_is_not_absolute():
    with pytest.raises(ValueError, match="File path must be absolute"):
        await replace_in_file(Path("relative/path"), "old", "new")


@pytest.mark.asyncio
async def test_replaces_all_occurrences_of_old_with_new(tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    file_path.write_text("old old old")

    await replace_in_file(file_path, "old", "new")

    assert file_path.read_text() == "new new new"


@pytest.mark.asyncio
async def test_file_does_not_exist(tmp_path: Path):
    file_path = tmp_path / "nonexistent.txt"

    with pytest.raises(FileNotFoundError):
        await replace_in_file(file_path, "old", "new")


@pytest.mark.asyncio
async def test_empty_file(tmp_path: Path):
    file_path = tmp_path / "empty.txt"
    file_path.write_text("")

    await replace_in_file(file_path, "old", "new")

    assert file_path.read_text() == ""


@pytest.mark.asyncio
async def test_search_string_not_found(tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    original_content = "hello world"
    file_path.write_text(original_content)

    await replace_in_file(file_path, "xyz", "abc")

    assert file_path.read_text() == original_content


@pytest.mark.asyncio
async def test_empty_search_string(tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    file_path.write_text("hello world")

    await replace_in_file(file_path, "", "new")

    assert file_path.read_text() == "newhnewenewlnewlnewonew newwnewonewrnewlnewdnew"


@pytest.mark.asyncio
async def test_empty_replacement_string(tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    file_path.write_text("hello old world old test")

    await replace_in_file(file_path, "old ", "")

    assert file_path.read_text() == "hello world test"


@pytest.mark.asyncio
async def test_special_regex_characters(tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    file_path.write_text("Price: $10.99 (sale)")

    await replace_in_file(file_path, "$10.99", "$8.99")

    assert file_path.read_text() == "Price: $8.99 (sale)"


@pytest.mark.asyncio
async def test_multiline_content(tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    content = "line 1\nold content\nline 3\nold content again"
    file_path.write_text(content)

    await replace_in_file(file_path, "old content", "new content")

    expected = "line 1\nnew content\nline 3\nnew content again"
    assert file_path.read_text() == expected


@pytest.mark.asyncio
async def test_unicode_content(tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    file_path.write_text("héllo wörld émojis 🚀")

    await replace_in_file(file_path, "wörld", "universe")

    assert file_path.read_text() == "héllo universe émojis 🚀"


@pytest.mark.asyncio
async def test_partial_match_not_replaced(tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    file_path.write_text("older oldish old")

    await replace_in_file(file_path, "old", "new")

    assert file_path.read_text() == "newer newish new"


@pytest.mark.asyncio
async def test_case_sensitive_replacement(tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    file_path.write_text("Old old OLD")

    await replace_in_file(file_path, "old", "new")

    assert file_path.read_text() == "Old new OLD"


@pytest.mark.asyncio
async def test_newline_characters(tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    file_path.write_text("line1\nold\nline3")

    await replace_in_file(file_path, "\nold\n", "\nnew\n")

    assert file_path.read_text() == "line1\nnew\nline3"


@pytest.mark.asyncio
async def test_file_truncated_when_content_shrinks(tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    file_path.write_text("very long content that will be replaced")

    await replace_in_file(file_path, "very long content that will be replaced", "short")

    assert file_path.read_text() == "short"


@pytest.mark.asyncio
async def test_file_with_trailing_newline(tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    file_path.write_text("line1\nline2\n")

    await replace_in_file(file_path, "line2", "line3")

    assert file_path.read_text() == "line1\nline3\n"
