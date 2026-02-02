import asyncio
import time
from typing import Annotated, Final

from fastmcp.tools.tool import ToolResult
from pm_env.configs.tool_config import BashTimedConfig
from pm_env.tools.bash_base import bash_base, BashToolResult, BashSession


class BashTimedToolResult(ToolResult):
    """Result from a Bash command with stdout, stderr, and additional remarks by the system.
    Additionally reports total time remaining.
    been set."""

    def __init__(
        self,
        bashtoolresult: BashToolResult,
        time_remaining: float | None = None,
    ):
        self.content_dict: dict[str, str] = bashtoolresult.content_dict
        self.content_dict["bash_tool_time_remaining_in_seconds"] = str(time_remaining)
        super().__init__(structured_content=self.content_dict)

    def set_time_remaining(self, time_remaining: float):
        self.content_dict["bash_tool_time_remaining_in_seconds"] = str(time_remaining)
        # Easiest way to update the BashTimedToolResult is just to call constructor again.
        super().__init__(structured_content=self.content_dict)

    def append_to_stderr(self, s: str):
        self.content_dict["stderr"] = self.content_dict.get("stderr", "") + s
        # Easiest way to update stderr is just to call constructor again.
        super().__init__(structured_content=self.content_dict)


class bash_timed:
    """A tool that allows the model to run bash commands, while keeping track of a cumulative time limit."""

    def __init__(self, max_output_length: int = BashTimedConfig.MAX_OUTPUT_LENGTH):
        self._time_remaining: float = BashTimedConfig.CUMULATIVE_TIME_LIMIT
        self.max_output_length: int = max_output_length
        self.bash_base: Final = bash_base(max_output_length)

    async def get_pids(self):
        # Get pids of currently processes
        pscommand = "ps | sed 's/^[[:space:]]*//' | cut -d' ' -f1 | tail -n+2"
        if self.bash_base.session is not None:
            result = await self.bash_base.session.run(pscommand, 10)
            pids = [int(x) for x in result.content_dict["stdout"].splitlines()]
            return pids
        assert False

    async def wait_for_pids(self, pids: list[int], timeout_s: float):
        """returns True if did not run out of time, False otherwise"""
        waitcommand = ""
        for pid in pids:
            waitcommand += f"""
            while kill -0 {pid} 2>/dev/null; do
                sleep 0.1
            done
            """
        print("Calling await with timeout_s: ", timeout_s)
        if self.bash_base.session is not None:
            result = await self.bash_base.session.run(waitcommand, timeout_s)
            return not result.restarted
        assert False

    async def __call__(
        self,
        command: Annotated[
            str | None,
            "The bash command to run. Required unless the tool is being restarted.",
        ] = None,
        restart: Annotated[
            bool,
            "Specifying true will restart this tool. Otherwise, leave this unspecified.",
        ] = False,
    ) -> ToolResult:
        """THIS DOCSTRING IS SET DYNAMICALLY BELOW.
        f-strings dont work in docstrings, so we need to set it dynamically on module load."""

        if self._time_remaining < 0:
            return BashTimedToolResult(
                BashToolResult(
                    system="You have exceeded your time limit for the bash tool."
                ),
                time_remaining=0.0,
            )

        timeout_s = min(BashTimedConfig.TIMEOUT_S, self._time_remaining)

        async with self.bash_base.lock:
            if restart:
                if self.bash_base.session:
                    try:
                        await self.bash_base.session.stop()
                    except KeyboardInterrupt:
                        raise
                    except Exception:
                        pass  # Ignore errors during shutdown
                self.bash_base.session = BashSession(
                    max_output_length=self.max_output_length
                )
                await self.bash_base.session.start()
                return BashTimedToolResult(
                    BashToolResult(
                        system="Tool has been manually restarted.",
                    )
                )

            if self.bash_base.session is None:
                self.bash_base.session = BashSession(
                    max_output_length=self.max_output_length
                )
                await self.bash_base.session.start()

            if command:
                original_pids = await self.get_pids()
                start = time.time()
                result = BashTimedToolResult(
                    await self.bash_base.session.run(command, timeout_s)
                )
                self._time_remaining -= time.time() - start

                # Wait for all newly started processes to finish.
                # We can't just call 'wait' because the user could have created background
                # processes and then disowned them.
                new_pids = []
                for pid in await self.get_pids():
                    if pid not in original_pids:
                        new_pids.append(pid)

                timeout_s = min(BashTimedConfig.TIMEOUT_S, self._time_remaining)
                start = time.time()
                if not (await self.wait_for_pids(new_pids, timeout_s)):
                    result.append_to_stderr(
                        "[Timeout occurred while waiting for background processes to finish.]"
                    )
                    result.set_time_remaining(0.0)
                    return result

                self._time_remaining -= time.time() - start
                result.set_time_remaining(self._time_remaining)

                return result

            raise ValueError("No command provided.")

    async def dispose(self):
        """Dispose of the Bash session."""
        await self.bash_base.dispose()


# We dynamically set the docstring here so that it can access
# configuration variables. f-strings are not allowed in docstrings
#
# This is done because models read tool docstrings to learn
# how they are used.

bash_timed.__call__.__doc__ = f"""
Run commands in a bash shell 
* When invoking this tool, the contents of the "command" parameter does NOT need to be XML-escaped. 
* You don't have access to the internet via this tool. 
* Commands that take more than {BashTimedConfig.TIMEOUT_S} seconds will time out and the tool will need to be restarted. 
* Commands that produce a stdout + stderr with more than {BashTimedConfig.MAX_OUTPUT_LENGTH} characters will be truncated. 
* To inspect a particular line range of a file, e.g. lines 10-25, try 'sed -n 10,25p /path/to/the/file'. 
* State is persistent across command calls and discussions with the user. 
* Cumulative time spent in all bash calls is tracked and limited to {BashTimedConfig.CUMULATIVE_TIME_LIMIT}.
* Background processes will be awaited and will count towards the cumulative time limit.
"""

if __name__ == "__main__":
    import asyncio

    # for quick testing
    bash = bash_timed()
    background_command = "sleep 10 &"
    result = asyncio.run(bash(command=background_command))
    print(result.content[0])
