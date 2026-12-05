# Design: the slides as HTML

> **Status:** proposed, 2026-11-05. The first step is built: the engine, the style, a title slide
> and an about slide. The rest of the deck waits for this design to be agreed.
> The story is in [`plan.md`](plan.md); this is only about how the slides are made.

## Why HTML

The talk switches between slides and a live demo eight or nine times. In Keynote every switch is a
window change; in HTML the planner can *be* a slide, in an iframe. The diagrams that build up -
the anatomy of an agent, the crew that grows, the actors and their messages - are natural in
SVG and CSS. And the deck lives next to the code it is about, so a renamed message type can be
found in the slides too.

What is given up: Keynote's transitions and editing by dragging. A slide is changed in text.

## Decisions

| Id | Decision | Why |
|---|---|---|
| S1 | **No framework**: one `index.html`, one `slides.css`, one `slides.js` (about a hundred lines) | keeps it simple and offline by construction; reveal.js does far more than this talk needs, and would be another thing to learn and vendor. Revisit if S8 turns out to be hard |
| S2 | **A fixed 1920 x 1080 canvas, scaled to the window** | a slide looks the same on the laptop and the projector; sizes are written in pixels of the canvas |
| S3 | **One `<section class="slide">` per slide**, in order, in `index.html` | the deck reads top to bottom as the talk does |
| S4 | **Steps**: an element with class `step` appears on the next key press, in document order | enough for build-up diagrams and lists; no other animation |
| S5 | **Keys**: → ↓ space PageDown forward; ← ↑ PageUp back; Home and End; `f` full screen. A presentation clicker sends PageDown and PageUp | |
| S6 | **The URL says where you are** (`#/3`), so a reload or a demo detour comes back to the same slide | |
| S7 | **Speaker notes** in an `<aside class="notes">` per slide; hidden on the slide | every slide has one |
| S8 | **Notes on the slide, not in a second window**: `n` or a quiet *notes* button at the bottom shows them in a panel over the slide, and they stay open or closed from slide to slide | decided 2026-11-06: the notes are a safety net, not something to read from; a presenter window is more than the talk needs. The button is faint (35 %) until hovered |
| S15 | **Fast mode**: `a` or a *fast* button beside *notes* - every slide appears whole, and → and ← move a whole slide | for a run-through, or when time runs short. As faint as the notes button; a dot (● fast) is the only sign it is on. Remembered in this browser (`localStorage`), so check it is off before the talk |
| S16 | **A slide switcher**: `o`, or a faint *slides* button - every slide as a preview; click, arrows and Enter, or a number | built 2026-11-09 ([`design_config_and_navigation.md`](design_config_and_navigation.md) §2) |
| S17 | **Still mode**: `s`, or a faint *still* button - every live slide shows a screenshot instead | the backup (plan T1) in the deck; remembered like fast mode, so check it is off |
| S14 | **A PDF export**, from the slide switcher: *presentation* (the slides before the extras), *presentation + extras*, or a range; *with notes* on A4 portrait, the notes under the slide, or without on A4 landscape | built 2026-11-26: copies of the slides with every step shown and a live slide as its still, then the browser's print dialog - choose *Save as PDF* and keep the default margins. The YAML viewer prints its first file (`printReady`), the repository slide its whole trace |
| S9 | **Served from `localhost`**, port 8500, with `make talk`; never opened as a file | the planner's login cookie is only sent to `localhost` - the same trap as `127.0.0.1` in `docs/demo.md` |
| S10 | **Demo slides are iframes** of the planner and the services, with a link to open the same page in a tab, and a recorded video as the fallback | to be proven by the next step: the login must work inside the frame, and no server may forbid framing |
| S11 | **No CDN, no web fonts**: the system font (San Francisco on the Mac that presents), images in `talk/slides/img/` | venue wifi cannot be trusted |
| S12 | **The style** - see below | |
| S13 | **Images from the old deck** (the balloons, the unconvinced man) are copied into `img/` as compressed JPEGs, only those used | the originals are 7-50 MB TIFFs |

## The style (S12)

Simple, and quiet enough that the demo is the loudest thing on screen.

- **An off-white canvas, near-black text, one accent colour**, from the Yuma brand guidelines
  (Frontify): the canvas is **Off white `#F8F5F5`**, softer than white on a projector; the accent is **Purple `#6434DA`** - readable as text on white, unlike Future
  Green - and panels are **Granular Grey `#F0ECE9`**. Both are CSS variables, `--accent` and
  `--panel`.
