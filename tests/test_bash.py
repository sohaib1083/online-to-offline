import asyncio
import json
import time
import uuid
from pathlib import Path
from textwrap import dedent

import pytest

# from _pytest.monkeypatch import MonkeyPatch
from mcp.types import TextContent
from pm_env.configs.tool_config import BashConfig
from pm_env.tools.bash import bash
from pm_env.tools.bash_base import bash_base
# from pm_env.tools.bash_timed import bash_timed


# These tests need to be run inside a container because they track background
# processes...

# @pytest.mark.asyncio
# async def test_cumulative_time_remaining_reporting(
#    bash_timed_tool: bash_timed, monkeypatch: MonkeyPatch
# ):
#    monkeypatch.setattr(bash_timed_tool, "_time_remaining", 10)
#    result = await bash_timed_tool(command="sleep 1")
#
#    assert isinstance(result.content[0], TextContent)
#    result_dict = json.loads(result.content[0].text)
#    assert result_dict["stdout"] == ""
#    assert "system" not in result_dict
#    assert "stderr" not in result_dict
#
#    reported_time_remaining = float(result_dict["bash_tool_time_remaining_in_seconds"])
#    assert reported_time_remaining <= 9
#    assert reported_time_remaining > 7
#
#
# @pytest.mark.asyncio
# async def test_cumulative_timeout_depletion(
#    bash_timed_tool: bash_timed, monkeypatch: MonkeyPatch
# ):
#    monkeypatch.setattr(bash_timed_tool, "_time_remaining", 0.01)
#    result = await bash_timed_tool(command="sleep 1")
#
#    assert isinstance(result.content[0], TextContent)
#    assert json.loads(result.content[0].text)["stdout"] == ""
#    assert (
#        json.loads(result.content[0].text)["stderr"]
#        == "[Interrupted due to timeout after 0.01s][Timeout occurred while waiting for background processes to finish.]"
#    )
#    assert (
#        json.loads(result.content[0].text)["system"]
#        == "Session was automatically restarted."
#    )


@pytest.mark.asyncio
async def test_echo(bash_tool: bash):
    result = await bash_tool(command="echo hello")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "hello\n"


@pytest.mark.asyncio
async def test_empty_output(bash_tool: bash):
    result = await bash_tool(command="true")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == ""


@pytest.mark.asyncio
async def test_error_output(bash_tool: bash):
    result = await bash_tool(command="echo 'error message' >&2")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == ""
    assert json.loads(result.content[0].text)["stderr"] == "error message\n"


@pytest.mark.asyncio
async def test_shell_arithmetic(bash_tool: bash):
    result = await bash_tool(command="echo $((1 + 2))")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "3\n"


@pytest.mark.asyncio
async def test_persistent_variables(bash_tool: bash):
    await bash_tool(command="TEST_VAR='hello'")
    result = await bash_tool(command="echo $TEST_VAR")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "hello\n"


@pytest.mark.asyncio
async def test_persistent_workdir(bash_tool: bash):
    result = await bash_tool(command="pwd")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] != "/tmp\n"

    await bash_tool(command="cd /tmp")
    result = await bash_tool(command="pwd")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "/tmp\n"


@pytest.mark.asyncio
async def test_multiline_output(bash_tool: bash):
    result = await bash_tool(command="printf 'line1\\nline2\\nline3'")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "line1\nline2\nline3"


@pytest.mark.asyncio
async def test_piped_command(bash_tool: bash):
    result = await bash_tool(command="echo -e 'apple\\nbanana\\ncherry' | grep banana")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "banana\n"


@pytest.mark.asyncio
async def test_background_process(bash_tool: bash):
    start_time = time.time()
    await bash_tool(command="sleep 1 &")

    # Should return without waiting for the process to finish
    assert time.time() - start_time < 1


@pytest.mark.asyncio
async def test_raises_error_if_no_command_provided(bash_tool: bash):
    with pytest.raises(ValueError, match="No command provided."):
        await bash_tool()


@pytest.mark.asyncio
async def test_raises_error_if_command_empty(bash_tool: bash):
    with pytest.raises(ValueError, match="No command provided."):
        await bash_tool(command="")


@pytest.mark.asyncio
async def test_manual_restart(bash_tool: bash):
    await bash_tool(command="export TEST_VAR='before_restart'")

    result = await bash_tool(restart=True)

    assert isinstance(result.content[0], TextContent)
    assert (
        json.loads(result.content[0].text)["system"]
        == "Tool has been manually restarted."
    )

    # Variable should be gone after restart
    result = await bash_tool(command="echo ${TEST_VAR:-empty}")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "empty\n"


@pytest.mark.asyncio
async def test_command_gets_ignored_when_restarting(bash_tool: bash):
    result = await bash_tool(command="echo 'hello'", restart=True)

    assert isinstance(result.content[0], TextContent)
    assert (
        json.loads(result.content[0].text)["system"]
        == "Tool has been manually restarted."
    )
    assert json.loads(result.content[0].text)["stdout"] == ""


