"""The three LLM specialists: @Scheduler, @FacilityManager and @Catering.

Each one owns a single service and does the part of the job that genuinely
needs judgement - reading a menu, picking a room, deciding which window to
report. Everything around that is deterministic and lives elsewhere.

The shape of every handler is the same, and deliberately so:

    assignment in  ->  act(assignment, OutputType)  ->  typed message out

The model is given a message to reason about and a type to answer in. It never
decides *who* to tell, and it never writes to the plan: the handler sends the
reply and @Coordinator records the result in its state. A model that could not do its job
says so through `succeeded`, and the handler turns that into an
`AssignmentFailed` - so a failure is reported as a failure rather than as a
plausible-looking id.
"""

from __future__ import annotations

import logging
from datetime import date as date_type
from datetime import datetime, timedelta
from typing import Any, TypeVar

from akgentic.agent import BaseAgent
from akgentic.agent.config import AgentConfig, AgentState
from akgentic.core import ActorAddress, Akgent
from pydantic import BaseModel
from pydantic_ai import AgentCapability

from meeting_agents.failures import failure_reason
from meeting_agents.guardrails import ApprovalRules, booking_rules_in
from meeting_agents.memory import MemoryItem, MemoryTool
from meeting_agents.messages import (
    AssignmentFailed,
    BookFacilitiesAssignment,
    BookMeetingAssignment,
    CancelAssignment,
    Cancelled,
    FacilitiesBooked,
    FindLocationAssignment,
    FindPeopleAssignment,
    FindPlaceAssignment,
    FindSlotsAssignment,
    LocationFound,
    LunchOrdered,
    MeetingBooked,
    NameMatch,
    OrderLunchAssignment,
    PeopleFound,
    Person,
    Place,
    PlaceFound,
    ProposedSlot,
    SlotsFound,
)
from meeting_agents.outputs import (
    BookedMeeting,
    BookedRoom,
    ChosenLocation,
    ClockError,
    FoundSlots,
    MatchedPeople,
    MatchedPlaces,
    OrderedLunch,
    ReleasedBooking,
    parse_clock,
)
from meeting_agents.plan import CompensationStep

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class SpecialistAgent(BaseAgent):
    """Shared failure handling for an agent that runs one assignment at a time."""

    def extra_capabilities(self) -> list[AgentCapability[Any]]:
        """The booking rules, when the agent's card lists them (design_guardrails.md GR1)."""
        rules = booking_rules_in(list(self.config.tools))
        return [ApprovalRules(card=rules)] if rules is not None else []

    def attempt(self, message, output_type: type[T], plan_id: str, sender) -> T | None:
        """Run the model, or report the failure upstream and answer `None`.

        An exception here is not exceptional in the ordinary sense - a model
        run can fail for a dozen reasons, and every one of them must reach the
        coordinator as a plain `AssignmentFailed` rather than die in this
        actor's thread and leave a plan waiting forever.
        """
        try:
            return self.act(message, output_type)
        except Exception as exc:  # noqa: BLE001 - deliberately broad; see docstring
            # The traceback is a debug detail, not news for the person at the
            # terminal: a provider timeout used to bury the one line that
            # mattered under two hundred lines of frames. The reason travels to
            # the coordinator and is reported there; `--verbose` still has the
            # full stack for when the cause is not obvious.
            # One readable line, whatever shape the failure had: a fallback
            # chain wraps its timeouts in a group (design_timeouts.md T6).
            reason = failure_reason(exc)
            logger.error("[%s] assignment failed: %s", self.config.name, reason)
            logger.debug("[%s] assignment failed", self.config.name, exc_info=True)
            self.fail(plan_id, reason, sender)
            return None

    def fail(self, plan_id: str, reason: str, recipient: ActorAddress | None) -> None:
        if recipient is not None:
            self.send(recipient, AssignmentFailed(plan_id=plan_id, reason=reason))

    def release(self, message: CancelAssignment, sender: ActorAddress) -> None:
        """Run one cancellation and answer, whatever happened.

        Unlike every booking handler, this one never reports `AssignmentFailed`:
        a cancellation that could not be done is not a failure of the plan, it
        is one line in the report of how the cancellation went. The caller is
        running a list and must get an answer for each entry, or the list
        stops.
        """
        try:
            released = self.act(message, ReleasedBooking)
        except Exception as exc:  # noqa: BLE001 - a cancel run fails like any other
            reason = failure_reason(exc)
            logger.error("[%s] could not cancel %s: %s", self.config.name, message.reference, reason)
            logger.debug("[%s] could not cancel", self.config.name, exc_info=True)
            released = ReleasedBooking(succeeded=False, reason=reason)

        self.send(
            sender,
            Cancelled(
                plan_id=message.plan_id,
                step=message.step,
                succeeded=released.succeeded,
                reason=released.reason,
            ),
        )


