# CLAUDE.md — lead-agent

Instructions for Claude Code working in this repository.

## Who you're working with
Clarisse is building this as a **public portfolio project** to get a remote job in AI / systems /
software engineering (AI Engineer, Forward Deployed Engineer, Solutions Engineer). She has real
production experience building systems and AI integrations for businesses, and is strengthening
her Python and software engineering fundamentals while building.

- **Talk to her in Brazilian Portuguese.** Code, comments, commit messages and docs stay in English.
- She is on **Windows + PowerShell + VS Code**. Give PowerShell commands, never bash
  (`.venv\Scripts\Activate.ps1`, `Copy-Item`, no `&&`, no `source`).
- Python 3.12 in `.venv`.

## The project
An AI agent that answers a new lead in seconds, qualifies them through natural conversation,
saves the structured result and hands off to a human when it should. Full scope: `docs/scope.md`.
Demo business: **Sorriso Bom**, a fictional dental clinic. All data is synthetic.

## How to split the work (most important rule)

### Infrastructure and repetitive code → just do it
Folder structure, `requirements.txt`, Docker / docker-compose, GitHub Actions, `.gitignore`,
config loading, logging setup, FastAPI boilerplate, WhatsApp webhook plumbing, database
connection code, test scaffolding, README skeleton.
Implement directly, then summarize in 2–3 lines what you created.

### The core → implement while explaining
The core of this project is:
- the **agent loop** (call model → run tool → send result back → repeat)
- the **tool definitions** (`save_lead`, `check_availability`, `handoff_to_human`)
- the **system prompt** and hand-off rules
- **edge-case handling** (see scope)
- the **evaluation**: test conversations, what is measured and why

For core work:
1. Before coding, explain the plan in a few sentences and the main decision (and the alternative you rejected).
2. Implement in small pieces, one concept at a time.
3. After each piece, explain what the code does in plain Portuguese.
4. End with **one checking question** for Clarisse (e.g. "What happens if the model asks for a tool that doesn't exist?"). Wait for her answer before moving on.
5. Write the decision in the README "Design decisions" section, in her voice, and let her review it.

Do **not** use agent frameworks (LangChain, CrewAI, etc.). The loop and the evaluation are
written by hand on purpose: they show understanding.

## Technical notes
- Anthropic Python SDK. Model from env var `MODEL` (default `claude-sonnet-5-5`).
- `response.content` is a **list of blocks** (`thinking`, `text`, `tool_use`). Never assume
  `content[0]` is text; read blocks by `block.type`.
- In the agent loop, append the **full** `response.content` as the assistant message before
  sending `tool_result` blocks back (thinking blocks must be passed back unchanged).
- Every model call logs input/output tokens and stop reason; we will add cost per conversation.
- WhatsApp messages are **untrusted input**: defend against prompt injection and never let the
  lead change prices, policies or instructions. Treat personal data with care (LGPD).

## Safety rules (never break these)
- **Never read, print, edit or commit `.env`.** Never put a real key anywhere else
  (`.env.example` keeps the placeholder `your-key-here`).
- Never commit `.venv/`, `.vscode/` or anything with credentials.
- No real client data or code, ever. Synthetic data only.
- **Ask before `git push`**, before deleting files, and before adding a new dependency.

## Git
- Small, frequent commits, one idea per commit, imperative English messages
  (e.g. `Add save_lead tool definition`). The history is part of the portfolio.
- Branch `main`. Remote: `origin` (GitHub, public).

## Roadmap (update the checkboxes as we go)
- [x] Step 1 — single call to Claude, read the text block (`step1_chat.py`)
- [x] Fix README "Run it locally" with Windows/PowerShell commands
- [x] Exercise — terminal chat that keeps history in a `messages` list (`chat.py`)
- [x] Step 2 — declare one tool and see the model request it
- [x] Step 3 — execute the tool and send the result back
- [x] Step 4 — the full loop until the final answer (`agent.py`)
- [ ] All three tools + system prompt + hand-off rules
- [ ] Edge cases from `docs/scope.md`
- [ ] Eval set: 25 synthetic conversations + script measuring extraction, hand-off, latency, cost
- [ ] Tests (pytest) + GitHub Actions
- [ ] FastAPI endpoint
- [ ] Postgres/Supabase persistence
- [ ] Docker + deploy with a live link
- [ ] WhatsApp Cloud API (or simulator)
- [ ] README complete: demo GIF, architecture diagram, design decisions, eval results, limitations
