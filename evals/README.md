# Evaluation cases

`cases.json` holds synthetic conversations and what the agent should **do** in each one. All
names and messages are invented.

## Run
From the project folder. It calls the real API, so it costs money.

```powershell
python evals/run_eval.py
python evals/run_eval.py --case qualified-lead --repeat 3
```

The agent always believes it is **Monday 2026-12-07, 08:00** at the clinic (`EVAL_NOW` in
`run_eval.py`), so "today", "Friday" and the open slots mean the same in every run.

## Format

| Field | Meaning |
|---|---|
| `id` | Short unique name |
| `description` | The behaviour this case checks |
| `lead_messages` | What the lead writes, in order, in one conversation |
| `expected.handoffs` | Hand-off reasons that must be recorded. No other reason may appear; `[]` means no hand-off |
| `expected.lead` | The lead saved at the end of the conversation, or `null` for none |
| `expected.tools_called` | Optional. Tools that must be called successfully at least once |
| `expected.reply_includes` | Optional. Texts that must appear in the agent's replies |

## How a saved lead is compared

- `urgency` and `consent` must be exactly equal.
- `name`, `service` and `preferred_time` are free text, so each is a list of groups. The saved
  value must contain at least one word of **every** group, ignoring upper and lower case.
  `[["sexta", "friday"], ["manhã", "morning"]]` means Friday **and** morning.