MAX_CANDIDATES = 3


def meeting_slots(
    windows: list[ProposedSlot], duration_minutes: int, limit: int = MAX_CANDIDATES
) -> list[ProposedSlot]:
    """Turn free *windows* into slots of exactly `duration_minutes`.

    `find_common_slots` answers with windows - "everyone is free from 09:00 to
    17:00" - and the prompt tells the model to relay them untouched, because
    arithmetic is where a model goes wrong. But a window is not a meeting: a
    live run proposed 09:00-17:00 for a one-hour meeting, and nothing between
    the agent and the booking call disagreed. Cutting windows into bookable
    slots is pure arithmetic, so it happens here where it can be tested.

    Slots start at the window's own start and step forward by the meeting's
    length, so every one of them fits inside the window it came from. The list
    is capped because these become a question for a human, and a choice of
    three is a question while a choice of eight is a chore.
    """
    step = timedelta(minutes=duration_minutes)
    day = date_type.min
    slots: list[ProposedSlot] = []

    for window in windows:
        start = datetime.combine(day, window.start)
        closes = datetime.combine(day, window.end)
        while start + step <= closes and len(slots) < limit:
            finish = start + step
            slots.append(ProposedSlot(start=start.time(), end=finish.time()))
            start = finish
        if len(slots) >= limit:
            break

    return slots


class Scheduler(SpecialistAgent):
    """Owns people's agendas, through the meeting service and nothing else."""

    def receiveMsg_FindSlotsAssignment(  # noqa: N802
        self, message: FindSlotsAssignment, sender: ActorAddress
    ) -> None:
        found = self.attempt(message, FoundSlots, message.plan_id, sender)
        if found is None:
            return
        if not found.succeeded:
            self.fail(message.plan_id, found.reason or "could not search agendas", sender)
            return

        try:
            windows = [ProposedSlot(start=parse_clock(s.start), end=parse_clock(s.end)) for s in found.slots]
        except ClockError as exc:
            self.fail(message.plan_id, str(exc), sender)
            return

        candidates = meeting_slots(windows, message.duration_minutes)
        if windows and not candidates:
            self.fail(
                message.plan_id,
                f"no common window is long enough for {message.duration_minutes} minutes",
                sender,
            )
            return

        self.send(sender, SlotsFound(plan_id=message.plan_id, candidates=candidates))

    def receiveMsg_FindPeopleAssignment(  # noqa: N802
        self, message: FindPeopleAssignment, sender: ActorAddress
    ) -> None:
        """Turn names into the people they could mean. A lookup: nothing is booked.

        Every candidate is reported, never a pick: a wrong guess is a meeting in a
        stranger's agenda, and choosing between two people called Daan is a
        question for the person who asked (design_chat.md §13.2). The answer
        goes to whoever asked, as every answer here does.
        """
        found = self.attempt(message, MatchedPeople, message.plan_id, sender)
        if found is None:
            return
        if not found.succeeded:
            self.fail(message.plan_id, found.reason or "could not search the address book", sender)
            return

        # Every name asked gets an entry, in the order asked - one the model
        # skipped is "nobody matches", not a silently dropped participant.
        by_name = {match.asked: match for match in found.matches}
        matches = [
            NameMatch(
                asked=name,
                candidates=[
                    Person(name=person.name, email=person.email)
                    for person in (by_name[name].candidates if name in by_name else [])
                ],
            )
            for name in message.names
        ]
        self.send(sender, PeopleFound(plan_id=message.plan_id, matches=matches))

    def receiveMsg_BookMeetingAssignment(  # noqa: N802
        self, message: BookMeetingAssignment, sender: ActorAddress
    ) -> None:
        booked = self.attempt(message, BookedMeeting, message.plan_id, sender)
        if booked is None:
            return
        if not booked.succeeded or booked.meeting_id is None:
            self.fail(message.plan_id, booked.reason or "the meeting was not booked", sender)
            return

        self.send(sender, MeetingBooked(plan_id=message.plan_id, meeting_id=booked.meeting_id))

    def receiveMsg_CancelAssignment(  # noqa: N802
        self, message: CancelAssignment, sender: ActorAddress
    ) -> None:
        """Take the meeting back out of everybody's agenda."""
        self.release(message, sender)


class FacilityManagerConfig(AgentConfig):
    """Who to ask for lunch, and who to report back to."""

    catering_name: str = "@Catering"
    coordinator_name: str = "@Coordinator"


class PendingFacilities(BaseModel):
    """A room that is booked while its lunch order is still being placed."""

    room_code: str
    booking_id: int


