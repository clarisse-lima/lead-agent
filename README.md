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
python step1_chat.py
```

If PowerShell blocks `Activate.ps1`, allow scripts for the current window only and try again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

## Design decisions
_(What I chose, what I rejected, and why. Including what I tried that didn't work.)_

## Evaluation
_(Results on the synthetic conversation set: extraction accuracy, hand-off accuracy, latency, cost.)_

## Known limitations
_(Be honest here.)_

## How I built this
I used Claude Code as a pair programmer. Design, scope, test cases and every decision in this
README are mine, and I can walk through any line of the code.
