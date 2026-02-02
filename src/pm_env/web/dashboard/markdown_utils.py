from typing import Any


def add_code_block_to_markdown(content: Any, language: str = "") -> str:
    markdown = f"```{language}\n"

    if isinstance(content, str):
        markdown += "\n".join(content.splitlines())
        if content:
            markdown += "\n"

    else:
        markdown += f"{content}\n"

    markdown += "```"

    return markdown
