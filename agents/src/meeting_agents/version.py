"""Which version of the demo is running, and which version started a team (design_versioning.md).

One version covers the whole demo (R1); it is read from this package's metadata, which
`make release-*` moves together with every other component. The git commit comes from the
`GIT_COMMIT` build argument in an image, or from git itself on the host.

`TeamStarted` is the stamp the server puts in a team's event log on every start (R8): created,
restored, revived by a message, or restored when the server boots. Every event belongs to the
version in the last stamp before it; events before the first stamp belong to the first one.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Literal

#: The package whose version is the demo's version.
APP_PACKAGE = "meeting-agents"

#: The framework modules a team is built from, in the order they depend on each other.
AKGENTIC_MODULES = (
    "akgentic-core",
    "akgentic-llm",
    "akgentic-tool",
    "akgentic-agent",
    "akgentic-team",
    "akgentic-catalog",
    "akgentic-infra",
)

UNKNOWN = "unknown"

Started = Literal["created", "restored", "restored at boot"]


@dataclass(frozen=True)
class BuiltWith:
    """What this process runs: the demo's version, its commit and the framework's versions."""

    version: str
    commit: str | None
    akgentic: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class TeamStarted:
    """A team started on this version: the first line of every chapter in its event log.

    Keep it a module top-level class and never move it: the event store persists its dotted
    name, and replay resolves it back to this class (the sdworx doc's first kind of change).
    """

    version: str
    commit: str | None
    akgentic: dict[str, str]
    started: Started


def _installed(package: str) -> str:
    try:
        return version(package)
    except PackageNotFoundError:
        return UNKNOWN


def _commit() -> str | None:
    from_build = os.environ.get("GIT_COMMIT", "").strip()
    if from_build:
        return from_build
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


@cache
def built_with() -> BuiltWith:
    """This process's version, read once: it cannot change while the process runs."""
    present = {name: _installed(name) for name in AKGENTIC_MODULES}
    return BuiltWith(
        version=_installed(APP_PACKAGE),
        commit=_commit(),
        akgentic={name: v for name, v in present.items() if v != UNKNOWN},
    )


def team_started(started: Started) -> TeamStarted:
    """The stamp for a team starting now, on this process's version."""
    now = built_with()
    return TeamStarted(version=now.version, commit=now.commit, akgentic=dict(now.akgentic), started=started)


def stamps(events: Iterable[Any]) -> list[TeamStarted]:
    """Every `TeamStarted` in a team's events, oldest first.

    Takes what the event store returns (`PersistedEvent`s) or the messages themselves, so a
    caller need not unwrap either.
    """
    found = []
    for item in events:
        message = getattr(item, "event", item)  # PersistedEvent -> its message
        payload = getattr(message, "event", None)  # EventMessage -> its payload
        if isinstance(payload, TeamStarted):
            found.append(payload)
    return found


def version_that_built(events: Iterable[Any]) -> str | None:
    """The version that created the team, or None for a team started before 1.0.0."""
    found = stamps(events)
    return found[0].version if found else None


def version_running(events: Iterable[Any]) -> str | None:
    """The version that last started the team, or None for a team started before 1.0.0."""
    found = stamps(events)
    return found[-1].version if found else None
