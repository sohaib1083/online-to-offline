from pm_env.tools.bash_base import bash_base
from fastmcp.tools.tool import ToolResult
from typing import Annotated, Final
from pm_env.configs.tool_config import BashConfig


class bash:
    def __init__(self, max_output_length: int = BashConfig.MAX_OUTPUT_LENGTH):
        self.bash_base: Final = bash_base(max_output_length=max_output_length)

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
        return await self.bash_base.__call__(command=command, restart=restart)

    async def dispose(self):
        """Dispose of the Bash session."""
        await self.bash_base.dispose()


# THE CUSTOMER'S DOCSTRING
# bash.__call__.__doc__ = f"""
# Run commands in a bash shell
# * When invoking this tool, the contents of the "command" parameter does NOT need to be XML-escaped.
# * You don't have access to the internet via this tool.
# * You do have access to a mirror of common linux and python packages via apt and pip.
# * Commands that take more than 300 seconds will time out and the tool will need to be restarted.
# * Commands that produce a stdout + stderr with more than 16000 characters will be truncated.
# * To inspect a particular line range of a file, e.g. lines 10-25, try 'sed -n 10,25p /path/to/the/file'.
# * State is persistent across command calls and discussions with the user.
# * Please run long lived commands in the background, e.g. 'sleep 10 &' or start a server in the background.
# """


# We dynamically set the docstring here so that it can access
# configuration variables. f-strings are not allowed in docstrings
#
# This is done because models read tool docstrings to learn
# how they are used.
bash.__call__.__doc__ = f"""
Run commands in a bash shell 
* When invoking this tool, the contents of the "command" parameter does NOT need to be XML-escaped. 
* You don't have access to the internet via this tool. 
* Commands that take more than {BashConfig.DEFAULT_TIMEOUT_S} seconds will time out and the tool will need to be restarted. 
* Commands that produce a stdout + stderr with more than {BashConfig.MAX_OUTPUT_LENGTH} characters will be truncated. 
* To inspect a particular line range of a file, e.g. lines 10-25, try 'sed -n 10,25p /path/to/the/file'. 
* State is persistent across command calls and discussions with the user. 
* Please run long lived commands in the background, e.g. 'sleep 10 &' or start a server in the background.
"""

if __name__ == "__main__":
    print(bash.__call__.__doc__)