@pytest.mark.asyncio
async def test_command_with_nonzero_exit_code(bash_tool: bash):
    # Should not crash
    await bash_tool(command="false")


@pytest.mark.asyncio
async def test_command_with_special_characters(bash_tool: bash):
    result = await bash_tool(command="echo '!@#$%^&*()'")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "!@#$%^&*()\n"


@pytest.mark.asyncio
async def test_file_operations(bash_tool: bash):
    file_content = str(uuid.uuid4())

    await bash_tool(command=f"echo -n {file_content} > /tmp/{file_content}")

    result = await bash_tool(command=f"cat /tmp/{file_content}")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == file_content


@pytest.mark.asyncio
async def test_env_var_operations(bash_tool: bash):
    await bash_tool(command="export TEST_VAR='hello'")

    result = await bash_tool(command="printenv TEST_VAR")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "hello\n"


@pytest.mark.asyncio
async def test_shell_functions(bash_tool: bash):
    await bash_tool(command="my_func() { echo 'function called'; }")

    result = await bash_tool(command="my_func")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "function called\n"


@pytest.mark.asyncio
async def test_command_substitution(bash_tool: bash):
    result = await bash_tool(command="echo $(echo hello)")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "hello\n"


@pytest.mark.asyncio
async def test_for_loop(bash_tool: bash):
    result = await bash_tool(command="for i in 1 2 3; do echo $i; done")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "1\n2\n3\n"


@pytest.mark.asyncio
async def test_nonexistent_command(bash_tool: bash):
    result = await bash_tool(command="nonexitent")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == ""
    assert json.loads(result.content[0].text)["stderr"].endswith("command not found\n")


@pytest.mark.asyncio
async def test_recovery_from_process_death(bash_tool: bash):
    await bash_tool(command="echo hello")  # Starts the session

    assert bash_tool.bash_base.session
    await bash_tool.bash_base.session.stop()

    result = await bash_tool(command="echo hello")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "hello\n"
    assert (
        json.loads(result.content[0].text)["system"]
        == "Session was automatically restarted."
    )


@pytest.mark.asyncio
async def test_recovery_from_timeout(bash_base_tool: bash_base):
    result = await bash_base_tool(command="sleep 1", timeout_s=0.01)

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == ""
    assert (
        json.loads(result.content[0].text)["stderr"]
        == "[Interrupted due to timeout after 0.01s]"
    )
    assert (
        json.loads(result.content[0].text)["system"]
        == "Session was automatically restarted."
    )

    result = await bash_base_tool(command="echo hello")
    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "hello\n"


@pytest.mark.asyncio
async def test_stdout_doesnt_get_stripped(bash_tool: bash, tmp_path: Path):
    file_path = tmp_path / "test_file.txt"

    file_path.write_text("test\n")

    result = await bash_tool(command=f"cat {file_path}")

    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["stdout"] == "test\n"


@pytest.mark.asyncio
async def test_dispose(bash_tool: bash):
    await bash_tool.dispose()

    assert bash_tool.bash_base.session is None


@pytest.mark.asyncio
async def test_multiple_commands_at_once(bash_tool: bash):
    # Wouldn't work without locking because both commands would read/write
    # to/from stdin/stdout concurrently
    await asyncio.gather(
        bash_tool(command="which python3"),
        bash_tool(command="python3 --version"),
    )


@pytest.mark.asyncio
async def test_heredoc_command_does_not_hang(bash_tool: bash, tmp_path: Path):
    # This used to hang indefinitely
    await bash_tool(
        command=dedent(f"""
            cat > {tmp_path / "test_file.txt"} << 'EOF'
            blablabla
            EOF
            """)
    )


@pytest.mark.asyncio
async def test_stdout_gets_truncated(bash_tool: bash):
    super_long_string = "a" * (BashConfig.MAX_OUTPUT_LENGTH + 1)
    result = await bash_tool(command=f"echo {super_long_string}")

    assert isinstance(result.content[0], TextContent)

    stdout = json.loads(result.content[0].text)["stdout"]
    system = json.loads(result.content[0].text)["system"]

    assert stdout.endswith("...")
    assert len(stdout.removesuffix("...")) == BashConfig.MAX_OUTPUT_LENGTH
    assert "stdout was truncated" in system


@pytest.mark.asyncio
async def test_stderr_gets_truncated(bash_tool: bash):
    super_long_string = "a" * (BashConfig.MAX_OUTPUT_LENGTH + 1)
    result = await bash_tool(command=f"echo {super_long_string} >&2")

    assert isinstance(result.content[0], TextContent)

    stderr = json.loads(result.content[0].text)["stderr"]
    system = json.loads(result.content[0].text)["system"]

    assert stderr.endswith("...")
    assert len(stderr.removesuffix("...")) == BashConfig.MAX_OUTPUT_LENGTH
    assert "stderr was truncated" in system
