# A version for the demo, and on every team it builds — design

> **Status:** built, 2026-12-05, on branch `versioning`; 1.0.0 is not released yet (§5 step 4).
> Verified in the rebuilt Docker stack: the footer, `/platform/version`, and a `created` and a
> `restored at boot` stamp in the real event store. S1 run the same day: R8 amended, the server stamps a team, not
> an agent (§4.1). The same day the terminal CLI was dropped from the project (R10), so the
> version is for the server and the GUI. Nothing built.
>
> **Starts from:** the sdworx discussion "Evolving teams and events in akgentic" (2026-12-05).
> Its first rule, *store a version with everything that is persisted*, is the part this design
> takes on. The rest (converting old teams, a card change as an experiment) needs this first and
> gets a design of its own (§9).
>
> *A design records what was decided and why, at the time; it is not kept current.*

The demo has no version. All six packages say `0.1.0` and have said so since the first commit;
the GUI says `0.0.0`. There are no tags and no changelog. A team in the event store doesn't
record which code built it, so after a change nobody can tell which teams are old.

The proposal is to **release the demo as one thing, with one version, starting at 1.0.0 today**.
The version gets a changelog, a git tag and a `make` target. And **every team records the version
that started it**, in its own event log, each time it starts.

---

## 1. What is there today

| | |
|---|---|
| Packages | `meeting-planner` (root, `package = false`), `meeting-agents`, `meeting-server`, `meeting-service`, `location-service`, `nomnom-service`: all `0.1.0`. `gui/package.json`: `0.0.0`. `talk/agent-demo` is outside the uv workspace |
| Tags, changelog | None. 149 commits on `main` since 2026-10-21 |
| Version at runtime | Nowhere: no route, no CLI flag, nothing in the GUI |
| Images | Built locally by `docker compose build`; no registry, no image tags. The server image installs the workspace with `uv sync --frozen`, so the package metadata is in the image |
| Version on a team | None (verified in the akgentic code, see the sdworx doc and below) |

What akgentic offers for a stamp, checked in the installed modules (core 1.5.15, team 1.13.0):

- **No version field anywhere.** `Message`, `PersistedEvent`, `AgentStateSnapshot`, `Process` and
  catalog `Entry` have none. A field we add to a subclass of an akgentic class is kept only by our
  own classes; `extra="ignore"` drops anything else silently.
- **`Process.metadata`** is a typed, indexed slot on the team. But the *client* fills it in
  (`POST /teams`, `gui/src/api/client.ts`), and only `meeting-planner` declares a
  `metadata_type`. A version the browser sends would just be what the browser claims.