- **The title slide is the exception: dark**, as a nod to the DevPulse site, because it is on
  screen while people come in. Their background, cream text and orange; a terminal line
  (`$ devpulse talk --no 7`); a striped isometric cube in Yuma Purple, DevPulse orange and Yuma
  Earth; and the team's own messages streaming past it, slowly. The cube is drawn by
  `title.js`, not copied from their site. On dark, the accent is Yuma Pink `#EBA9FF`.
- **The Yuma logo** is the full black logo, `img/yuma-logo-black.svg`, on the about slide only.
  The guidelines ask for the black logo on a light background, and never in a secondary colour.
- **Fonts:** the system font for now. Yuma's body font is Inter, which can be added as local
  font files (S11); its headline font, BogueSlab Thin, is too thin for a projector, except perhaps
  on the title slide.
- **Big type.** A title is 112 px on the canvas, body text 48 px. Anything smaller than 32 px is
  not meant to be read from the back.
- **One idea per slide**, as in the playful deck: a title that says something, a single line that
  sticks, little else.
- **A thin footer** with the talk's title and the slide number, left out on the title slide.
- **Code** in the system monospace font, at 32 px or more, on a light grey panel; at most fifteen
  lines on a slide.
- **Diagrams** as inline SVG, drawn in the text colour and the accent - no other colours, so the
  accent always means *look here*.
- **Agents are named as in the code**, `@Coordinator`, in the monospace font.

## The first step (built)

| File | What is there |
|---|---|
| `talk/slides/index.html` | the deck: a title slide and an about slide |
| `talk/slides/slides.css` | the canvas, the style, the footer |
| `talk/slides/slides.js` | scaling, keys, steps, the URL |
| `Makefile`, target `talk` | serves `talk/slides` on <http://localhost:8500> |

The about slide uses the bio from the DevPulse page and the old deck, and the Yuma logo.

## The deck so far

