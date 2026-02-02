from collections import Counter
from typing import Any

import pytest
from pm_env.web.dashboard.markdown_utils import add_code_block_to_markdown


def test_add_code_block_to_markdown_handles_string_single_line():
    assert add_code_block_to_markdown("Hello, world!") == "```\nHello, world!\n```"


def test_add_code_block_to_markdown_handles_string_multi_line():
    assert add_code_block_to_markdown("Hello,\nworld!") == "```\nHello,\nworld!\n```"


def test_add_code_block_to_markdown_handles_string_empty():
    assert add_code_block_to_markdown("") == "```\n```"


@pytest.mark.parametrize("value", [None, 1, 1.5, True, Counter(), [], {}, set()])
def test_add_code_block_to_markdown_handles_none_string_values(value: Any):
    assert add_code_block_to_markdown(value) == f"```\n{value}\n```"
