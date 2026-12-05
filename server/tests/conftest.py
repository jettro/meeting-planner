"""What every server test assumes about its environment."""

from __future__ import annotations

import pytest
from akgentic.tool.mcp.mcp import MCP_ENABLED_ENV


@pytest.fixture(autouse=True)
def mcp_switched_on(monkeypatch):
    """The deployment switches MCP on (Makefile, compose); the tests do the same.

    Set per test, not inherited: an agents test that ran first may have set it
    for the whole process, which would hide a server that forgot to require it.
    """
    monkeypatch.setenv(MCP_ENABLED_ENV, "true")
