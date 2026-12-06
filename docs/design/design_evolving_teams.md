# Old teams on new code: upgrading events as they are read — design

> **Status:** proposed, 2026-12-06. Nothing built, no spikes run yet (§4).
>
> **Starts from:** `design_versioning.md` §9, and the sdworx discussion "Evolving teams and events
> in akgentic". The versioning design gave every team the information: a `TeamStarted` stamp says
> which version wrote each part of its log. It left the use of that information to this design
> (§7 there, *Converting old teams*).
>
> *A design records what was decided and why, at the time; it is not kept current.*

A team in the event store outlives the code that built it. On restore, akgentic rebuilds it from
its own log: it imports every class by the dotted name that was stored, validates every event
against today's class, and hands the agents their stored state. When the code has changed since,
some of that fails, mostly quietly: an event is skipped, a field is dropped, or the whole team
won't come back.

The proposal is to **upgrade a stored team as it is read, never on disk**. Our own event store,
a thin subclass of akgentic's YAML store, runs each raw YAML document through small upgrade
functions before akgentic validates it. Each release that changes something stored ships its
upgrades. The `TeamStarted` stamps say which upgrades a document needs. Everything that reads a
team gets the upgraded shape, because everything reads through the store: the restore, the trace
and the Memory page.

---

## 1. What is there today

Checked on 2026-12-06 in the installed akgentic 1.5.15 / team 1.13.0 / infra 1.18.1 / agent
1.8.2 / llm 2.5.2 and pydantic-ai, and in a real `events.yaml` in the Docker stack.

- **Raw documents exist in one place only.** `YamlEventStore.load_events` reads the whole
  `events.yaml` with `yaml.safe_load_all` and then calls `PersistedEvent.model_validate(doc)` per
  document. A `ValueError` skips that one document with "Skipping corrupted event". The same goes
  for `load_agent_states` and `load_agent_state`, per `states/<agent>.yaml`. After that step there
  is nothing left to repair: what didn't load is gone, what loaded has already lost its dropped
  fields.
- **Every reader goes through the store.** The restorer (`_load_persisted_data`), infra's team
  service (the events endpoint the trace reads, the states endpoint), infra's worker route and our
  Memory page (`memory_page.py`, `load_agent_states`). There is no second path to the files.
- **The store can be swapped.** `wire_community(..., event_store=...)` takes an injected
  `EventStore`; `create_meeting_app` calls it today without one.
- **The raw shape** of a stamp, as stored (team `916c2847`, two stamps, `0.1.0` from a pre-release
  build and `1.0.0` at boot):

  ```yaml
  event:
    __model__: akgentic.core.messages.orchestrator.EventMessage
    event:
      __model__: meeting_agents.version.TeamStarted
      version: 1.0.0
      commit: 0701ff4
      started: restored at boot
  ```

  Classes are named by `__model__` (Pydantic models and dataclasses) and agents by
  `__actor_type__` in every address (`sender`, `recipient`, `parent`).
- **How a team comes back** (`restorer.py`):
  1. Each live agent is respawned from its `StartMessage`: `import_class(sender.__actor_type__)`
     and `config = sm.config`. An agent class that moved makes `import_class` raise inside the
     restore, the restore rolls back, and **the whole team doesn't restore**. That is worse than
     the one skipped event noted in the versioning design.
  2. `init_state(snapshot.state)` then overwrites the state `on_start` just built.
  3. `init_llm_context(events)` folds the agent's `LlmMessageEvent`s back into the model's history.
