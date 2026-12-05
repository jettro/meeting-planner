"""Every start of a team leaves a `TeamStarted` in its event log (design_versioning.md R8, §4.1).

An agent cannot write it: on a restore its events are kept out of the log until the replay
ends. The team layer can, through `TeamHandle.emitMessage`, and every start passes through
`services.placement`: `POST /teams`, `POST /teams/{id}/restore`, and the revive when a message
reaches a stopped team. So placement is wrapped.

The server's boot is the exception. `wire_community` restores the teams that were running
(`warm()`) before this code can wrap anything, so those are stamped right after it, from the
event store's running teams and the handles in the runtime cache.
"""

from __future__ import annotations

import logging
import uuid
from typing import TYPE_CHECKING, Any

from akgentic.core.messages import EventMessage
from akgentic.team.models import TeamStatus
from meeting_agents.version import Started, team_started

if TYPE_CHECKING:
    from akgentic.core.utils.serializer import SerializableBaseModel
    from akgentic.infra.protocols.placement import PlacementStrategy
    from akgentic.infra.protocols.team_handle import TeamHandle
    from akgentic.team.models import TeamCard

logger = logging.getLogger(__name__)


def stamp(handle: TeamHandle, started: Started) -> None:
    """Put a `TeamStarted` in the team's log. A stamp that fails never stops a team."""
    try:
        handle.emitMessage(EventMessage(event=team_started(started)))
    except Exception:  # noqa: BLE001
        logger.warning("could not stamp team %s as %s", handle.team_id, started, exc_info=True)


class StampingPlacement:
    """The real placement, plus a stamp after every create and resume."""

    def __init__(self, inner: PlacementStrategy) -> None:
        self._inner = inner

    def __getattr__(self, name: str) -> Any:
        # Anything else the tier's placement offers (LocalPlacement.instance_id) passes through.
        return getattr(self._inner, name)

    def create_team(
        self,
        team_card: TeamCard,
        user_id: str,
        user_email: str = "",
        team_id: uuid.UUID | None = None,
        catalog_namespace: str | None = None,
        metadata: SerializableBaseModel | None = None,
    ) -> TeamHandle:
        handle = self._inner.create_team(
            team_card,
            user_id,
            user_email=user_email,
            team_id=team_id,
            catalog_namespace=catalog_namespace,
            metadata=metadata,
        )
        stamp(handle, "created")
        return handle

    def resume_team(self, team_id: uuid.UUID) -> TeamHandle:
        handle = self._inner.resume_team(team_id)
        stamp(handle, "restored")
        return handle


def stamp_every_start(services: Any) -> None:
    """Stamp the teams the boot restored, then wrap placement so every later start is stamped.

    `services` is what `wire_community` returns. Call it once, straight after.
    """
    for process in services.event_store.list_teams(status=TeamStatus.RUNNING):
        handle = services.runtime_cache.get(process.team_id)
        if handle is not None:
            stamp(handle, "restored at boot")
    services.placement = StampingPlacement(services.placement)
