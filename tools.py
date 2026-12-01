"""Tools of the agent: what the model is told, and the code that actually runs."""

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# The clinic is in Brazil (UTC-3, no daylight saving). Servers usually run on UTC,
# so "today" and "now" must not depend on the machine's time zone.
CLINIC_TIMEZONE = timezone(timedelta(hours=-3))

# Saved leads and conversations waiting for a person, one JSON object per line.
# Both hold personal data, so they stay out of git.
LEADS_LOG = Path(__file__).with_name("leads.jsonl")
HANDOFF_LOG = Path(__file__).with_name("handoffs.jsonl")

URGENCY_LEVELS = ["today", "this_week", "researching"]

# A closed list, so hand-offs can be counted and evaluated.
HANDOFF_REASONS = [
    "emergency",
    "complaint",
    "price_negotiation",
    "cannot_answer",
    "asked_for_human",
    "data_request",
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


def clinic_now() -> datetime:
    return datetime.now(CLINIC_TIMEZONE)


def check_availability(day: str) -> dict:
    """Return the open slots for a day. Raises ValueError for an unusable date."""
    requested = date.fromisoformat(day)  # ValueError if it is not a real date
    now = clinic_now()
    if requested < now.date():
        raise ValueError(f"{day} is in the past")

    weekday = requested.weekday()
    slots = OPEN_SLOTS.get(weekday, [])
    if requested == now.date():  # today: drop the times that are already gone
        slots = [slot for slot in slots if slot > f"{now:%H:%M}"]

    return {
        "day": day,
        "weekday": f"{requested:%A}",
        "clinic_open": weekday in OPEN_SLOTS,
        "open_slots": slots,
    }


HANDOFF_TO_HUMAN = {
    "name": "handoff_to_human",
    "description": (
        "Flag this conversation so a person from the clinic takes over. Use it when the lead "
        "reports pain or a dental emergency, complains, asks to talk to a person, asks "
        "something the clinic information does not answer, asks about data shared in an earlier "
        "chat that delete_lead cannot find, or keeps negotiating the price after "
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


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record_handoff(reason: str, summary: str) -> None:
    """Append one hand-off to the log. Raises OSError if it cannot be written."""
    record = {"created_at": utc_now(), "reason": reason, "summary": summary}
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


SAVE_LEAD = {
    "name": "save_lead",
    "description": (
        "Save a qualified lead so the clinic team can contact them. Call it only after you "
        "have the name, service, urgency and preferred time, and the lead has clearly agreed "
        "to be contacted. If a saved detail changes, call it again with all the details: the "
        "record of this conversation is updated. It does not book an appointment."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "The lead's name, as they gave it."},
            "service": {
                "type": "string",
                "description": "Service of interest, for example cleaning or implant.",
            },
            "urgency": {
                "type": "string",
                "enum": URGENCY_LEVELS,
                "description": "How soon the lead needs it. researching means just looking.",
            },
            "preferred_time": {
                "type": "string",
                "description": "Preferred day or period, for example Tuesday morning.",
            },
            "consent": {
                "type": "boolean",
                "description": (
                    "true only if the lead said yes, in this conversation, to being "
                    "contacted by the clinic."
                ),
            },
        },
        "required": ["name", "service", "urgency", "preferred_time", "consent"],
    },
}


def read_leads() -> list:
    if not LEADS_LOG.exists():
        return []
    lines = LEADS_LOG.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def write_leads(leads: list) -> None:
    """Write a complete copy first, then swap: a crash cannot leave half a file."""
    temporary = LEADS_LOG.with_name(LEADS_LOG.name + ".tmp")
    text = "".join(json.dumps(lead, ensure_ascii=False) + "\n" for lead in leads)
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(LEADS_LOG)


def upsert_lead(conversation_id: str, details: dict) -> bool:
    """Write the lead of a conversation, replacing an earlier one. True if it replaced."""
    leads = read_leads()
    now = utc_now()
    record = {"created_at": now, "updated_at": now, "conversation_id": conversation_id, **details}
    replaced = False
    for index, lead in enumerate(leads):
        if lead.get("conversation_id") == conversation_id:
            record["created_at"] = lead["created_at"]  # keep when the lead first arrived
            leads[index] = record
            replaced = True
    if not replaced:
        leads.append(record)

    write_leads(leads)
    return replaced


def save_lead(
    conversation_id: str,  # given by our code, never by the model
    name: str,
    service: str,
    urgency: str,
    preferred_time: str,
    consent: bool,
) -> dict:
    """Store a qualified lead. Raises ValueError, saving nothing, if it is not allowed."""
    if not conversation_id:
        raise ValueError("there is no conversation to attach the lead to")
    # LGPD lock: only a real boolean True passes, not "false", "yes" or 1.
    if consent is not True:
        raise ValueError("the lead has not agreed to be contacted, so nothing was saved")
    texts = {"name": name, "service": service, "preferred_time": preferred_time}
    for field, value in texts.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be a non-empty text")
    if urgency not in URGENCY_LEVELS:
        raise ValueError(f"urgency must be one of {URGENCY_LEVELS}")

    replaced = upsert_lead(
        conversation_id,
        {
            "name": name.strip(),
            "service": service.strip(),
            "urgency": urgency,
            "preferred_time": preferred_time.strip(),
            "consent": consent,
        },
    )
    return {
        "status": "updated" if replaced else "saved",
        "next_step": "Say the team will get in touch to confirm. Nothing is booked yet.",
    }


DELETE_LEAD = {
    "name": "delete_lead",
    "description": (
        "Delete the lead saved in this conversation. Use it when the lead withdraws consent "
        "they had given, asks not to be contacted anymore or asks to delete their data. A "
        "first 'no' to the consent question needs no tool, because nothing was saved."
    ),
    # No arguments: the model cannot choose whose record is deleted.
    "input_schema": {"type": "object", "properties": {}, "required": []},
}


def delete_lead(conversation_id: str) -> dict:
    """Delete the lead of this conversation and tell the team."""
    if not conversation_id:
        raise ValueError("there is no conversation to delete a lead from")

    leads = read_leads()
    kept = [lead for lead in leads if lead.get("conversation_id") != conversation_id]
    if len(kept) == len(leads):
        return {
            "status": "not_found",
            "next_step": (
                "Nothing was saved in this chat. If the lead shared data before, hand off "
                "with reason data_request."
            ),
        }
    write_leads(kept)

    try:  # the deletion is done, so a failure here must not be reported as "not deleted"
        # No personal data in the note: it would undo the deletion.
        record_handoff(
            "data_request",
            f"A lead withdrew consent. The record of conversation {conversation_id} was "
            "deleted. Do not contact them and check for copies elsewhere.",
        )
        team_notified = True
    except OSError:
        team_notified = False
    return {
        "status": "deleted",
        "team_notified": team_notified,
        "next_step": "Confirm that the saved record was deleted.",
    }


TOOLS = [CHECK_AVAILABILITY, SAVE_LEAD, DELETE_LEAD, HANDOFF_TO_HUMAN]  # what the model sees
TOOL_FUNCTIONS = {  # what actually runs
    "check_availability": check_availability,
    "save_lead": save_lead,
    "delete_lead": delete_lead,
    "handoff_to_human": handoff_to_human,
}
NEEDS_CONVERSATION = {"save_lead", "delete_lead"}  # our code gives them the conversation id


def run_tool(name: str, tool_input: dict, conversation_id: str | None = None) -> tuple[str, bool]:
    """Execute a tool the model asked for.

    Returns (content, is_error). Problems are returned as text instead of raised,
    so the model can fix its request or explain the situation to the lead.
    """
    function = TOOL_FUNCTIONS.get(name)
    if function is None:
        return f"Unknown tool: {name}", True
    from_code = {"conversation_id": conversation_id} if name in NEEDS_CONVERSATION else {}
    try:
        # If the model also sends conversation_id, Python raises TypeError.
        result = function(**from_code, **tool_input)
    except (TypeError, ValueError) as error:  # missing/extra argument, bad value
        return f"Invalid request: {error}", True
    except OSError:  # could not write to disk
        return (
            "The request could not be saved or deleted. Do not tell the lead it was done; "
            "hand off to a person.",
            True,
        )
    return json.dumps(result), False
