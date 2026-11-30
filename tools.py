"""Tools of the agent: what the model is told, and the code that actually runs."""

import json
from datetime import date, datetime, timezone
from pathlib import Path

# Conversations waiting for a person, one JSON object per line. It holds what the
# lead said, so it is personal data and stays out of git.
HANDOFF_LOG = Path(__file__).with_name("handoffs.jsonl")

# A closed list, so hand-offs can be counted and evaluated.
HANDOFF_REASONS = [
    "emergency",
    "complaint",
    "price_negotiation",
    "cannot_answer",
    "asked_for_human",
]
# Only our code uses this one, when the agent fails. The model never sees it.
AGENT_FAILURE = "agent_failure"

# Fake calendar (synthetic data): open slots per weekday, 0 = Monday.
# Wednesday is fully booked and the clinic is closed on Sunday.
OPEN_SLOTS = {
    0: ["09:00", "14:30"],
    1: ["10:00", "11:00", "16:00"],
    2: [],
    3: ["08:30", "15:00"],
    4: ["09:30", "13:00", "17:00"],
    5: ["09:00", "10:00"],
}

CHECK_AVAILABILITY = {
    "name": "check_availability",
    "description": (
        "Return the open appointment slots of Sorriso Bom for one day. "
        "Use it when the lead asks about free times or wants to book on a given day. "
        "Never state available times without calling this tool."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "day": {
                "type": "string",
                "description": "The day to check, in YYYY-MM-DD format.",
            }
        },
        "required": ["day"],
    },
}


def check_availability(day: str) -> dict:
    """Return the open slots for a day. Raises ValueError for an unusable date."""
    requested = date.fromisoformat(day)  # ValueError if it is not a real date
    if requested < date.today():
        raise ValueError(f"{day} is in the past")

    weekday = requested.weekday()
    return {
        "day": day,
        "weekday": f"{requested:%A}",
        "clinic_open": weekday in OPEN_SLOTS,
        "open_slots": OPEN_SLOTS.get(weekday, []),
    }


HANDOFF_TO_HUMAN = {
    "name": "handoff_to_human",
    "description": (
        "Flag this conversation so a person from the clinic takes over. Use it when the lead "
        "reports pain or a dental emergency, complains, asks to talk to a person, asks "
        "something the clinic information does not answer, or keeps negotiating the price after "
        "you explained the official payment conditions. A price question you can answer, or a "
        "first request for a discount, does not need it. In an emergency, call it right away, "
        "before collecting any other information. Never say that a person was notified without "
        "calling this tool."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "reason": {
                "type": "string",
                "enum": HANDOFF_REASONS,
                "description": "Why a person is needed.",
            },
            "summary": {
                "type": "string",
                "description": "One or two sentences so the person understands the case.",
            },
        },
        "required": ["reason", "summary"],
    },
}


def record_handoff(reason: str, summary: str) -> None:
    """Append one hand-off to the log. Raises OSError if it cannot be written."""
    record = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "reason": reason,
        "summary": summary,
    }
    with HANDOFF_LOG.open("a", encoding="utf-8") as log:
        log.write(json.dumps(record, ensure_ascii=False) + "\n")


def handoff_to_human(reason: str, summary: str) -> dict:
    """Record that a person must take over. Raises ValueError for unusable arguments."""
    if reason not in HANDOFF_REASONS:  # the schema guides the model, it is not a guarantee
        raise ValueError(f"reason must be one of {HANDOFF_REASONS}")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("summary must be a non-empty text")

    record_handoff(reason, summary.strip())
    return {
        "status": "registered",
        "next_step": "Tell the lead a team member will reply soon. Do not promise a time.",
    }


TOOLS = [CHECK_AVAILABILITY, HANDOFF_TO_HUMAN]  # what the model is told
TOOL_FUNCTIONS = {  # what actually runs
    "check_availability": check_availability,
    "handoff_to_human": handoff_to_human,
}


def run_tool(name: str, tool_input: dict) -> tuple[str, bool]:
    """Execute a tool the model asked for.

    Returns (content, is_error). Problems are returned as text instead of raised,
    so the model can fix its request or explain the situation to the lead.
    """
    function = TOOL_FUNCTIONS.get(name)
    if function is None:
        return f"Unknown tool: {name}", True
    try:
        result = function(**tool_input)
    except (TypeError, ValueError) as error:  # missing/extra argument, bad value
        return f"Invalid request: {error}", True
    except OSError:  # could not write to disk
        return "The request could not be saved. Do not tell the lead it was registered.", True
    return json.dumps(result), False