class FacilityManager(SpecialistAgent, Akgent[FacilityManagerConfig, AgentState]):
    """Books rooms, and owns lunch as part of arranging a meeting (D2).

    The coordinator asks for *facilities* and is told when they are ready. That
    lunch is involved at all, and that someone else orders it, is this agent's
    business - which is why @Catering reports here and not to the coordinator.
    """

    #: Narrows the inherited `config` to this agent's own type. The framework
    #: already builds it from `agent_class`; this tells the type checker so.
    config: FacilityManagerConfig

    def on_start(self) -> None:
        super().on_start()
        # Deliberately an instance attribute, not agent state. `AgentState`
        # carries the backstory this agent reasons with, so replacing it with a
        # subclass would silently drop the system prompt. This is in-flight
        # bookkeeping for the seconds between booking a room and hearing back
        # about lunch - it is not part of the agent's replayable state, and the
        # durable record of a plan belongs to @Coordinator's state regardless.
        self._pending: dict[str, PendingFacilities] = {}

    def receiveMsg_FindLocationAssignment(  # noqa: N802
        self, message: FindLocationAssignment, sender: ActorAddress
    ) -> None:
        """Turn a description into a location. A lookup: nothing is booked.

        The same move @Catering makes with a lunch wish (D9): this agent is the
        only one that can see the locations and what they are like, so the
        judgement stays here and the list never travels (design_chat.md §13.1).
        """
        remembered = self._place_facts(None, f'choosing a location for "{message.wish}"')
        message = message.model_copy(update={"remembered": remembered})
        chosen = self.attempt(message, ChosenLocation, message.plan_id, sender)
        if chosen is None:
            return
        if not chosen.succeeded or not chosen.location_id:
            self.fail(
                message.plan_id,
                chosen.reason or f'no location fits "{message.wish}"',
                sender,
            )
            return

        self.send(
            sender,
            LocationFound(
                plan_id=message.plan_id,
                location_id=chosen.location_id,
                name=chosen.name or chosen.location_id,
                reason=chosen.reason,
            ),
        )

    def receiveMsg_FindPlaceAssignment(  # noqa: N802
        self, message: FindPlaceAssignment, sender: ActorAddress
    ) -> None:
        """Turn a name into the places it could mean. A lookup: nothing is booked.

        Asked by `@Intake` before it remembers something about a place: only
        this agent sees the locations, so a fact is filed under the id it gives
        (design_memory.md M17). Every candidate, never a pick - as the people
        lookup does.
        """
        found = self.attempt(message, MatchedPlaces, message.plan_id, sender)
        if found is None:
            return
        if not found.succeeded:
            self.fail(message.plan_id, found.reason or "could not search the locations", sender)
            return
        candidates = [
            Place(location_id=place.location_id, name=place.name, room_code=place.room_code)
            for place in found.candidates
        ]
        self.send(sender, PlaceFound(plan_id=message.plan_id, asked=message.name, candidates=candidates))

    def receiveMsg_BookFacilitiesAssignment(  # noqa: N802
        self, message: BookFacilitiesAssignment, sender: ActorAddress
    ) -> None:
        remembered = self._place_facts(message.location_id, f"choosing a room at {message.location_id}")
        message = message.model_copy(update={"remembered": remembered})
        booked = self.attempt(message, BookedRoom, message.plan_id, sender)
        if booked is None:
            return
        if not booked.succeeded or booked.room_code is None or booked.booking_id is None:
            self.fail(message.plan_id, booked.reason or "no room was booked", sender)
            return

        if not message.with_lunch:
            self.send(
                sender,
                FacilitiesBooked(
                    plan_id=message.plan_id,
                    room_code=booked.room_code,
                    booking_id=booked.booking_id,
                ),
            )
            return

        catering = self.get_team_member(self.config.catering_name)
        if catering is None:
            self.send(
                sender,
                AssignmentFailed(
                    plan_id=message.plan_id,
                    reason=f"no {self.config.catering_name} on the team"
                    f" (room {booked.room_code}, booking {booked.booking_id} still booked)",
                    room_code=booked.room_code,
                    booking_id=booked.booking_id,
                ),
            )
            return

        self._pending[message.plan_id] = PendingFacilities(
            room_code=booked.room_code, booking_id=booked.booking_id
        )

        self.send(
            catering,
            OrderLunchAssignment(
                plan_id=message.plan_id,
                location_id=message.location_id,
                day=message.day,
                headcount=message.headcount,
                wish=message.lunch_wish,
            ),
        )

    def receiveMsg_LunchOrdered(  # noqa: N802
        self, message: LunchOrdered, sender: ActorAddress
    ) -> None:
        """Lunch is placed - now the facilities as a whole are ready."""
        room = self._take_pending(message.plan_id)
        if room is None:
            return

        coordinator = self.get_team_member(self.config.coordinator_name)
        if coordinator is None:
            logger.error("[%s] no %s to report to", self.config.name, self.config.coordinator_name)
            return

        self.send(
            coordinator,
            FacilitiesBooked(
                plan_id=message.plan_id,
                room_code=room.room_code,
                booking_id=room.booking_id,
                order_id=message.order_id,
                lunch_summary=message.summary,
            ),
        )

    def receiveMsg_AssignmentFailed(  # noqa: N802
        self, message: AssignmentFailed, sender: ActorAddress
    ) -> None:
        """@Catering could not order lunch.

        The room is already booked at this point, so this is the first place a
        compensation is genuinely owed. The coordinator is told rather than left
        waiting, and the room goes with it - named in the reason for the person,
        and as fields for the coordinator's record, so the failure's undo list
        and a later cancel both include it.
        """
        room = self._take_pending(message.plan_id)
        detail = f" (room {room.room_code}, booking {room.booking_id} still booked)" if room else ""
        coordinator = self.get_team_member(self.config.coordinator_name)
        if coordinator is None:
            return
        # The room travels as fields, not only as words: the coordinator records
        # it, so the failure's undo list - and a cancel - include it.
        self.send(
            coordinator,
            AssignmentFailed(
                plan_id=message.plan_id,
                reason=f"{message.reason}{detail}",
                room_code=room.room_code if room else None,
                booking_id=room.booking_id if room else None,
            ),
        )

    def receiveMsg_CancelAssignment(  # noqa: N802
        self, message: CancelAssignment, sender: ActorAddress
    ) -> None:
        """Release a room, or have @Catering release a lunch order.

        Both arrive here because the coordinator asked for *facilities* to be
        released and does not deal in lunch (D2). Which of the two this is, is
        decided by the step, and the step is also the name of the tool - so a
        room is released here and an order is passed to the agent that can see
        the nomnom service.
        """
        if message.step is not CompensationStep.CANCEL_ORDER:
            self.release(message, sender)
            return

        catering = self.get_team_member(self.config.catering_name)
        if catering is None:
            self.send(
                sender,
                Cancelled(
                    plan_id=message.plan_id,
                    step=message.step,
                    succeeded=False,
                    reason=f"no {self.config.catering_name} on the team",
                ),
            )
            return
        self.send(catering, message)

    def receiveMsg_Cancelled(  # noqa: N802
        self, message: Cancelled, sender: ActorAddress
    ) -> None:
        """@Catering is done with the order; pass the answer on unchanged.

        Nothing is remembered between the two halves: the message carries the
        plan and the step, so forwarding is all there is to do.
        """
        coordinator = self.get_team_member(self.config.coordinator_name)
        if coordinator is None:
            logger.error("[%s] no %s to report to", self.config.name, self.config.coordinator_name)
            return
        self.send(coordinator, message)

    # -- memory (design_memory.md M18, M19) ----------------------------------------

    def _memory(self) -> MemoryTool | None:
        return next((card for card in self.config.tools if isinstance(card, MemoryTool)), None)

    def _place_facts(self, location_id: str | None, reason: str) -> list[str]:
        """What people have said about places, selected in code before the model acts.

        Every place while a location is still being chosen - there are few - and
        only the chosen location's when a room is. Each selection is a
        `MemoryApplied` event, so the trace says why a room was passed over.
        """
        memory = self._memory()
        if memory is None:
            return []
        try:
            items: list[MemoryItem] = memory.place_items(location_id)[-memory.max_always_items :]
        except Exception:  # memory must never stop a booking
            logger.exception("[%s] place memory could not be read", self.config.name)
            return []
        memory.applied(reason, items)
        return [f"- {item.scope.removeprefix('place:')}, {item.situation}: {item.text}" for item in items]

    def _take_pending(self, plan_id: str) -> PendingFacilities | None:
        room = self._pending.pop(plan_id, None)
        if room is None:
            logger.error("[%s] no pending room for plan %s", self.config.name, plan_id)
        return room


class Catering(SpecialistAgent):
    """Orders lunch, through the nomnom service and nothing else."""

    def receiveMsg_OrderLunchAssignment(  # noqa: N802
        self, message: OrderLunchAssignment, sender: ActorAddress
    ) -> None:
        ordered = self.attempt(message, OrderedLunch, message.plan_id, sender)
        if ordered is None:
            return
        if not ordered.succeeded or ordered.order_id is None:
            self.fail(message.plan_id, ordered.reason or "no lunch was ordered", sender)
            return

        self.send(
            sender,
            LunchOrdered(
                plan_id=message.plan_id,
                order_id=ordered.order_id,
                summary=ordered.summary,
            ),
        )

    def receiveMsg_CancelAssignment(  # noqa: N802
        self, message: CancelAssignment, sender: ActorAddress
    ) -> None:
        """Cancel the order. The answer goes back to @FacilityManager, who asked."""
        self.release(message, sender)
