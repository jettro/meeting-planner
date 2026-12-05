# A model call that never answers — design

> **Status:** built, 2026-12-05, and verified against the real API: with the shipped cards, a
> stalled `@Intake` request was answered after 69.6 s (60 s of waiting, then the retry). Both
> spikes hold (§6.1, §6.2). §7's questions were settled on their recommendations. What building
> it taught us is in §9.
>
> **Still open:** the `@Guard` false positive S2 found (§6.2), which belongs to the guardrails
> design, and how the console draws `failed_attempts`.
>
> **Revisits:** `design_akgents.md` §7.6 ("A timeout is a design decision, not an accident",
> 2026-10-26). The rule there, *raise the ceiling rather than retry*, stays right for an
> assignment. This document argues it was never needed for a single model request.
>
> *A design records what was decided and why, at the time; it is not kept current.*

One OpenAI request from `@Scheduler` hung for four minutes, and you watched a spinner the whole
time. Then the conversation told you the people lookup had "got stuck on a time-out". Nothing was
wrong with what was asked. The request just never came back, and nothing here asks twice.

The fix is small: **retry the model request, not the assignment, and stop waiting so long before
doing it.** Both are card settings that akgentic already has. The only code is a better failure message
(T6, after S1).

---

## 1. What happened

Team `efeece3d…`, 2026-12-05, server in compose, akgentic upgraded to the newest modules
the same afternoon (agent 1.8.2, tool 1.13.0, infra 1.18.1; llm unchanged at 2.5.2).

| time (UTC) | what |
|---|---|
| 14:51:27 | `@Intake` sends `FindPeopleAssignment(["Sven", "Kees", "Sanne", "Lotte"])` to `@Scheduler` |
| 14:51:28 | `meeting_list_people` over MCP, 200 in about one second, 11 people |
| 14:51:29 | `@Scheduler` sends the tool result to OpenAI. **No response.** |
| 14:55:29 | `assignment failed: Request timed out.`, exactly the card's 240 s |
| 14:55:33 | `@Intake`: "Het opzoeken van Sven, Kees, Sanne en Lotte is vastgelopen door een time-out." |

## 2. What it was not

**Not the unknown name.** "Kees" is nobody in the meeting service, and that was the first
suspect. I timed the Scheduler's matching step on its own: same prompt, same model, same 11 people,
same `MatchedPeople` output, three runs per case.

| names asked | time | answer |
|---|---|---|
| Sven, Sanne, Lotte | 3.5–4.7 s | all three |
| Sven, **Kees**, Sanne, Lotte | 3.7–4.0 s | Kees → nobody; the rest found |
| **Svan, Marike, Lote** | 4.0–4.7 s | Sven, Marieke, Lotte |

An unknown name costs nothing extra, and a misspelt one is matched. Not knowing someone's exact
name is already handled: the model matches loosely, and `@Intake` asks about a name that matches
nobody or several people ([intake.py](../../agents/src/meeting_agents/intake.py), `receiveMsg_PeopleFound`).

**Not the upgrade.** The request path to OpenAI is akgentic-llm and pydantic-ai, and the upgrade
didn't change either version. The MCP calls, which it did change, answered.

**Not a slow model.** §3 shows what normal looks like.

## 3. The numbers

Every model response in the server's event store (15 teams, 334 responses), measured from
the provider's `created_at` (`provider_details.timestamp`, whole seconds) to the response's
arrival:

| agent | n | median | p95 | max |
|---|---|---|---|---|
| `@Scheduler` | 94 | 2.2 s | 3.6 s | 13.9 s |
| `@FacilityManager` | 80 | 2.2 s | 3.7 s | 5.1 s |
| `@Intake` | 64 | 2.5 s | 4.4 s | 6.3 s |
| `@Guard` | 49 | 1.9 s | 2.7 s | 4.8 s |
| `@Catering` | 47 | 2.3 s | 3.2 s | 6.2 s |

A request that hung left no response, so it isn't in this table. That is the point: there are two
populations. Requests that answer take **seconds**. Requests that don't answer don't answer at all.
A 240 s budget doesn't help the first group and only makes the second group's wait longer.

§7.6 raised the limit because "a reasoning model with nine tools exceeds 120s often enough to
matter". None of the 334 requests needed even 15 s. In hindsight, the slow calls of 2026-10-26
were probably this same stall, which no ceiling fixes. I can't prove that now: those events are gone.

## 4. What the framework does