- **`Akgent.notify_event(obj)`** puts any object on the event log as an `EventMessage`.
  `guard.py` already uses it. *(S1: an agent's event is lost on restore, §4.1.)*
- **`TeamHandle.emitMessage(msg)`** does the same from outside the team, through the
  orchestrator, and it is persisted on create and on restore alike. This is the seam.
- **Every start goes through `services.placement`**: `create_team`, the explicit restore, the
  revive when a message reaches a stopped team, and the server's boot (`warm()`). Boot is the odd
  one: it runs inside `wire_community`, before our code can wrap anything.

## 2. Decisions

| # | Decision | Why |
|---|---|---|
| R1 | **One version for the whole demo**, the same in all six `pyproject.toml` files and `gui/package.json`. The root `pyproject.toml` is the source; the others follow it | It is released, run and shown as one thing. Per-package versions would make "which teams are old" a question about seven numbers. `talk/` is not part of it |
| R2 | **Semantic versioning, with one rule about stored teams.** *Major*: may break stored teams; the changelog says what happens to them. *Minor*: a bigger feature; teams from earlier versions must still restore, and a minor may ship a conversion for them. *Patch*: a fix; changes nothing that is stored (no class moved, no field removed or made required, no card shape changed) | It is the rule the sdworx doc ends with: *behaviour changes apply to new teams, old teams keep working with what still loads*. The release number says up front how hard that was |
| R3 | **A patch may still convert, but only on purpose.** `make release-patch` refuses when the changelog's unreleased section has a *Stored teams* entry, unless `ALLOW_STORED_CHANGE=1` | You asked that patches don't touch conversion, and that it stays possible. This makes the exception visible instead of forbidden |
| R4 | **`CHANGELOG.md` at the root**, in the Keep a Changelog shape: an `Unreleased` section on top, and per release `Added`, `Changed`, `Fixed`, plus our own **`Stored teams`**: what happens to a team built by an earlier version | The `Stored teams` heading is what R2 and R3 read. Without it, nobody can tell from the changelog whether a release touches old teams |
| R5 | **`make release-major`, `release-minor`, `release-patch`.** Each runs `make check` and `make gui-build`, bumps the version everywhere, turns `Unreleased` into `[x.y.z] - date`, commits `Release x.y.z` and makes an annotated tag `vx.y.z`. **It never pushes**; it prints the push command | One command, nothing to forget. Make targets can't contain a `:` without escaping, hence `-`. Pushing stays your decision, as it is today |
| R6 | **The bump is a small script, `scripts/release.py`, run by the targets.** It uses `uv version <x.y.z> --package … --frozen` for each member, one `uv lock`, and `npm version <x.y.z> --no-git-tag-version` in `gui/` | uv 0.12 can set a version per workspace member, and npm updates `package-lock.json` too. The changelog edit and the checks are easier to read in Python than in a Makefile |
| R7 | **The version is visible at runtime**: `meeting_agents.version.built_with()` gives the app version (from the package metadata), the git commit (a `GIT_COMMIT` build argument in the Dockerfiles, `git rev-parse` on the host) and the versions of the seven akgentic modules. The server answers `GET /platform/version` (public, like `/platform/health`). The GUI shows its own version and the server's in the footer | If you can't see the version, you can't compare it with what a team says. GUI and server are built separately, so the footer shows both, and a mismatch shows up |
| R8 | **Every team records what started it, on every start: a `TeamStarted` event** (`version`, `commit`, `akgentic` versions, `started: "created" \| "restored"`). *(Amended after S1, §4.1.)* **The server writes it**, not an agent: `meeting_server` wraps `services.placement` so that every `create_team` and `resume_team` ends with `handle.emitMessage(EventMessage(event=TeamStarted(...)))`. The teams `warm()` revived at boot are stamped right after `wire_community`, from the event store's running teams and the runtime cache. | It is append-only, it lives in the team's own log, and it covers every way a team starts. Every event belongs to the version in the last `TeamStarted` before it, akgentic's own events included, without changing akgentic. The first one is the `created_with` from the sdworx doc |
| R9 | **1.0.0 is today's `main`.** The 1.0.0 changelog entry summarises what exists (the three services, the team, the chat team, memory, guardrails, cancel, timeouts) and points to their designs. It doesn't rebuild history | It is a demo; a reconstructed 0.x history would be fiction. Teams built before 1.0.0 have no `TeamStarted`. That is how you recognise them: *version unknown, before 1.0.0* |
| R10 | **The terminal CLI goes, in a commit of its own before this one**: `plan-meeting`, `cli.py` and its tests, the `agents` image and compose service, the two `make` targets. The console stays | The GUI and the server are the demo. The CLI built teams without an event store, so it had nothing to stamp and would be a second, unversioned way in. Removing it first keeps this change about versions |

What a release looks like:

```text
make release-minor
  → on main, tree clean, Unreleased not empty         (else stop)
  → make check, make gui-build                         (else stop)
  → 1.0.0 → 1.1.0 in 6 pyproject.toml, uv.lock, gui/package.json, package-lock.json
  → CHANGELOG: "## [Unreleased]" → "## [1.1.0] - 2026-12-12", a new empty Unreleased on top
  → git commit -m "Release 1.1.0"; git tag -a v1.1.0 -m "Release 1.1.0"
  → prints: git push origin main v1.1.0
```

## 3. The stamp, in more detail

```python
@dataclass(frozen=True)
class TeamStarted:
    version: str            # "1.1.0"
    commit: str | None      # "d89df98", None when it isn't known
    akgentic: dict[str, str]  # {"akgentic-core": "1.5.15", ...}
    started: Literal["created", "restored", "restored at boot"]
```

- **A dataclass in `meeting_agents`**, like the guard's events. Its class path is part of the
  stored log from then on, so it must never move (the sdworx doc's first kind of change). That is
  written down next to the class.
- **Its `sender` is `@Orchestrator`**, because the team layer emits it. Event #1 to #3 of a team
  are the `StartMessage`s; the first stamp follows the agents' own start-up events. The rule for
  reading: *events before the first stamp belong to the first stamp's version.*
- **`started`** is `created`, `restored` or `restored at boot`. The last one is the event that
  says a server upgrade reached a team that was running.
- **One per start, not per event.** Stamping each event would need akgentic to change. A stamp per
  start gives the same answer: the events between two stamps were written by the first stamp's
  version.
- **The snapshot** (`states/<agent>.yaml`) is overwritten on each state change, so it is always
  written by the version that is running at the time. The last `TeamStarted` says which one.
- **Reading it back**: `the_version_that_built(events)` (the first stamp) and
  `the_version_running(events)` (the last one). These are what a later conversion asks, and what
  the GUI's list of runs can show.

## 4. Spikes, before building

- **S1: does `on_start` run on restore, and does a `notify_event` sent from it reach the log in
  the right place?** It has to come after the agent's `StartMessage`. akgentic's restorer calls
  `init_state` *after* spawning, so `on_start` can't read the restored state, and must not need
  to. It also has to tell `created` from `restored`. Candidate: on restore, the replay re-emits
  state right after each `StartMessage` (`restorer.py`), so an agent could check whether
  `init_state` has run. A simpler fallback is the server telling the team through a message. Run
  it on a real team: create it, stop it, restore it, read `events.yaml`. **Run 2026-12-05; the
  agent route fails on restore, the server route holds.** See §4.1.
- **S2: what does the console do with an unknown event type?** *(Not blocking: the GUI and the
  server are what matter here. Check it when the console is open anyway.)* `TeamStarted` is a new
  `EventMessage` payload. It should show it, or at least not break on it. Check in the console
  (`make console`), as S2 did for `failed_attempts` in the timeouts design.

### 4.1 S1 — run 2026-12-05

Two spikes, both on the chat team with a YAML event store in a temp directory and the MCP
servers from `make up`. Scripts in the session scratchpad (`spike_v_s1.py`, `spike_v_s1b.py`).

**The agent route.** `@Intake.on_start` patched to `notify_event(TeamStarted(...))`, then
`TeamManager` create → stop → resume:

| seq | sender | event |
|---|---|---|
| 3 | `@Intake` | `StartMessage` |
| 8 | `@Intake` | `TeamStarted` *(from `on_start`, on create)* |
| 21 | `@Orchestrator` | `TeamStoppingEvent` |
| — | | *nothing from `on_start` on resume* |

On create it lands where it should. On resume `on_start` runs, but its event never reaches the log.
The restorer spawns the agents before it attaches the subscribers, and the persistence subscriber
is set to `restoring` until the replay ends (`restorer.py` phase 2g, `manager.resume_team`). That
is on purpose, to avoid writing duplicate events, and it means an agent can't stamp a restore.

**The server route.** The real server in-process, with `wire_community` wrapped: `placement`
stamps through `TeamHandle.emitMessage`, and the teams `warm()` brought back at boot are stamped
after wiring. Four starts of one team:

| seq | sender | event | how it started |
|---|---|---|---|
| 19 | `@Orchestrator` | `TeamStarted created` | `POST /teams` |
| 21 | `@Orchestrator` | `TeamStarted restored` | `POST /teams/{id}/restore` |
| 23 | `@Orchestrator` | `TeamStarted restored` | a message to the stopped team (revive) |
| 24 | `@Human` | `SentMessage` | *the message, after the stamp* |
| 47 | `@Orchestrator` | `TeamStarted restored at boot` | a new server on the same store, team left running |

Every start is stamped once, before anything the new start does. On the revive path the stamp
comes before the message that caused it. On create, one `SentMessage` from `@ActorSystem` (#18)
comes before the stamp, hence the reading rule in §3.

**What it means for the build.** R8 moves from `meeting_agents` to `meeting_server`: a
`StampingPlacement` that delegates to the real one, plus the boot stamp. `TeamStarted` itself stays
in `meeting_agents`, because that's where the event's class path lives. Two side notes:

- Two concurrent resumes of one team share one handle, so the wrapper would stamp it twice. That
  is harmless, since the reading rule takes the last stamp.
- `wire_community` is wrapped because boot happens inside it. The build should wrap it in
  `create_meeting_app` in the plain way: call it, stamp the warm teams, swap `placement`.

## 5. Build plan (after review)

On a branch, as usual. First, in a commit of its own, the CLI goes (R10).

1. `CHANGELOG.md` with `Unreleased` filled in for this change; `scripts/release.py`; the three
   `make` targets (R3–R6). A test for the changelog handling and the version arithmetic.
2. `meeting_agents/version.py` (`built_with()`), the `GIT_COMMIT` build argument in the server
   Dockerfile and in `docker-compose.yml`, `GET /platform/version`, the GUI footer (R7).
3. `TeamStarted` in `meeting_agents`; `StampingPlacement` and the boot stamp in `meeting_server`,
   with a test per start path (create, restore, revive, boot) on a YAML store (R8, §4.1).
4. Merge into `main`, then `make release-major`: 0.1.0 → **1.0.0**, tag `v1.0.0` (R9). This first
   release has an empty *Stored teams* section: older teams simply carry no stamp.

## 6. Open questions

**Q1: one version for the services too?** They are separate FastAPI apps with their own images.
Recommendation: **yes, lockstep.** They are only released as part of the demo, and a separate
number for each is bookkeeping nobody reads.

**Q2: push the tag automatically?** Recommendation: **no** (R5). `main` isn't pushed today
either. The target prints the command.

**Q3: tag the Docker images with the version?** Compose builds them locally under default names.
Recommendation: **not now.** The running version is visible through R7 anyway. It is worth doing
the day there is a registry.

**Q4: is the GUI footer the right place?** Recommendation: **yes, small and grey**:
`gui 1.1.0 · server 1.1.0 (d89df98)`. It is what you'd want to see on a screenshot from the talk.

## 7. Not doing

- **Converting old teams.** R2 sets the rule and R8 gives the information. Doing it is the next
  design (§9).
- **A version field on akgentic's records.** That is a framework change and belongs to the sdworx
  discussion. R8 gets the same answer without it.
- **Using `Process.metadata` for the version.** The client fills it in, and only one of the three
  teams declares it (§1).
- **Release automation in CI.** There is no CI here; `make check` is the equivalent.

## 8. Considered

- **A `VERSION` file as the source.** It is easy to read from a Dockerfile, but it is a seventh
  copy next to the files uv and npm already maintain. The root `pyproject.toml` is already read by
  `uv version`.
- **`bump-my-version` or `python-semantic-release`.** Both are fine tools, but they bring a
  dependency and a config file. uv and npm already handle the version bump, and the rest is about
  forty lines.
- **Commit-message-driven versions (conventional commits).** The commit messages here are prose
  on purpose. The version is a decision, and `make release-<kind>` is where it's made.

## 9. Next: a card change, on purpose

Once 1.0.0 is tagged and teams carry `TeamStarted`, the experiment from the sdworx discussion can
run here against real releases. Build teams on 1.0.0, then release a 1.1.0 that makes one change
of each kind:

- a tool class moved;
- a state field removed;
- a required field added;
- a prompt changed.

Restore the 1.0.0 teams and see what happens. Then try the cheap fixes: a stand-in class left at
the old path, and a converter keyed on the version in `TeamStarted`. The two "not yet verified"
items from that doc (dynamic system-prompt parts after a restore, a call to a tool that's gone)
come along. That is its own design, [`design_evolving_teams.md`](design_evolving_teams.md) (proposed
2026-12-06).

## 10. Changelog

- 2026-12-05: Proposed. The starting point is the sdworx doc on evolving teams, after checking its
  akgentic claims in the installed modules. They hold, with two corrections: an unreadable nested
  class or a new required field skips the *whole* event, which for a `StartMessage` means the
  agent isn't respawned at all; and `Process.metadata` exists, though it isn't the right place
  for this (§7).
- 2026-12-05: S1 run. An agent can't stamp a restore, because its event in `on_start` is dropped
  while the team restores. The server can: a wrapper around `services.placement` plus a stamp
  after boot puts one `TeamStarted` in the log for every create, restore, revive and reboot. R8,
  §1, §3 and the build plan amended.
- 2026-12-05: The terminal CLI is dropped from the project, in its own commit before the build
  (R10). The version is now for the server and the GUI; `plan-meeting --version` is gone from R7.
  S2 (the console) no longer blocks.
- 2026-12-05: Built (§5 steps 1-3). `CHANGELOG.md`, `scripts/release.py` with its tests, and
  `make release-major|minor|patch`. These check the branch, a clean tree and the changelog
  *before* the two-minute `make check`, and end with `uv sync`, because the version is read from
  the installed package's metadata. `meeting_agents/version.py` holds `built_with()`,
  `TeamStarted`, `version_that_built` and `version_running`. `meeting_server/stamping.py` holds
  `StampingPlacement` and `stamp_every_start`, with tests for created, restored and restored at
  boot. `GET /platform/version` is public, and the GUI footer turns orange when the GUI and server
  versions differ. The GUI moved from 0.0.0 to 0.1.0 to line up with the rest. The Trace already
  shows `TeamStarted` as a row of its own; nothing needed changing there. 530 tests.
