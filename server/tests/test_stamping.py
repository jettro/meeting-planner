"""Every start of a team leaves one `TeamStarted` in its log (design_versioning.md R8, §4.1).

Through the real `LocalPlacement`, `TeamManager` and YAML event store, the way the server runs
them, with a team of one human and one stub: nothing here needs a model. The fourth way in,
the revive when a message reaches a stopped team, takes the same `resume_team` as a restore;
the spike ran it against the real server.
"""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
from akgentic.core import ActorSystem, AgentCard, Akgent, BaseConfig, BaseState
from akgentic.infra.adapters.community.local_placement import LocalPlacement
from akgentic.infra.adapters.community.local_runtime_cache import LocalRuntimeCache
from akgentic.team import TeamCard, TeamCardMember, TeamManager, YamlEventStore
from akgentic.team.ports import NullServiceRegistry
from fastapi.testclient import TestClient
from meeting_agents.human import ChannelHuman
from meeting_agents.messages import MESSAGE_TYPES
from meeting_agents.version import TeamStarted, built_with, stamps, version_running, version_that_built
from meeting_server.stamping import StampingPlacement, stamp_every_start
from meeting_server.yaml_types import install_yaml_representers


class Quiet(Akgent[BaseConfig, BaseState]):
    """A team member that does nothing, so a team can start and stop without a model."""


def card() -> TeamCard:
    quiet = TeamCardMember(
        card=AgentCard(
            agent_class=Quiet, description="Quiet", config=BaseConfig(name="@Quiet", role="Quiet")
        ),
        headcount=1,
    )
    human = TeamCardMember(
        card=AgentCard(
            agent_class=ChannelHuman, description="Human", config=BaseConfig(name="@Human", role="Human")
        ),
        headcount=1,
        members=[quiet],
    )
    return TeamCard(name="stamp-test", entry_point=human, members=[], message_types=MESSAGE_TYPES)


@pytest.fixture
def world(tmp_path):
    install_yaml_representers()
    system = ActorSystem()
    store = YamlEventStore(tmp_path / "events")
    registry = NullServiceRegistry()
    manager = TeamManager(system, store, service_registry=registry)
    placement = StampingPlacement(LocalPlacement(manager, registry))
    yield SimpleNamespace(manager=manager, store=store, placement=placement)
    system.shutdown()


def started(store: YamlEventStore, team_id, count: int, timeout: float = 5.0) -> list[TeamStarted]:
    """The team's stamps, once `count` of them are on disk: the orchestrator writes them."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        found = stamps(store.load_events(team_id))
        if len(found) >= count:
            return found
        time.sleep(0.05)
    raise AssertionError(f"fewer than {count} TeamStarted for team {team_id}: {found}")


def test_a_new_team_is_stamped_created_with_this_version(world):
    handle = world.placement.create_team(card(), "sanne@rag4p.org")
    [stamp] = started(world.store, handle.team_id, 1)
    assert stamp.started == "created"
    assert stamp.version == built_with().version != "unknown"
    assert "akgentic-team" in stamp.akgentic


def test_a_restore_adds_a_stamp_and_keeps_the_first(world):
    handle = world.placement.create_team(card(), "sanne@rag4p.org")
    started(world.store, handle.team_id, 1)
    world.manager.stop_team(handle.team_id)
    world.placement.resume_team(handle.team_id)
    found = started(world.store, handle.team_id, 2)
    assert [s.started for s in found] == ["created", "restored"]
    events = world.store.load_events(handle.team_id)
    assert version_that_built(events) == version_running(events) == built_with().version


def test_the_teams_a_boot_restored_are_stamped_and_placement_is_wrapped(world):
    """`warm()` runs inside `wire_community`; `stamp_every_start` catches up right after it."""
    handle = world.placement.create_team(card(), "sanne@rag4p.org")
    started(world.store, handle.team_id, 1)
    cache = LocalRuntimeCache()
    cache.store(handle.team_id, handle)
    services = SimpleNamespace(event_store=world.store, runtime_cache=cache, placement=object())
    stamp_every_start(services)
    found = started(world.store, handle.team_id, 2)
    assert found[-1].started == "restored at boot"
    assert isinstance(services.placement, StampingPlacement)


def test_a_team_from_before_1_0_0_has_no_version():
    assert version_that_built([]) is None
    assert version_running([]) is None


def test_the_server_says_which_version_runs(monkeypatch, tmp_path):
    from meeting_server.app import create_meeting_app
    from meeting_server.settings import ServerSettings

    app = create_meeting_app(
        ServerSettings(event_store_path=tmp_path / "events", workspaces_root=tmp_path / "ws")
    )
    with TestClient(app) as client:
        body = client.get("/platform/version").json()
    assert body["version"] == built_with().version
    assert body["akgentic"]["akgentic-infra"]
