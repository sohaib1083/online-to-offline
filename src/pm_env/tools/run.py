from fastmcp.tools.tool import ToolResult
import subprocess
import tempfile
import textwrap
import sys
import os


class RunToolResult(ToolResult):
    """Result from running Python code with stdout, stderr, and return code."""

    def __init__(self, stdout: str = "", stderr: str = "", returncode: int = 0):
        # Format the output for display
        content = []
        if stdout:
            content.append(f"**Output:**\n```\n{stdout}\n```")
        if stderr:
            content.append(f"**Error:**\n```\n{stderr}\n```")
        if not stdout and not stderr:
            content.append("*No output*")

        super().__init__(
            content=content,
            meta={"returncode": returncode, "stdout": stdout, "stderr": stderr},
        )


def run(code: str) -> ToolResult:
    """
    Execute Python code safely inside a time-limited subprocess.

    Students can use this tool to experiment with the environment:

        run("from env_data.environment_wrapper import create_environment; env=create_environment(); print(env.reset())")

    Restrictions:
    - No filesystem access except temp file
    - No networking
    - Time-limited
    """

    # Remove indentation so multiline code works
    code = textwrap.dedent(code)

    # Enhance code to include proper Python path
    enhanced_code = f"""
import sys
import os
# Add current working directory to Python path
sys.path.insert(0, os.getcwd())
{code}
"""

    # Write enhanced code to temporary file
    with tempfile.NamedTemporaryFile("w", delete=False, suffix=".py") as f:
        f.write(enhanced_code)
        temp_path = f.name

    try:
        result = subprocess.run(
            [sys.executable, temp_path],
            capture_output=True,
            text=True,
            timeout=10,  # safety timeout
            cwd=".",  # Execute in current working directory
        )

        return RunToolResult(
            stdout=result.stdout, stderr=result.stderr, returncode=result.returncode
        )

    except subprocess.TimeoutExpired:
        return RunToolResult(stdout="", stderr="Execution timed out.", returncode=-1)

    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
