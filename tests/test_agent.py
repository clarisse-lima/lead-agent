"""The agent loop, with a scripted model in place of the API."""

import pytest

import agent
import tools

AVAILABILITY = {"day": "2030-01-07"}


def ask(text="Oi", messages=None, conversation_id="chat-1"):
    """Send one lead message. Returns (reply, history)."""
    history = [] if messages is None else messages
    return agent.answer(history, text, conversation_id), history


def test_a_plain_reply(model):
    model.says("Olá!")
    reply, history = ask()
    assert reply == "Olá!"
    assert [message["role"] for message in history] == ["user", "assistant"]


def test_the_next_turn_sends_the_whole_history(model):
    model.says("Olá!")
    model.says("Fazemos sim.")
    _, history = ask("Oi")
    ask("Vocês fazem limpeza?", history)
    sent = model.requests[1]["messages"]
    assert [message["role"] for message in sent] == ["user", "assistant", "user"]


def test_a_tool_result_goes_back_with_the_full_response(model, set_clock):
    set_clock("2030-01-07T08:00")
    thinking = {"type": "thinking", "thinking": "check the day", "signature": "sig"}
    call = {"type": "tool_use", "id": "toolu_a", "name": "check_availability",
            "input": AVAILABILITY}
    model.responds([thinking, call], "tool_use")
    model.says("Temos 09:00.")

    reply, history = ask()

    assert reply == "Temos 09:00."
    _, assistant, results = model.requests[1]["messages"]
    assert assistant["content"][0] == thinking  # passed back unchanged
    [result] = results["content"]
    assert result["tool_use_id"] == "toolu_a" and result["is_error"] is False
    assert "09:00" in result["content"]
    assert len(history) == 4


def test_two_tools_in_one_response_get_two_results_in_one_message(model):
    calls = [
        {"type": "tool_use", "id": f"toolu_{number}", "name": "unknown", "input": {}}
        for number in (1, 2)
    ]
    model.responds(calls, "tool_use")
    model.says("Ok.")
    ask()
    results = model.requests[1]["messages"][-1]["content"]
    assert [result["tool_use_id"] for result in results] == ["toolu_1", "toolu_2"]
    assert all(result["is_error"] for result in results)


def test_the_code_supplies_the_conversation_id(model):
    lead = {"name": "Ana Souza", "service": "cleaning", "urgency": "today",
            "preferred_time": "afternoon", "consent": True}
    model.uses("save_lead", lead)
    model.says("Anotado!")
    ask(conversation_id="chat-42")
    assert tools.read_leads()[0]["conversation_id"] == "chat-42"


def test_the_loop_stops_at_the_call_limit(model, handoffs):
    for _ in range(agent.MAX_MODEL_CALLS):
        model.uses("check_availability", AVAILABILITY)

    reply, history = ask()

    assert reply == agent.FALLBACK_REPLY
    assert len(model.requests) == agent.MAX_MODEL_CALLS
    assert [record["reason"] for record in handoffs()] == [tools.AGENT_FAILURE]
    # no tool request is left in the history without its result
    assert [message["content"] for message in history] == ["Oi", agent.FALLBACK_REPLY]


@pytest.mark.parametrize(
    "text, stop_reason", [("Preço é", "max_tokens"), ("", "end_turn")]
)
def test_an_unusable_reply_goes_to_a_person(model, handoffs, text, stop_reason):
    model.says(text, stop_reason)
    reply, history = ask()
    assert reply == agent.FALLBACK_REPLY  # the cut-off text is not sent
    assert handoffs()[0]["reason"] == tools.AGENT_FAILURE
    assert len(history) == 2


def test_a_refused_message_stays_out_of_the_history(model, handoffs):
    model.says("", "refusal")
    reply, history = ask()
    assert reply == agent.FALLBACK_REPLY
    assert history == [] and len(handoffs()) == 1


@pytest.mark.parametrize("status, messages_kept", [(500, 2), (429, 2), (400, 0)])
def test_an_api_error_goes_to_a_person(model, handoffs, status, messages_kept):
    model.fails(status)
    reply, history = ask()
    assert reply == agent.FALLBACK_REPLY
    assert len(handoffs()) == 1
    assert len(history) == messages_kept


def test_no_promise_is_made_if_the_handoff_cannot_be_saved(model, tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "HANDOFF_LOG", tmp_path)  # a folder cannot be written to
    model.fails(500)
    reply, _ = ask()
    assert reply == agent.NOT_SAVED_REPLY


@pytest.mark.parametrize("marker", ["[audio]", "[ÁUDIO]", "[imagem]"])
def test_audio_and_images_get_a_fixed_reply_without_a_model_call(model, marker):
    reply, history = ask(marker)
    assert reply == agent.MEDIA_REPLY and "192" in reply
    assert model.requests == []
    assert len(history) == 2