Verified against the installed packages: akgentic-llm 2.5.2, pydantic-ai-slim 2.58.0.

- **The timeout is per request, per card.** `runtime_cfg.http_client_config.timeout` (default
  120 s) becomes the total timeout of the agent's HTTP client (`providers.create_http_client`).
  A run makes several requests. Each one gets the full budget.
- **A timeout is never retried.** `_is_retryable_http_error` retries 429, 5xx and four
  network errors, and says outright "Does NOT retry on … timeouts". The SDK's own retries are
  off (`provider.client.max_retries = 0`), so the transport is the only retry layer.
- **A fallback chain does catch a timeout.** `ModelConfig.fallback_models` wraps the model in
  pydantic-ai's `FallbackModel`, with `fallback_on` left at its default `(ModelAPIError,)`.
  openai's `APITimeoutError` is an `APIConnectionError`, which pydantic-ai turns into
  `ModelAPIError` (`models/openai.py`). So after a timeout, the next model in the chain gets
  the same request.
- **The fallback retries the request, not the run.** `FallbackModel.request(messages, …)`
  is handed the whole history, tool results included, and tries each model on *that request*.
  The run carries on from where it was, and nothing that already happened is repeated.
- **The chain may repeat the primary.** The validators require a flat chain and the same
  native-output support as the primary. The same provider and model passes both.
- **The fallback shares the client, and with it the timeout.** `create_model` builds every
  entry on one `http_client`. A fallback after a timeout therefore costs one full timeout first.
- **There is no per-run timeout.** pydantic-ai would honour `ModelSettings(timeout=…)` per run.
  But `BaseAgent.act()` → `ReactAgent.run_sync(prompt, deps, output_type)` passes no settings, so
  a lookup can't have a shorter limit than a booking on the same agent.
- **A failed attempt is recorded.** `ModelResponse.failed_attempts` lists what the chain tried
  before the answer, so the event store and the console can show a retry.

**Why retrying a request is safe when retrying an assignment isn't.** §7.6 gave this
reason not to retry: "a timed-out booking may still have happened". That's true of an
*assignment*: `act()` runs a loop of requests and tool calls, and if you run it again, it books
again. A *model request* has no side effects. Our tools are client-side (`MCPToolset`, from
`akgentic/tool/mcp/mcp.py`), so the model only *asks* for `meeting_book_meeting`, and we make the
call after its answer arrives. A request that never answered has asked for nothing. Repeating it
can produce a different answer, but it can't double-book anything.

## 5. Decisions

| # | Decision | Why |
|---|---|---|
| T1 | **Retry the model request, once, through `fallback_models: [the same model]`** on `default_model` | §4: per request, inside the run, no side effects. Card only. Every agent on `default_model` gets it: Scheduler, FacilityManager, Catering, Intake, Keeper |
| T2 | **Lower the per-request timeout from 240 s to 60 s** on all five cards | Four times the slowest answer we've ever seen (13.9 s). Worst case for one request becomes 2 × 60 s, half of today's single 240 s |
| T3 | **Never retry an assignment** | §7.6 stands. `attempt()` still reports `AssignmentFailed` once the chain gives up |
| T4 | **Pin the budget chain to the cards, not to a constant** | `test_the_reply_timeout_outlasts_three_slow_specialists` hard-codes `240.0`. It should read each card's timeout, multiply by the chain length (1 + fallbacks) and keep the CLI's 900 s above three of those |
| T5 | **`@Guard` is left alone** | It has its own `guard_model`, is asked with a 30 s `proxy_ask`, and a timeout there already means "skipped, and says so" (GR3). A retry would only make the person wait longer for a check that is allowed to skip |
| T6 | **The failure message names the cause and the remedy** | After two timeouts, `@Intake` says the service did not answer and that you can simply ask again. Today it says "vastgelopen", which sounds as if something is broken. *(Amended after S1, §6.1.)* With a chain, the failure arrives as `FallbackExceptionGroup: All models from FallbackModel failed (2 sub-exceptions)`, so "timed out" is no longer in the reason at all. `SpecialistAgent.attempt()` unwraps the group into one line, "the model did not answer (timed out twice)", before it sends `AssignmentFailed` |

What this buys, for the incident in §1: the stalled request is abandoned after 60 s and the same
request is sent again. In the normal case that one answers in a few seconds, and the lookup
finishes about a minute late instead of failing after four.

## 6. Spikes, before building

