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
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # then add your ANTHROPIC_API_KEY
python step1_chat.py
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
