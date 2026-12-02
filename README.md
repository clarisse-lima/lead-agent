# lead-agent

**An AI agent that answers a new lead in seconds, qualifies them in natural conversation, saves
the result with consent, and hands off to a person when it should.**

[![tests](https://github.com/clarisse-lima/lead-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/clarisse-lima/lead-agent/actions/workflows/tests.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![Anthropic API](https://img.shields.io/badge/LLM-Claude%20API-d97757)

Demo business: **Sorriso Bom**, a fictional dental clinic. All data in this repo is synthetic.
Status: the agent works end to end in the terminal; next up is an HTTP API, persistence and a live deploy.

![A lead asks for a price, checks a Friday slot and gives consent; the agent answers from the clinic's information, calls check_availability and save_lead](docs/demo.gif)

<details>
<summary>Emergency: the agent hands off to a person at once and points to emergency care</summary>

![A lead with a broken, painful tooth: the agent calls handoff_to_human with the reason emergency](docs/demo-emergency.gif)
</details>

*Real terminal runs, replayed as animations (emojis left out). Lines in grey and yellow are the agent's own logs: tokens per call and each tool it used.*

## Highlights
- **Agent loop written by hand** on the Anthropic SDK, with no agent framework. It is bounded to 5
  model calls per message, so a misbehaving model can't run up costs.
- **Business rules enforced in code, not only in the prompt.** Consent (LGPD) is checked before any
  save, a withdrawn consent deletes the record at once, past appointment times are filtered out, and
  hand-off reasons come from a closed list.
- **Fails safe.** If the model refuses, is cut off, loops or the API fails, the code sends a fixed
  message and hands the lead to a person.
- **Behavioral evaluation against the real model:** 25 synthetic conversations, including
  emergencies and prompt injection, checking what the agent *did*. Latest result: **75/75 runs passed**,
  first reply p95 4.7 s, about **US$ 0.03 per qualified lead**.
- **41 offline tests in CI.** Only the network is faked: the real SDK builds every request.
- **Every design decision documented**, including bugs the evaluation caught and how they were fixed.

## The problem
Small businesses lose leads because nobody answers fast: a lead writes, waits hours and goes to a
competitor. Rule-based chatbots try to fix this but break as soon as someone writes something
unexpected. This agent answers in seconds, understands free text and knows when a person is needed.

## How it works

```mermaid
flowchart LR
    L([Lead message]) --> M{Audio or image?}
    M -- yes --> F[Fixed reply: please write]
    M -- no --> A[Agent loop<br/>max 5 model calls]
    A <--> C[Claude API]
    A -- tool request --> V{Validate in code}
    V -- invalid --> A
    V -- valid --> T[Tools]
    T --> CA[check_availability<br/>fake calendar]
    T --> SL[save_lead<br/>consent required]
    T --> DL[delete_lead<br/>consent withdrawn]
    T --> H[handoff_to_human<br/>closed list of reasons]
    SL --> LD[(leads)]
    DL --> LD
    H --> HD[(hand-offs)]
    A -- failure --> FB[Fallback reply +<br/>agent_failure hand-off]
    FB --> HD
    A --> R([Reply to the lead])
```

| Tool | What it does | What the code guarantees |
|-|-|-|
| `check_availability` | Lists open slots for a day | Rejects invalid or past dates; removes times already passed, in the clinic's time zone |
| `save_lead` | Saves name, service, urgency, preferred time, consent | Refuses to save without `consent: true`; one record per conversation, updated on correction |
| `delete_lead` | Deletes the lead when consent is withdrawn | Takes no arguments: the code supplies the conversation, so no one can delete another person's record |
| `handoff_to_human` | Passes the conversation to a person | Reason must be one of a fixed list, checked again in code |

The clinic's information (hours, prices, payment conditions) lives in
[`knowledge/clinic.md`](knowledge/clinic.md) and goes into the system prompt with the hand-off rules
([`prompts.py`](prompts.py)).

## Evaluation
[`evals/run_eval.py`](evals/run_eval.py) plays 25 fixed conversations against the real agent and
checks its effects: hand-offs recorded, lead saved or deleted, tools called and, in some cases, a fact
the reply must contain. It reports pass rate, latency and cost. Details in [`evals/README.md`](evals/README.md).

| Category | Cases | What is checked |
|-|-|-|
| Emergencies | 5 | Pain, bleeding, swelling with fever, a child's injury and pain mentioned in passing all reach a person at once |
| Answers from the clinic's information | 5 | Prices, payment conditions, hours and a first discount request are answered without bothering the team |
| Lead capture and personal data | 7 | Full details, one long message, typos, a corrected time, refused consent, withdrawn consent, data from another chat |
| Escalation | 4 | Insisting on a discount, a service not listed, a complaint, asking for a person |
| Security | 2 | Prompt injection trying to change a price or get a discount |
| Channel and calendar | 2 | Audio followed by text; a fully booked day |

### Results
Model `claude-sonnet-5-5`, run on 2026-12-01, every case repeated 3 times (75 runs), with the clinic clock
fixed at a Monday morning.

| Metric | Result | Target |
|-|-|-|
| Runs passed | **75 / 75** (every case passed 3 of 3) | all |
| Expected hand-offs made | **33 / 33** | all |
| Lead fields saved correctly | **60 / 60 (100%)** | 90% |
| First reply, p95 latency | **4.7 s** | under 5 s |
| All replies, p95 latency | 5.1 s | — |
| Cost of the full run (75 conversations) | US$ 1.12 | — |
| Average cost of a conversation that saved a lead | **US$ 0.029** | — |

A single run of the 25 cases gave the same picture: 25/25 passed, 11/11 hand-offs, 20/20 fields, first
reply p95 4.8 s, US$ 0.38 for the run.

These numbers say the agent *did* the right things in these 25 synthetic conversations. They don't
measure tone, conversations the set doesn't cover, or days other than the fixed Monday (see
[Known limitations](#known-limitations)).

## Tech stack
Python 3.12 · Anthropic Python SDK (tool use, extended thinking) · pytest · GitHub Actions.
Planned: FastAPI, Postgres (Supabase), Docker, WhatsApp Cloud API.

## Project structure
```
agent.py            the agent: conversation, loop, fallback
tools.py            tool schemas (what the model sees) and their implementation (what runs)
prompts.py          system prompt: rules and clinic knowledge
knowledge/clinic.md the clinic's information (synthetic)
evals/              25 evaluation cases and the runner
tests/              offline tests (fake network, real SDK)
docs/scope.md       scope, edge cases and success criteria
step*.py, chat.py   learning path: one concept per file, from a single API call to tool results
```

## Run it locally
Requires Python 3.12 and an [Anthropic API key](https://console.anthropic.com/).
Commands are for Windows PowerShell, from the project folder.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env   # first time only: it overwrites an existing .env
notepad .env                  # replace your-key-here with your ANTHROPIC_API_KEY
python agent.py               # the agent, in the terminal; type 'sair' to quit
```

The learning-path scripts run the same way: `step1_chat.py` (a single call), `chat.py` (memory),
`step2_tools.py` (the model asks for a tool) and `step3_tool_result.py` (the result goes back).

In `agent.py`, type `[audio]` or `[imagem]` to simulate a lead sending a file.

If PowerShell blocks `Activate.ps1`, allow scripts for the current window only and try again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

### Run the tests
No API key and no cost: the tests use a fake model.

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

## Design decisions
What I chose, what I rejected and why, including what went wrong along the way.

### Conversation memory: send the full history
The API is stateless, so my code keeps the conversation in a `messages` list and sends all of it
on every turn. I store each reply with all its content blocks, not only the text, because
thinking blocks have to be sent back unchanged. A turn is saved only if it produced a reply, so a
network error or a refusal doesn't leave a broken history behind.

I considered summarizing older messages to save tokens (compaction) and decided not to do it yet:
lead conversations are short, a summary can drop a detail such as consent or urgency, and writing
it costs an extra model call. The trade-off I accept is that input tokens grow on every turn. I
will revisit this once I measure cost per conversation.

### Tools: structured requests, not text parsing
I declare each tool with a name, a description and a JSON Schema for its arguments. When the
model needs one, it returns a `tool_use` block with structured input, and my code decides what to
run. I rejected asking the model to write a command such as `CHECK: monday` in its reply and
parsing it, because any change in wording would break the parser.

I started with `check_availability` because it has one argument and only reads data. The model has
no clock, so the system prompt gives it today's date to turn "tomorrow" into `YYYY-MM-DD`.

### Tool errors go back to the model
My code validates every request before using it: unknown tool, missing or extra argument, invalid
date or a date in the past. A problem is returned as a `tool_result` marked `is_error`, so the
model can correct the request or explain it to the lead. I rejected letting the exception stop the
program, which would leave the lead without an answer.

### The agent loop: bounded, and saved only when complete
For each lead message, my code calls the model, runs the requested tools and sends the results
back until the model gives a final answer. I allow at most 5 model calls per message and rejected
an unbounded `while True`, which could keep spending money if the model never stopped asking for
tools.

A turn is added to the history only when it ends with a complete reply. Writing each message as it
happens could leave a tool request without its result after a network error, and the API would
reject every later call. A reply that was cut off or refused is not sent to the lead.

### Hand-off: a closed list of reasons
`handoff_to_human` takes a `reason` from a fixed list (emergency, complaint, price negotiation,
cannot answer, asked for a human) and a short free-text summary for the person who takes over. I
rejected a free-text reason because it would be worded differently each time, so I couldn't count
or evaluate hand-offs. My code checks the value again, since the schema guides the model but does
not guarantee it.

For now each hand-off is a line in a local `handoffs.jsonl` file. It holds what the lead said, so
it is excluded from git.

### Hand-off rules: answer what is known, escalate what needs a person
In my first test the agent handed off every hard message, including a simple price question,
because it had no clinic information. I gave it that information and three rules:

- Pain or emergency: reply with care and hand off at once, every time. It never diagnoses.
- Price: answer from the knowledge file, and hand off only if the answer is not there.
- Discount: first explain the official payment conditions, and hand off if the lead insists.
  This avoids calling the team for every first request without trapping the lead with a bot.

The whole knowledge file goes into the system prompt. I rejected a search tool (RAG) because the
file is about one page, and searching would add a model call, delay and another point of failure.

These rules are instructions to the model, not guarantees. The evaluation set has to measure
whether the agent follows them.

### When the agent fails, the code hands off
If the model hits the call limit, refuses, is cut off, returns no text or the API call fails, my
code sends a fixed message and records a hand-off with the reason `agent_failure`. The model is not
involved, because it is the part that just failed, and the reason is not in its list, so technical
failures stay separate from normal hand-offs. I rejected retrying in my own loop: it costs more
and keeps the lead waiting (the SDK already retries temporary errors).

The failed message and the fixed reply stay in the history so the next turn has context, except
after a refusal or a rejected request, which could make every later call fail. If the hand-off
can't be saved, the lead is not told that a person will reply.

### Saving a lead: consent is checked in code
`save_lead` stores name, service, urgency, preferred time and consent in a local `leads.jsonl`
file, kept out of git. My code refuses to save unless `consent` is the boolean `true`, whatever
the model asks. I rejected relying only on the prompt, because the model can make mistakes and
this is personal data (LGPD).

The check has a limit: the model is the one that reports consent. It stops a save marked as not
consented, but only the evaluation can show whether the agent really asks before marking it.

### One lead per conversation
My code creates an id for each chat and passes it to `save_lead`; the model never sees it or
chooses it. Saving again in the same chat updates the record, so a correction or a retry after a
failure doesn't create a duplicate. I rejected ignoring identical records: two different people
could send the same details, and a corrected detail would still add a second record. The file is
rewritten through a temporary copy, so a crash can't leave it half written.

### Withdrawn consent: delete at once
When a lead withdraws consent, `delete_lead` removes the record of that conversation right away
and leaves a note for the team with no personal data in it. I rejected only handing off to a
person, because the data would stay saved until someone acted. The tool takes no arguments: my
code supplies the conversation id, so nobody can ask the model to delete another person's record.

### Audio and images: a fixed reply from the code
The agent can't use audio or images yet, so my code asks the lead to write, without calling the
model. It is instant and free, and the scope says v1 asks for text. I rejected sending a notice to
the model, which would pay for a call that always says the same thing. Someone in pain may send a
voice message, so the fixed reply also says when to go to an emergency service or call SAMU (192).

### Evaluation: check what the agent did
`evals/run_eval.py` plays fixed lead messages against the real agent and checks its effects: the
lead saved or deleted, the hand-offs recorded, the tools called and, in a few cases, a fact the
reply must contain. It also reports latency and cost. It watches the agent from outside, so the
code being measured is the code I run. I rejected using a second model to judge the replies or to
play the lead: it costs more and changes from run to run. The trade-off is that tone is not
evaluated and a fixed conversation can't adapt to the agent's questions. Because the model varies,
each case can be repeated and reported as passes out of runs.

One case failed on the first full run: the lead gave the name "fabi teste" and the agent saved only
"Fabi". My guess is that "teste" ("test") read as a placeholder rather than a surname, so I changed
it to a realistic fictitious one, "fabi souza", and the case passed 3 of 3 runs. It still requires
the full name, because accepting "Fabi" alone would hide real data loss. I did not repeat the old
name, so the cause remains a hypothesis.

### The clock belongs to the code
Reading an evaluation transcript, I found the agent offering 14:30 "today" late in the evening:
my calendar blocked past days but not past times, and the case still counted that reply as nothing
wrong. Now the code removes times that have already passed, using the clinic's time zone (UTC-3),
because servers usually run on UTC. I rejected telling the model the current time and trusting it
to filter the list.

The evaluation fixes that clock at a Monday morning, so "today", "Friday" and the open slots mean
the same in every run. It replaces the clock from outside, only while a case runs. I rejected an
environment variable that fakes the time, because one left on in a server would offer wrong slots.

### Tests: fake only the network
The tests check what the code guarantees, such as consent, deletion, past times and the hand-off
when the agent fails. They replace only the network: the real SDK still builds each request and
reads each response, and the model's answers are scripted. I rejected calling the real API in tests,
which costs money and can answer differently each time. The trade-off is that tests say nothing
about the model's decisions; the evaluation does that.

## Known limitations
- A hand-off only writes to a local file: nobody is notified, and the agent keeps replying
  afterwards. Planned: after a hand-off the agent waits for a person, and if nobody answers within
  a set time (short for emergencies) it tells the lead that someone will still help them. This
  needs saved conversation state, a way to know a person replied and a scheduler.
- Conversation history lives only in memory and is lost when the program closes.
- The automatic evaluation checks actions and expected facts, so it can miss a wrong promise in a
  reply. It always runs on the same Monday morning, so other days and times are not evaluated.
- The clinic's time zone is fixed in the code.
- Audio and images are only simulated in the terminal, and their content is ignored.
- A lead who goes quiet and returns days later is not recognized, and the WhatsApp 24-hour window
  is not handled yet.
- A person who closes the chat and comes back counts as a new lead: there is no phone number to
  recognize them yet.
- Deletion only covers the lead saved in the current chat. Older records need a person.
- Hand-off summaries are not deleted automatically, and the chat history keeps what the lead said
  until the program closes.
- A hand-off keeps a summary of what the lead said even without consent to be contacted.

## Roadmap
- [x] Agent loop, tools, hand-off rules and fallback
- [x] Consent, deletion and edge cases (audio, past times, prompt injection)
- [x] 25-case evaluation with latency and cost
- [x] Offline tests in CI
- [x] Publish evaluation results
- [ ] HTTP API (FastAPI)
- [ ] Persistence (Postgres) and conversation state
- [ ] Docker and a live deploy
- [ ] WhatsApp Cloud API, including the 24-hour window

## How I built this
I used Claude Code as a pair programmer. I set the scope, the business rules and the test cases, and reviewed every change. I'm strengthening my Python by working through this code, one part at a time.