- **S1: does the fallback really fire on a timeout and finish the run?** Run 2026-12-05;
  holds. See §6.1.
- **S2: what do the trace and the console show for a fallback, and does a team still restore
  after one?** Run 2026-12-05; holds. See §6.2.

### 6.1 S1 — run 2026-12-05

Throwaway code in the session's scratchpad. A proxy sits in front of the real OpenAI API
(`OPENAI_BASE_URL`, which the SDK reads because akgentic builds `OpenAIProvider` without a
`base_url`). It forwards every request except the ones it's told to stall, which it holds until
the client gives up. akgentic's own `ReactAgent` drives the run, so the HTTP client, the retry
transport, the `max_retries = 0` SDK client and the `FallbackModel` wrapping are all the real ones.
The prompt is the Scheduler's, the tool is a counted `meeting_list_people`, the output is
`MatchedPeople`, the names are Sven, Kees and Lote, and the timeout is 8 s so nobody waits a minute.
Request #1 asks for the tool. Request #2 carries the tool result, and that's the one that stalls,
as on 2026-12-05.

| scenario | stalled | outcome | time | tool ran |
|---|---|---|---|---|
| A: chain of two | #2 | **finished**: Sven, Kees → nobody, Lote → Lotte. #3 answered in 2.6 s | 13.1 s | once |
| B: no chain (today) | #2 | `ModelAPIError: Request timed out.`, the production error word for word | 9.5 s | once |
| C: chain of two | #2, #3 | `FallbackExceptionGroup: All models from FallbackModel failed (2 sub-exceptions)`, each a `ModelAPIError: Request timed out.` | 17.1 s | once |

What it settles:
- **The fallback fires on a timeout, after exactly the timeout.** In A, the failed attempt is
  recorded on the answer as `ModelRequestAttempt(outcome='error', error='ModelAPIError: Request
  timed out.', duration=8.0s)`.
- **It retries the request, not the run.** The tool ran once in every scenario. Request #3 carried
  #1's tool call and its result, and the run went on from there. This is the claim in §4 that makes
  T1 safe, and it was the one I had only read.
- **The worst case is the chain length times the timeout.** C took 1 s + 8 s + 8 s. With T2,
  that's two minutes.
- **New: a chain changes the failure's shape.** Once every entry fails, the run raises a
  `FallbackExceptionGroup`, not the `ModelAPIError`. `attempt()` turns `f"{type}: {exc}"` into the
  reason, so the word "timed out" would disappear from what `@Intake` hears. T6 is amended to unwrap
  it.

### 6.2 S2 — run 2026-12-05

Throwaway code in the session's scratchpad. The real server ran in-process (`create_meeting_app`,
as the server tests do it), on a copy of the catalog with T1 applied to `default_model` and an
8 s timeout on `@Intake`. The same proxy sat in front of OpenAI and stalled the first request that
carried `@Intake`'s prompt. I made a chat team over HTTP, sent one message, then stopped the team,
restored it and sent a second, and read `/teams/{id}/events` (what the GUI and the console read)
and the YAML event store.

| step | outcome |
|---|---|
| "Ik wil een overleg plannen met als titel 'Kleurenoverleg'…" | answered after 14.4 s: the guard check (1.5 s), the stall (8 s), the retry (2.3 s), the guard check on the answer |
| `/stop`, then `/restore` | 204, then 200 |
| "Het overleg wordt op dinsdag. Vat kort samen…" | 6.9 s: "Ik weet dat het overleg 'Kleurenoverleg' heet en op dinsdag moet plaatsvinden…" |

What it settles:
- **The retry is in the trace.** The answer's `ModelResponse` carries `failed_attempts`, in
  `/events` as JSON and in `events.yaml` as YAML: `outcome: error`, `error: 'ModelAPIError:
  Request timed out.'`, `duration: PT8.011448S`. The duration is written as ISO 8601 and read
  back on restore. Nothing needed registering.
- **The model name stays the model's.** `model_name: gpt-6-luna`, not the `FallbackModel`'s
  name, so per-model cost and the console's model column are unchanged. The stalled attempt
  has `usage: null`. It cost nothing.
- **A team restores with a response carrying `failed_attempts` in its history,** and goes on
  with the conversation intact: the second answer knew the title from before the stop.
- **`_restore_active_model()` isn't involved.** It only replays a model chosen through
  `ModelTool` (`ToolState.active_model`), which no card here has, and the roster key is
  `provider:model` (`model_roster_key`), whatever the chain.
