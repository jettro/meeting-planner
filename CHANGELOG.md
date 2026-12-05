# Changelog

What changed in each release of the meeting planner. One version covers the whole demo: the
three services, the agent team, the server and the GUI (`design_versioning.md` R1).

- **Major** may break teams stored by an earlier version; *Stored teams* says what happens to them.
- **Minor** adds a bigger feature; teams from earlier versions still restore.
- **Patch** fixes something and changes nothing that is stored. `make release-patch` refuses a
  *Stored teams* entry unless `ALLOW_STORED_CHANGE=1`.

Write under *Unreleased* as you go; `make release-major|minor|patch` turns it into the release.

## [Unreleased]

## [1.0.0] - 2026-12-05

The first release: the demo as it stands on 2026-12-05.

### Added

- Three services, each with a REST API and an MCP server: meetings, locations and food
  (`services.md`).
- The agent team: a plain-code `@Coordinator` that runs the booking saga, with `@Scheduler`,
  `@FacilityManager` and `@Catering`, and two questions for the person (`team.md`,
  `design_akgents.md`).
- The conversation: `@Intake`, a team you talk to, guarded by `@Guard` (`conversation.md`,
  `design_chat.md`, `design_guardrails.md`).
- Memory: four kinds, chosen by code, with a journal and a Memory page, tidied by `@Keeper`
  (`memory.md`, `design_memory.md`).
- The server and the planner: the team as a service, a login, the trace, revive, cancel and move
  (`server.md`, `design_gui.md`, `design_auth.md`, `design_durability.md`, `design_cancel.md`,
  `design_move.md`).
- A model request that never answers is given up after 60 s and asked once more
  (`design_timeouts.md`).
- A version, a changelog and `make release-major|minor|patch`. `GET /platform/version` and the
  planner's footer show the running version. Every team records which version started it, on every
  start, as a `TeamStarted` event (`design_versioning.md`).

### Removed

- The terminal CLI (`plan-meeting`): the GUI and the server are the demo.

### Stored teams

- Teams started before this release carry no `TeamStarted` event; read them as *version unknown,
  before 1.0.0*. They restore as before.
