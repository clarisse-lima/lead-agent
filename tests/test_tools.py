"""The guarantees the code gives, whatever the model asks for."""

import inspect
import json
from datetime import datetime, timedelta, timezone

import pytest

import tools

MONDAY, TUESDAY, SUNDAY = "2030-01-07", "2030-01-08", "2030-01-13"

LEAD = {
    "name": "Ana Souza",
    "service": "cleaning",
    "urgency": "this_week",
    "preferred_time": "Friday morning",
    "consent": True,
}


def save(conversation_id="chat-1", **changes):
    """Ask for save_lead the way the agent does. Returns (result text, is_error)."""
    return tools.run_tool("save_lead", {**LEAD, **changes}, conversation_id)


def open_slots(day: str) -> list:
    content, is_error = tools.run_tool("check_availability", {"day": day})
    assert not is_error, content
    return json.loads(content)["open_slots"]


# --- Tool definitions ---


def test_every_declared_tool_has_a_function_with_matching_arguments():
    assert {tool["name"] for tool in tools.TOOLS} == set(tools.TOOL_FUNCTIONS)
    for tool in tools.TOOLS:
        parameters = set(inspect.signature(tools.TOOL_FUNCTIONS[tool["name"]]).parameters)
        parameters.discard("conversation_id")  # given by our code, so never declared
        assert set(tool["input_schema"]["properties"]) == parameters
        assert set(tool["input_schema"]["required"]) == parameters


def test_unknown_tool_is_reported_as_an_error():
    assert tools.run_tool("cancel_appointment", {}) == ("Unknown tool: cancel_appointment", True)


# --- Calendar ---


@pytest.mark.parametrize(
    "time, expected",
    [
        ("08:59", ["09:00", "14:30"]),
        ("09:00", ["14:30"]),  # starting right now is too late
        ("14:29", ["14:30"]),
        ("22:55", []),
    ],
)
def test_times_that_already_passed_today_are_not_offered(set_clock, time, expected):
    set_clock(f"{MONDAY}T{time}")
    assert open_slots(MONDAY) == expected


def test_a_future_day_keeps_all_its_slots(set_clock):
    set_clock(f"{MONDAY}T22:55")
    assert open_slots(TUESDAY) == ["10:00", "11:00", "16:00"]


def test_closed_day(set_clock):
    set_clock(f"{MONDAY}T08:00")
    content, is_error = tools.run_tool("check_availability", {"day": SUNDAY})
    assert not is_error
    assert json.loads(content)["clinic_open"] is False


@pytest.mark.parametrize(
    "tool_input",
    [{"day": "2030-01-06"}, {"day": "tomorrow"}, {"day": 7}, {}, {"day": MONDAY, "x": 1}],
)
def test_unusable_availability_requests_are_errors(set_clock, tool_input):
    set_clock(f"{MONDAY}T08:00")
    assert tools.run_tool("check_availability", tool_input)[1]


def test_clinic_time_does_not_depend_on_the_machine():
    now = tools.clinic_now()
    assert now.utcoffset() == timedelta(hours=-3)
    assert abs(now - datetime.now(timezone.utc)) < timedelta(seconds=5)


# --- Saving a lead ---


@pytest.mark.parametrize("consent", [False, "true", "false", 1, None])
def test_nothing_is_saved_without_a_real_yes(consent):
    content, is_error = save(consent=consent)
    assert is_error and "has not agreed" in content
    assert tools.read_leads() == []


@pytest.mark.parametrize(
    "changes", [{"name": "  "}, {"service": None}, {"preferred_time": ""}, {"urgency": "soon"}]
)
def test_incomplete_details_are_not_saved(changes):
    assert save(**changes)[1]
    assert tools.read_leads() == []


def test_the_model_cannot_choose_the_conversation():
    request = {**LEAD, "conversation_id": "someone-else"}
    assert tools.run_tool("save_lead", request, "chat-1")[1]
    assert tools.read_leads() == []


def test_a_lead_needs_a_conversation():
    assert save(conversation_id=None)[1]


def test_saving_again_updates_the_same_record():
    save()
    first = tools.read_leads()[0]
    content, is_error = save(preferred_time="Tuesday afternoon")
    assert not is_error and json.loads(content)["status"] == "updated"
    leads = tools.read_leads()
    assert len(leads) == 1
    assert leads[0]["preferred_time"] == "Tuesday afternoon"
    assert leads[0]["created_at"] == first["created_at"]


def test_each_conversation_has_its_own_lead():
    save("chat-1")
    save("chat-2")
    assert len(tools.read_leads()) == 2


def test_a_disk_error_is_reported_and_not_raised(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "LEADS_LOG", tmp_path / "missing-folder" / "leads.jsonl")
    content, is_error = save()
    assert is_error and "Do not tell the lead it was done" in content


# --- Deleting a lead ---


def test_delete_removes_only_this_conversation_and_keeps_no_personal_data(handoffs):
    save("chat-1")
    save("chat-2", name="Bia Lima")
    content, is_error = tools.run_tool("delete_lead", {}, "chat-1")

    assert not is_error and json.loads(content)["status"] == "deleted"
    assert [lead["name"] for lead in tools.read_leads()] == ["Bia Lima"]
    [note] = handoffs()
    assert note["reason"] == "data_request"
    assert "Ana" not in note["summary"] and "cleaning" not in note["summary"]


def test_delete_with_nothing_saved(handoffs):
    content, is_error = tools.run_tool("delete_lead", {}, "chat-1")
    assert not is_error and json.loads(content)["status"] == "not_found"
    assert handoffs() == []


def test_the_model_cannot_delete_another_conversation():
    save("chat-2")
    assert tools.run_tool("delete_lead", {"conversation_id": "chat-2"}, "chat-1")[1]
    assert len(tools.read_leads()) == 1


def test_a_deletion_still_counts_if_the_team_note_fails(tmp_path, monkeypatch):
    save()
    monkeypatch.setattr(tools, "HANDOFF_LOG", tmp_path)  # a folder cannot be written to
    result = json.loads(tools.run_tool("delete_lead", {}, "chat-1")[0])
    assert result["status"] == "deleted" and result["team_notified"] is False
    assert tools.read_leads() == []


# --- Hand-off ---


def test_a_handoff_is_recorded(handoffs):
    request = {"reason": "emergency", "summary": " Tooth pain. "}
    assert not tools.run_tool("handoff_to_human", request)[1]
    [record] = handoffs()
    assert (record["reason"], record["summary"]) == ("emergency", "Tooth pain.")


@pytest.mark.parametrize(
    "reason, summary",
    [("angry", "x"), (tools.AGENT_FAILURE, "x"), ("emergency", "  "), ("emergency", None)],
)
def test_unusable_handoffs_are_rejected(handoffs, reason, summary):
    request = {"reason": reason, "summary": summary}
    assert tools.run_tool("handoff_to_human", request)[1]
    assert handoffs() == []