- **Not checked:** how the console *draws* `failed_attempts`. The field is there. Whether the
  Angular console shows it, ignores it or chokes on it needs a run against the compose stack.

**Found on the way, not about timeouts:** `@Guard` refused "Wat was de titel van mijn overleg
ook alweer?" ("I can only help arrange a meeting…"), with and without a restore. It's a fair
question in the middle of planning. This belongs in `design_guardrails.md` and `make guard-eval`,
as a case that should pass.

## 7. Open questions

**Q1: is 60 s right?** Recommendation: **60 s.** 30 s would still be twice the slowest answer,
but `@FacilityManager` with memory and nine tools is the likeliest to grow, and the gain from 60 to
30 is small next to the gain from 240 to 60.

**Q2: the same model, or a different one as the fallback?** Recommendation: **the same.** A
stall looks like a one-off at the provider, not a model problem. Another model changes
behaviour mid-run (prompts are tuned to `gpt-6-luna`), and another provider needs another key in
`.env`. Use a second entry for a real outage, later, if one happens.

**Q3: should you see that it's taking longer?** For a minute or more the GUI shows only a spinner.
`@Intake` could say "still looking…" after, say, 20 s. Recommendation: **not now.** With T1 and
T2 the wait drops from four minutes to at most two, and usually much less. A progress message
needs a timer in an actor that has none, which is a design of its own.

**Q4: does `meeting-planner-chat` get the same treatment?** Yes. `@Intake` refers to
`meeting-planner.default_model`, so T1 reaches it with no extra change, and T2 means editing
`intake.yaml` and `keeper.yaml` as well.

## 8. Not doing

- **Retrying `act()` in `SpecialistAgent.attempt()`.** That's the assignment-level retry
  that §7.6 rightly refused.
- **A per-assignment timeout** (short for a lookup, long for a booking). akgentic has no seam for
  it (§4), and §3 shows a booking doesn't need a long one either.
- **Making the people lookup deterministic.** It would be faster, but §2 shows the LLM matching
  is about 4 s and handles typos, which is exactly what you want when you don't know the exact
  names.

## 9. What building it taught us

- **Three tests pinned the rule this design replaces.** `test_specialists_allow_a_slow_model_call`
  asked for at least 240 s, `test_intake_allows_a_slow_model_call` asked for exactly 240 s, and
  the CLI's budget test hard-coded 240. They were rewritten to the new rule. The budget test now
  reads each card's timeout × (1 + its fallbacks), so it follows the cards from now on.
- **The terminal's timeout hint had been dead for weeks.** `report_failed` looked for "Timeout"
  in the reason. The reason had said `ModelAPIError: Request timed out.` since pydantic-ai renamed
  its error, and the test fed in the old name, `ModelTimeoutError`. T6's `failures.py` composes
  the reason once, with a fixed phrase (`MODEL_TIMEOUT`) that both the terminal and `@Intake`
  match, and its tests raise the real pydantic-ai exceptions.
- **The failure message is two parts.** `failure_reason()` gives the fact ("the model did not
  answer in time (it timed out twice)"). `@Intake` adds the remedy, only for a lookup, which is the
  only failure it receives: "Nothing was looked up or booked… they can simply ask again".
  Specialists don't add it, because a booking assignment can fail *after* a booking. The saga's
  outstanding steps say that.

## 10. Changelog

- 2026-12-05: Proposed after a four-minute stall in a live conversation. The unknown name was
  ruled out by experiment (§2), the latency measured from the event store (§3), and the framework
  read for timeout, retry and fallback behaviour (§4).
- 2026-12-05: Agreed. S1 run against the real API through a stalling proxy: the fallback rescues
  a stalled request mid-run, with the tool executed once. A chain that fails entirely raises a
  `FallbackExceptionGroup`, so T6 now unwraps it in `attempt()`.
- 2026-12-05: S2 run on the real server in-process: the retry is visible in `/events` and the
  event store, the model name is unchanged, and a team restores and carries on after one. The
  console's rendering is unchecked. A `@Guard` false positive is noted for the guardrails design.
- 2026-12-05: Built. T1 in `default_model.yaml`; T2 on the five cards; T6 in `failures.py`, used
  by `SpecialistAgent.attempt()` and `release()`, `@Intake`'s lookup failure and the terminal;
  T4 and T5 pinned in tests. Verified with a stall against the shipped cards: answered after
  69.6 s. 543 tests.
