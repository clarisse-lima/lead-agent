# lead-agent

> An AI agent that answers new leads in seconds, qualifies them through natural conversation,
> and hands off to a human when it should.

🚧 Work in progress. Built in public.

## Demo
_(30-second video or GIF goes here)_

## The problem
_(Two sentences. See [docs/scope.md](docs/scope.md).)_

## Architecture
_(Diagram: lead → channel → agent loop → tools → database / human hand-off)_

## Run it locally
Requires Python 3.12 and an [Anthropic API key](https://console.anthropic.com/).
Commands are for Windows PowerShell, from the project folder.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env   # first time only: it overwrites an existing .env
notepad .env                  # replace your-key-here with your ANTHROPIC_API_KEY
python step1_chat.py          # a single call
python chat.py                # a conversation with memory, type 'sair' to quit
python step2_tools.py         # the model asks for a tool (not executed yet)
python step3_tool_result.py   # run the tool once and send the result back
```

If PowerShell blocks `Activate.ps1`, allow scripts for the current window only and try again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

## Design decisions
_(What I chose, what I rejected, and why. Including what I tried that didn't work.)_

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

## Evaluation
_(Results on the synthetic conversation set: extraction accuracy, hand-off accuracy, latency, cost.)_

## Known limitations
_(Be honest here.)_

## How I built this
I used Claude Code as a pair programmer. Design, scope, test cases and every decision in this
README are mine, and I can walk through any line of the code.