- **The prompt of a restored agent is the old one.** `BaseAgent.on_start` sets
  `state.backstory = config.prompt.render()`. The system prompt is a *dynamic* pydantic-ai prompt,
  `agent_backstory`, that returns `state.backstory`. pydantic-ai re-evaluates dynamic parts in the
  history on every run (`_reevaluate_dynamic_prompts`, keyed on the function's `__qualname__`).
  But step 2 has just put the snapshot's backstory back. So a restored agent reasons with **the
  prompt of the version that last saved its state**, whatever the card says now. That answers one
  of the sdworx doc's two "not yet verified" items, from the code only; S1 runs it.
- **A snapshot is rewritten on every state change**, in the shape of the code that is running.
  A state upgraded on read is therefore on disk in the new shape after its next change. Events are
  never rewritten.
- **akgentic's own precedent** is offline. `akgentic.team.migration` converted the team document
  once, for its structural projection: read the raw documents, convert, write through the store,
  "BETWEEN stopping the old version and starting the new one". `akgentic.team.store_copy` copies
  every team from one `EventStore` to another, through the store's own reads.

What each kind of change from the sdworx doc does to a stored team today:

| Change | What happens on restore | Visible? |
|---|---|---|
| A message, state or tool class moved | Inside a list: the element is dropped. Elsewhere: the event is skipped | A WARNING in the log |
| An agent class moved | The restore fails and rolls back; the team stays stopped | An error on restore |
| A field removed | Dropped silently (`extra="ignore"`) | No |
| A required field added | The event (or snapshot) is skipped | A WARNING in the log |
| A prompt changed | The restored agent keeps the old prompt, from its snapshot | No |
| A tool removed | Old tool calls stay in the model's history; what the next run does is unknown | S4 |

## 2. Decisions

| # | Decision | Why |
|---|---|---|
| E1 | **Upgrade on read, in the store.** `meeting_server.upgrading_store.UpgradingEventStore` subclasses `YamlEventStore` and overrides `load_events`, `load_agent_states` and `load_agent_state`. They parse exactly as akgentic does, but each raw document passes through the upgrades before `model_validate`. `create_meeting_app` passes it to `wire_community(event_store=...)` | It is the only place raw documents exist, and every reader goes through it. Nothing on disk changes, so the log stays the true history, a backup stays a backup, and rolling back to the previous version still works |
| E2 | **Upgrades are plain functions on raw dicts, one module per release**: `meeting_agents/upgrades/v1_1_0.py` with `EVENTS` and `STATES`, lists of `Callable[[dict], dict \| None]`. A registry in `meeting_agents/upgrades/__init__.py` lists the modules in version order | They describe changes to our agents, messages and states, so they live next to them. The server only applies them. A dict in, a dict out, testable without a team |
| E3 | **Every upgrade is idempotent: it checks the shape before it changes anything.** "If `__model__` is the old path, rename it", "if `place` is missing, add it". On anything else it returns the document unchanged | A snapshot carries no version. And if the log is ever compacted (E8), its old stamps would ask for upgrades that already ran. A shape check makes running one twice harmless, so the version never has to be exact |
| E4 | **The stamps narrow which upgrades run.** Each event belongs to the version in the last `TeamStarted` before it, read from the raw documents (`event.event.__model__ == "meeting_agents.version.TeamStarted"`). Events before the first stamp belong to the first stamp's version; a log with no stamp, or a stamp below 1.0.0, counts as `0.0.0`. An event runs the upgrades of every release above its version. States run them all (E3) | Most events of a new team need nothing; skipping them keeps reads cheap. It is also how a stamp earns its keep: without it, every upgrade would run on every event forever |
| E5 | **An old team keeps its behaviour unless an upgrade says otherwise.** A new prompt, model or tool list reaches new teams; a restored agent keeps what its snapshot holds (§1). An upgrade may still move an old team onto the new behaviour: change `backstory` in the state and `prompt` in the `StartMessage` config. That is then a decision per change, written under *Stored teams* | It is the sdworx rule (*behaviour changes apply to new teams, old teams keep working*), and the restore already behaves this way. Upgrading a half-finished booking to a new prompt is sometimes right, and never something to do without noticing |
| E6 | **A class that moves gets a rename upgrade, not a stand-in left at the old path.** A helper, `rename_class(old, new)`, walks a document and replaces the path in `__model__` and `__actor_type__` | A stand-in works too, but stays in the code for as long as any old team exists, and nobody can see which ones are still needed. A rename is in the release's own upgrade module, next to the reason for it |
| E7 | **A release with a *Stored teams* entry ships an upgrade module for its version**, even an empty one whose docstring says why nothing is needed (a removed field nobody reads, say). A test checks that every release in `CHANGELOG.md` after 1.0.0 with a *Stored teams* section has its module | It ties R2/R4 of the versioning design to code. The changelog says what happens to old teams; the module is what makes it happen; the test makes forgetting one a failing `make check` |
| E8 | **No rewriting, now.** A later compaction is possible without new machinery: `akgentic.team.store_copy.copy_store(UpgradingEventStore(old), YamlEventStore(new))` reads every team through the upgrades and writes it in the new shape. Old upgrade modules can then go. Not built until upgrades start to pile up | `copy_store` reads through the `EventStore` protocol, so with this store as the source it is already copy-and-transform. Building it now would be a tool without a reason |
| E9 | **Nothing is converted silently.** An upgrade may drop an event on purpose (return `None`), and says why in its docstring. The store logs once per team and load, at INFO, which upgrades changed how many documents. The trace shows the upgraded events, not the stored ones | When an old team behaves oddly, the first question is "what was changed on the way in". The answer should be in the log, not in a debugger |
| E10 | **Upgrading is for minors and majors.** A patch ships no upgrade module unless `ALLOW_STORED_CHANGE=1` (R3 of the versioning design, unchanged) | The rule already exists; this design only gives it something to refuse |

What reading an old team looks like:

```text
restore team 916c2847   (stamps: 1.0.0 created, 1.0.0 restored at boot; running 1.1.0)
  load_events
    → safe_load_all(events.yaml)                         raw dicts
    → chapters from raw TeamStarted docs                  every event: 1.0.0
    → each event: upgrades 1.1.0 (EVENTS)                 rename, add a field, ...
    → PersistedEvent.model_validate(doc)                  akgentic, unchanged
    → INFO "team 916c2847: v1_1_0.rename_find_people 4, v1_1_0.add_place 1"
  load_agent_states
    → each snapshot: every STATES upgrade (shape-checked)
  respawn, init_state, init_llm_context                  akgentic, unchanged
  → StampingPlacement adds "1.1.0 restored"
```

## 3. Upgrades, in more detail

- **The signature.** `def upgrade(doc: dict) -> dict | None`. `doc` is the whole stored document:
  for an event the `PersistedEvent` (`team_id`, `sequence`, `event: {...}`), for a state the
  `AgentStateSnapshot` (`agent_id`, `state: {...}`). Upgrades may change it in place and return it.
- **Helpers**, in `meeting_agents/upgrades/helpers.py`: `rename_class(doc, old, new)`,
  `walk(doc, model)` (every nested dict whose `__model__` is `model`), `payload(doc)` (the
  `EventMessage`'s `event`, if there is one).
- **What each kind of change needs** (the table in §1):
  - *class moved*: `rename_class`, in `EVENTS` and, for state and tool-state classes, `STATES`;
  - *agent class moved*: the same, in `EVENTS`, where `__actor_type__` is stored (every
    `StartMessage` and address);
  - *field removed*: usually nothing. If the value still matters, move it to its new place;
  - *field added, required*: fill it in, from other fields or a default stated in the docstring;
  - *prompt changed*: nothing, unless E5's choice is to move old teams along: then `backstory` in
    `STATES` and `config.prompt` in the agent's `StartMessage`;
  - *tool removed*: depends on S4.
- **Order.** Modules run oldest first, and within a module in list order. A document upgraded from
  1.0.0 to 1.3.0 passes 1.1.0, 1.2.0 and 1.3.0, and each module only has to know its own change.
- **The parsing is copied from akgentic** (§6 Q3). A test pins the source of the three
  `YamlEventStore` methods by hash, so an akgentic upgrade that changes them fails `make check`
  instead of quietly reading differently.

## 4. Spikes, before building

None needs a paid model except S4, which needs one short call.

- **S1: which prompt does a restored agent reason with?** A team with one `BaseAgent` on
  pydantic-ai's `FunctionModel`, which records the system prompt it receives. Create it with prompt
  A, stop it, restore it from a card with prompt B. Expected from §1: A. Then restore with a state
  upgrade that sets `backstory` to B: expected B.
- **S2: the seam.** `UpgradingEventStore` passed to `wire_community`. Check that the restore,
  the events endpoint (the trace) and the Memory page all get the upgraded documents, and that
  the persistence subscriber still writes through the inherited `save_event`. A no-op upgrade
  counting its calls is enough.
- **S3: an agent class that moved.** Copy a stored team, change its `__actor_type__` for
  `@Quiet` to a path that doesn't exist, and restore: expected a rollback, the team stopped. Then
  add `rename_class` back to the real path: expected it restores.
- **S4: a tool that's gone.** Restore an agent whose history holds a `ToolCallPart` and its
  `ToolReturnPart` for a tool that is no longer registered, and send it one message on the real
  model. Does pydantic-ai or the provider refuse? If so, the upgrade turns old calls into text
  ("called `find_people`, which returned ...") in the `LlmMessageEvent`s.

## 5. Build plan (after review)

On a branch `evolving-teams`; this design goes to `main` on its own.

1. **Fixtures from 1.0.0.** Build two teams in the Docker stack on 1.0.0, one finished and one
   waiting for a slot approval, and copy their directories to `server/tests/fixtures/teams_1_0_0/`.
   Demo personas only; checked for anything that looks like a key before committing.
2. **`meeting_agents/upgrades/`**: the registry, `helpers.py`, chapter versions from raw
   documents, and their tests.
3. **`UpgradingEventStore`**, wired in `create_meeting_app`, with the hash test on akgentic's
   methods and the INFO log.
4. **The four kinds of change, as tests on the fixtures** (§6 Q1): a moved message class, a moved
   agent class, a removed state field and an added required field, each failing without its
   upgrade and passing with it, plus the prompt case from S1.
5. **The changelog test** (E7).
6. **Docs**: a section in `docs/server.md`, a row in `docs/README.md`, the rule in `CHANGELOG.md`'s
   introduction. Under *Unreleased*: *Added*: "teams from earlier versions are upgraded as they
   are read". No *Stored teams* entry: the mechanism changes nothing stored. Then `make
   release-minor` → 1.1.0.

## 6. Open questions

- **Q1: where do the four breaking changes live?** *Recommended:* in the tests, as classes in a
  test module standing in for "1.1.0" against real 1.0.0 fixtures. Then the demo's code doesn't get
  worse to prove a point, and the guard stays in `make check`. Plus, once, a throwaway branch that
  makes them in the real code and restores in Docker, for a demo run and maybe a slide. The
  alternative is to make them for real in 1.1.0, which is the most honest test and the worst demo.
- **Q2: compaction and stamps.** After E8's copy, the events are in the new shape but their stamps
  still say 1.0.0. E3 makes that harmless. Should the copy also add a stamp, say
  `started: "upgraded"`, so the log says when it was rewritten? Only matters once E8 is built.
- **Q3: copying akgentic's parsing.** About 25 lines per method, pinned by the hash test. The
  clean fix is a hook in akgentic, `YamlEventStore._upgrade(doc)` called before every
  `model_validate`, and the same for Postgres and Mongo. That is a framework change and belongs in
  the sdworx discussion; this design doesn't wait for it.
- **Q4: other stores.** Only the YAML store is in use here. A Postgres or Mongo store would need
  the same subclass; the upgrades themselves don't care where the dict came from.

## 7. Not doing

- **Changing akgentic.** Everything here sits in `meeting_agents` and `meeting_server`. Q3 is the
  one place a framework hook would be cleaner.
- **The team document (`team.yaml`).** Its shape is akgentic's, and akgentic converts it itself
  (`akgentic.team.migration`). Ours is only `MeetingTeamMetadata`; if that changes, a
  before-validator on it is enough.
- **Rewriting logs in place.** It is the riskiest of the sdworx strategies and nothing here needs
  it. E8 is the safe version, for later.
- **Upgrading the model's history beyond S4.** Old answers in the history stay as they were said.

## 8. Considered

- **Stand-ins at old class paths.** A two-line module that re-exports the moved class. It works
  for classes and needs no machinery, but it can't fix a missing field or an agent's state, and it
  stays in the code with no way to tell when it can go (E6).
- **Before-validators on our own classes** (`model_validator(mode="before")`). Good for a renamed
  field on one of our messages, and a fallback for `team.yaml` (§7). But they can't help with a
  moved class (the import fails before the class is found) or with akgentic's own classes. They
  also spread the history of changes over the code, and they don't know which version wrote the
  document.
- **An offline migration, as akgentic does.** Run once between stopping the old version and
  starting the new one, and rewrite the store. It is simple, but it has a downtime window and no
  way back. On-read keeps both versions able to read the same store, which fits a demo you restart
  often.
- **Not restoring old teams at all**: finish or cancel them before a release. That is honest for
  short bookings, and the right answer for a major. But it is no answer for the talk's question,
  *what does a team remember?*

## 9. Changelog

- 2026-12-06: Proposed, after checking the restore path in the installed packages and a real
  `events.yaml`. Two findings sharpen the versioning design's §1: an agent class that moved stops
  the *whole* team from restoring (rollback), not one event; and a restored agent keeps the
  prompt of its snapshot, whatever the card says now, because the dynamic system prompt reads
  `state.backstory` and the restore puts the old state back. Also found: akgentic's
  `store_copy` already makes compaction (E8) a one-liner once the upgrading store exists.