| # | Slide |
|---|---|
| 1 | title (dark) |
| 2 | about me - the speaker as a comic character on the left, looking into the slide; name, role and logo on the right (`me-comic.jpg`, prompt in [`image_prompts.md`](image_prompts.md)); what I do and believe in is in the notes |
| 3 | the comic: a quick meeting, and what if I built a team for this? |
| 4 | what is an agent? - four definitions, then the one sentence |
| 5-9 | the anatomy of an agent |
| 10-13 | the first agent in code: an LLM, context, memory, a tool ([`design_agent_demo.md`](design_agent_demo.md)) |
| 14 | run it: steps 1-4 in a live terminal (ttyd, `make agent-demo`) |
| 15 | the sample: what it does (moved here 2026-11-07, so step 5 has its request) |
| 16-18 | step 5: one agent, three MCP servers; the code; run it (`make run-meeting`) |
| 19 | it worked, and it decided everything: a table - the time, the lunch, the bookings: what the agent did against what a real task needs (the organiser approves, says what to eat, every booking checked); its prompt said nobody can answer (rewritten 2026-11-25; the first version is in the extras) |
| 20-21 | one agent, every job (picture); split the work (picture) ([`image_prompts.md`](image_prompts.md)) |
| 22 | start with one agent, but... - the left list, then the right list, each at once (moved before the patterns 2026-11-25) |
| 23-24 | five patterns; put someone in charge (picture and the 17x / 4x dots) ([`design_team_patterns.md`](design_team_patterns.md)) |
| 25 | the sample: how it is built - the whole diagram at once (2026-11-25) |
| 26 | **five questions for every team** - who does what, how do they talk, what if a step fails, what do they remember, who may do what - one agent against a team; from here each slide carries its question's number in the corner ([`design_five_questions.md`](design_five_questions.md)) |
| 27 | 1 - akgentic, the framework under the sample: six tiles, each with where it shows up in the sample |
| 28-29 | 1 - a team is configuration; the cards to scroll through - the real catalog files ([`design_config_and_navigation.md`](design_config_and_navigation.md)) |
| 30-34 | 2 - how agents talk: chat or messages; a message is a type; the model answers in a type, too; one meeting in messages; what messages buy you ([`design_messages.md`](design_messages.md)) |
| 35 | 3 - what if a step fails halfway? the saga: a failure reports what is still booked, Cancel undoes it in reverse order; one agent against a team |
| 36 | the repository |
| 37-38 | live: the planner, the console |
| 39 | talk to the planner: `@Intake` |
| 40-41 | 4 - memory: one item and its fields; who sees what (the other two moved to the extras 2026-11-25) |
| 42-43 | 5 - guardrails: a check before the call; the twelve soups (code and a live run) |
| 44 | 5 - `@Guard` keeping the chat to meetings, as a flow: person, @Guard, @Intake's model, @Guard, person; the two "no" paths in red, then the restaurant example (2026-12-03; the text version is in the extras) |
| 45-46 | 5 - security: who is the agent, when it calls? (as the person, as itself, on behalf of - one short line each, 2026-11-25); in a team, rights travel with messages ([`design_security_slides.md`](design_security_slides.md)) |
| 47-48 | live again: the planner (with the guard refusing a restaurant), the console |
| 49 | the comic, closed: the last panel - the same office, the crew does it (`meeting-07-the-team-did-it.jpg`) |
| 50 | start with one agent - and the five questions; the link, thank you |
| 51 | **Extras** - a divider; what follows is kept for questions |
| 52 | when is a team worth it? - the old close (moved here 2026-11-24) |
| 53 | beyond the demo: four lessons (moved here 2026-11-25) |
| 54-55 | memory: from a sentence to a prompt; a memory has a life (moved here 2026-11-25) |
| 56 | it works, and it decided everything - the first version of slide 19 (moved here 2026-11-25) |
| 57 | now everybody has opinions (the first team slide, moved here 2026-11-07) |
| 58-60 | evals: is the team any good?; Pydantic Evals; and for the planner? (moved here 2026-11-07) |
| 61 | last year I drew a crew - the 2025 crew next to this year's team (moved here 2026-11-08: nobody in the room saw the 2025 deck) |
| 62 | when a team helps, and when it hurts (moved here 2026-11-18, replaced by *start with one agent, but...*) |
| 63 | split like services - the whole diagram at once (moved here 2026-12-03) |
| 64 | `@Guard` keeping the chat to meetings - the text version, with the typed questions (moved here 2026-12-03, replaced by the flow) |
| 65 | what did that meeting cost? one agent, the team, the chat team with @Guard - measured 2026-11-24 (moved here 2026-12-03) |
| 66 | 3 - a model call that never answers: an answer takes seconds, a stall never answers; the lookup that failed after 240 s (added 2026-12-05, [`design_timeouts.md`](../docs/design/design_timeouts.md)) |
| 67 | 3 - ask again: the request, not the assignment - the run with a stalled request and its retry; why a request is safe to repeat and an assignment is not (added 2026-12-05) |
| 68 | 3 - a retry, in the configuration: the fallback and the 60 s timeout, what they bought, and the test that typed the error's old name (added 2026-12-05) |
| 69 | 3 - one agent has one clock, a team has many: waits nest, nobody waits forever (every agent answers), a late answer is real, a clock per role; one agent against a team (added 2026-12-05; *waits nest* no longer names the terminal's 900 s, since the CLI was removed the same day) |
| 70 | 4 - a team outlives its code: what a team stores (StartMessage with each card, the model's history, a snapshot), a restore rebuilds from its own copy; one agent against a team across a deploy (added 2026-12-05, [`design_versioning.md`](../docs/design/design_versioning.md)) |
| 71 | 4 - four changes, four ways to break an old team: a class moved, a field removed, a field required, a prompt changed - what an old team gets, and what you see (added 2026-12-05) |
| 72 | 4 - write down which version did it: an event log with `TeamStarted` chapters; every start stamped, by the server and not an agent; patch, minor and major said about stored teams (added 2026-12-05) |

## The comic (slide 3)

Six panels drawn for the talk make one comic page: *could you organise a quick meeting?* -
calendar tetris - the room is *BOOKED* - *can we have lunch as well?* - *could we move it to
Friday?* - *what if I built a team for this?* The last panel's dream is the crew of the talk.

- Three across, two down, on a white page with ink borders and white gutters; one panel per key
  press, landing from slightly small and tilted into place, as if drawn.
- The originals are 1536 x 1024 PNGs of about 3 MB each; the slide uses 1200 px JPEGs of about
  400 KB, `img/meeting-01-quick-meeting.jpg` … `meeting-06-build-a-team.jpg`.
- It replaces the old deck's opening (*the dullest activity of the day*) as the hook for part 1.

## What is an agent? (slide 4)

Screenshots of how four big parties define an agent, each in a plain browser frame with its
domain, one per key press, and then the one short sentence on top of them.

| Who | Page | The definition, in short |
|---|---|---|
| Anthropic | *Building effective agents* (2024) | LLMs dynamically direct their own processes and tool usage |
| OpenAI | *New tools for building agents* (2025) | systems that independently accomplish tasks on behalf of users |
| Google Cloud | *What is an AI agent?* (updated 2026) | software systems that use AI to pursue goals and complete tasks for users |
| IBM | *What are AI agents?* | a system that autonomously performs tasks by designing workflows with available tools |
| Simon Willison | *"agent" may finally have a widely enough agreed upon definition* (September 2025) | **An LLM agent runs tools in a loop to achieve a goal.** |

- The last one is the answer: short, one sentence, and its author argues it is now widely agreed
  on - Anthropic, he notes, settled on *tools in a loop* too. Its three words are purple - **tools,
  loop, goal** - because they are what the anatomy slides that follow build up.
- The screenshots were taken on 2026-11-06 in the browser, with the text enlarged on the page
  before capturing so it is sharp enough for a projector, and sticky headers and cookie banners
  out of the way. OpenAI's sentence sits inside a paragraph, so it is highlighted. Nothing else
  on the pages was changed.
- Files: `img/def-anthropic.png`, `def-openai.png`, `def-google.png`, `def-ibm.png`,
  `def-willison.png`, 70-170 KB each.

## The anatomy of an agent (slides 5-10)

The six slides of the playful pptx, redrawn in this deck's style: the same playful titles and
takeaways, the same robot gaining one piece of gear per slide - clipboard, light bulb, tools,
backpack, shield - and the same diagram growing beside it. `anatomy.js` builds them from one list
of gear, so a word changes in one place.

- The gear is shown as **cards in two columns** (goal, tools, boundaries | LLM, context); the card
  a slide adds is white with a purple edge, the earlier ones are grey. A grid made every card in
  a row as tall as the tallest, and the fifth slide ran into its takeaway.
- The **team slide** shows *You - messages + routing* and the three robots as agents A, B and C,
  appearing one per key press.
- The robots are the pptx's images, made smaller (900 px high, transparent PNG, 640-780 KB each)
  in `img/robot-1.png` … `robot-5.png`. The team uses robots 3, 4 and 5, as the pptx does.
- Not taken over: the pptx's own palette (teal, rust, cream) and its *1 / 6* counter; the deck's
  footer counts instead.

## Introducing the sample (slides 21 and 22)

Two slides, after the agent anatomy and before the repository and the demo.

- **What it does** (*The sample: a meeting planner*): the request in one sentence, then four
  jobs, one per key press - agendas, places, lunch, and *you approve* (purple, because it is the
  point). Each job has a large icon - 📅 🏢 🥗 ✋. Generated pictures in the robots' style were
  considered and turned down (2026-11-06): the icons read well and keep the slide quiet.
- **How it is built**: built bottom-up. The three services are there from the start, each with
  two doors - *MCP · tools* on top for agents, *REST · OpenAPI* at the bottom for people and the
  web page. Then the three agents, each above its one service; `@Catering` beside
  `@FacilityManager`, joined to it, because a room and its lunch go together. Then
  `@Coordinator` across the first two columns, joined to the two it talks to, and `@Human` beside
  it. **A model is white with a purple edge and an *LLM* tag; code is dark and solid** - the one
  visual difference that carries the slide's point.
- The lines are drawn by the boxes' own `::before` and `::after`, so they appear with their box.

## The repository slide (slide 23)

Just before the demo: <https://go.jettro.dev/pulse>, which redirects to
`github.com/jettro/meeting-planner`. To make it more than a link, the crew *arranges* it the way it
arranges a meeting:

- a short trace plays on its own, one message every 0.9 s - the coordinator asks the facility
  manager for "somewhere they can clone it", catering offers lunch with it and is told *No.*;
- then an approval card waits: *@Coordinator asks @Human - show the repository to the room?*
  Nothing is shown before you approve;
- **→ is the approval** (the slide's one step): the card turns into the QR code and the link,
  *✓ approved by @Human*. The joke is the talk's own point - the human approves.

`repo.js` plays it when the slide is shown; `slides.js` now sends a `shown` event to a slide when
it becomes current, and says whether it arrived fully built (coming back from the demo), in which
case everything shows at once. The QR code is `img/qr-pulse.svg`, generated once with Python's
`qrcode` package (29 x 29, error correction M), so nothing is needed at the venue. `qr-linkedin.svg` (slide 2 and the close) and `qr-blog.svg` (the close) were made the same way on 2026-11-26, for go.jettro.dev/linkedin and go.jettro.dev/blog.

Other ideas, not built: the three robots holding up the QR code as a sign; `git clone` typed in a
terminal, letter by letter; the QR code assembling itself from the trace's characters.

## The second half (now slides 36-47, evals in the extras)

Built 2026-11-06 from `docs/conversation.md`, `docs/memory.md`, `docs/lessons.md`, the
guardrails design, the plan's parts 7 and 8, my evals post (*Evaluating Akgentic applications with
Pydantic Evals*, 16 September 2026) and my own memory notes (`docs/memory_blog.md`).

- **Memory, four slides**, each answering one question: what is kept and in which fields (27,
  with the textbook kinds - semantic, episodic, procedural - and that only semantic is kept); who
  sees what, which is also how agents share memory (28, a table of agents against scopes); how it
  gets from a sentence into a prompt (29, a write lane and a read lane); and its lifecycle (30,
  the seven steps from my notes, each marked as in the planner or not, or not on purpose).
- **Guardrails (41-43)**, rebuilt 2026-11-07 from what is on main (`design_guardrails.md` §14):
  where the check sits - between the model's tool call and the service, in `before_tool_execute`,
  the three rules; the live run of 6 November (*twelve soups* for two: refused, six ordered, the
  person told why) beside a shortened copy of the capability; and `@Guard`, built on
  2026-11-19 on a language model: the message before @Intake's model, the answer before the
  person, and the restaurant example refused; a decision model later is one card. The twelve soups can be shown in demo 2.
- **Demo 2 (32-33)** are copies of 24-25; each is its own frame, so the planner is loaded twice.
- **Evals (34-36)**: the post's point (check the route and the evidence, not only the answer), its
  one snippet, and what the planner would check - not built yet. The *8 of 8 ... 7 failed* figure
  is from the RAG4j report in the post. The post was read only in part (the page was cut off), so
  the speaker notes keep to what was read verbatim.

## The iframe spike (S10) - it works

A demo slide (`<section class="slide demo" data-src=… data-zoom=…>`) puts the planner in a frame
under a thin dark bar: *live*, the address, and *open in a tab*. Tried on 2026-11-05 against
`make up`, the slides on `localhost:8500`:

- **Framing is allowed.** Neither the planner's nginx nor the server sends `X-Frame-Options` or a
  CSP `frame-ancestors`.
- **The login works inside the frame.** The cookie is `SameSite=Lax`, and `localhost:8500`,
  `:8300` and `:8200` are the same *site* - a port does not make a site - so the cookie is sent.
  Logging in, the Platform tab and the Meetings tab all worked in the frame.
- **The demo keeps its state.** The frame loads the first time its slide is shown and stays; going
  back a slide and forward again shows the same page.
- **The keys.** Once the planner is clicked, it keeps the keys, and the deck cannot listen inside
  a frame from another origin. So the bar has **‹ and › buttons**, and any click on the bar
  gives the keys back to the slides. A clicker is caught the same way: after working in the
  planner, click the bar first. Found in the first try-out, where the arrows seemed dead.
- **No caching.** `make talk` runs `talk/serve.py`, which sends `Cache-Control: no-store`;
  Python's plain server let the browser keep an old `slides.js` after an edit.
- **Bigger on the projector.** `data-zoom="1.25"` renders the page at 1536 px wide and scales
  it up to the canvas.

**The akgentic console** (slide 4, `localhost:8400`) works in a frame the same way: no framing
headers, and it shares the planner's session, so it opens logged in. Opening a team shows a
*Request failed: Not Found - Team not found* toast, in a plain tab as well: the console asks for
the `memory-shared` workspace's tree, and the server refuses shared paths on purpose
(`docs/memory.md`). Harmless, but it shows on the projector - close it, or open a team before
the talk.

Not yet tried: the trace's live socket while a team is running, and the two questions answered
in the frame. Both use the same cookie, so they are expected to work; the next demo run will
show.

## Next steps

1. Agree on this design and the style. Decide on Inter.
2. Run one whole meeting inside the demo slide, with the trace live.
3. One build-up diagram (the anatomy of an agent) to settle how diagrams are drawn.
4. Then the deck, part by part, as in [`plan.md`](plan.md).

## Open questions

1. Inter as local font files, or the system font?
2. A photo on the about slide, or none?
3. The DevPulse page says *Principle Consultant*; the about slide says *Principal Consultant*.
   Which is right?
