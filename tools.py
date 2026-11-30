"""Tools of the agent: what the model is told, and the code that actually runs."""

import json
from datetime import date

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


def run_tool(name: str, tool_input: dict) -> tuple[str, bool]:
    """Execute a tool the model asked for.

    Returns (content, is_error). Problems are returned as text instead of raised,
    so the model can fix its request or explain the situation to the lead.
    """
    if name != "check_availability":
        return f"Unknown tool: {name}", True
    try:
        result = check_availability(**tool_input)
    except (TypeError, ValueError) as error:  # missing/extra argument, bad date
        return f"Invalid request: {error}", True
    return json.dumps(result), False
