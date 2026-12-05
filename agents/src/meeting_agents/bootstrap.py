"""Turning the catalog YAML into a running team.

This module exists because of one verified fact about the framework: **nothing
in it resolves `${VAR}` for us**. `akgentic.catalog.env.resolve_env_vars` says
so itself - "called by runtime consumers, not by catalog services" - and a
search of the installed packages finds no caller. The catalog deliberately
stores `${MEETING_MCP_API_KEY}` verbatim so the YAML is safe to commit; turning
that into a real key at startup is this module's job and nobody else's.

Resolution is loud on a missing variable. A placeholder left unresolved would
otherwise travel all the way to an HTTP client, which would then try to connect
to a host literally named `${MEETING_MCP_URL}` and fail somewhere far away from
the cause.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from akgentic.catalog import Catalog, YamlEntryRepository, resolve_env_vars, set_allowed_prefixes
from akgentic.team import TeamCard
from akgentic.tool.mcp.mcp import MCP_ENABLED_ENV
from pydantic import BaseModel

from meeting_agents.memory import permit_sharing
from meeting_agents.settings import Settings

logger = logging.getLogger(__name__)


def apply_env(settings: Settings) -> None:
    """Export the values the catalog's `${VAR}` placeholders refer to.

    Set, not defaulted: `Settings` has already applied the precedence rules, so
    this is the resolved truth rather than another layer of fallback.
    """
    for key, value in settings.as_catalog_env().items():
        os.environ[key] = value


class MCPConfigurationError(RuntimeError):
    """The process has not switched MCP on, and every specialist needs it."""


#: What akgentic-tool counts as "on" (`akgentic/tool/mcp/mcp.py`, `_TRUTHY`).
_TRUTHY = frozenset({"true", "1", "yes"})


def mcp_enabled() -> bool:
    """Whether `MCPTool` may build a connection in this process."""
    return os.environ.get(MCP_ENABLED_ENV, "").strip().lower() in _TRUTHY


def permit_mcp() -> None:
    """Switch MCP on for a team loaded straight from the committed catalog.

    Since akgentic-tool 1.13.0, `MCPTool` refuses to connect unless
    `AKGENTIC_MCP_ENABLED` is true, because whoever can write an MCP card can
    run a command on the worker (stdio transport). `load_team_card` reads only the
    committed YAML, so nobody but the repository writes its cards: unset, it is
    set. An explicit "no" is respected and fails here, at startup, rather than
    in each specialist's `on_start`. The server does not call this; see
    `require_mcp`.
    """
    if not os.environ.get(MCP_ENABLED_ENV, "").strip():
        os.environ[MCP_ENABLED_ENV] = "true"
        logger.info("%s set to 'true' for the committed catalog", MCP_ENABLED_ENV)
    require_mcp()


def require_mcp() -> None:
    """Refuse to start without MCP, which every specialist needs.

    The server leaves the decision to whoever deploys it: its `/admin/catalog`
    routes let any signed-in user create a namespace and write an MCP card in
    it, so switching MCP on there is a deliberate act. Without it the team
    would be built half-wired - each specialist fails in `on_start` - so this
    says so at startup instead.
    """
    if not mcp_enabled():
        raise MCPConfigurationError(
            f"Every specialist reaches its service over MCP, but {MCP_ENABLED_ENV} is not true. "
            f"Set {MCP_ENABLED_ENV}=true where writing catalog cards is limited to people "
            "you trust to run commands on this machine."
        )


def resolve_env_in_place(obj: Any) -> None:
    """Walk a hydrated model and replace every `${VAR}` it carries.

    Done after hydration rather than on the raw YAML so that it reaches values
    wherever they ended up - a tool's URL, its bearer token -
    without this module needing to know the shape of each card.
    """
    if isinstance(obj, BaseModel):
        for name in type(obj).model_fields:
            value = getattr(obj, name, None)
            if isinstance(value, str):
                if "${" in value:
                    object.__setattr__(obj, name, resolve_env_vars(value))
            else:
                resolve_env_in_place(value)
    elif isinstance(obj, list):
        for item in obj:
            resolve_env_in_place(item)
    elif isinstance(obj, dict):
        for item in obj.values():
            resolve_env_in_place(item)


#: The packages whose classes a catalog entry may name as its `model_type`.
#: `akgentic.` is always allowed; ours is needed once a card names one of our
#: own tool cards (`meeting_agents.intake.IntakeTools`). The server sets the
#: same list through `catalog_model_type_prefixes`.
MODEL_TYPE_PREFIXES = ["meeting_agents."]


def build_catalog(settings: Settings) -> Catalog:
    """A catalog reading the YAML namespace directories under `catalog_path`."""
    set_allowed_prefixes(MODEL_TYPE_PREFIXES)
    root = Path(settings.catalog_path)
    if not root.is_dir():
        raise FileNotFoundError(f"catalog directory not found: {root.resolve()}")
    return Catalog(repository=YamlEntryRepository(root=root))


def load_team_card(settings: Settings, namespace: str = "meeting-planner") -> TeamCard:
    """The team card, fully resolved and ready to build.

    Every `${VAR}` is real by the time this returns, so a configuration mistake
    surfaces here - at startup, naming the variable - rather than mid-saga.
    """
    apply_env(settings)
    # The facility manager remembers places in the shared tree (design_memory.md
    # M19); without this its bind fails in `on_start` and the team is built
    # half-wired. The server does the same in `configure_memory`.
    permit_sharing()
    permit_mcp()
    card = build_catalog(settings).load_team(namespace)
    resolve_env_in_place(card)
    logger.info("loaded team '%s' from %s", card.name, settings.catalog_path)
    return card
