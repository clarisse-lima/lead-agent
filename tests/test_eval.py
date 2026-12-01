"""The evaluation script itself: a wrong score would be worse than no score."""

import json

import pytest

import agent
import run_eval
import tools

CASES = json.loads(run_eval.CASES_FILE.read_text(encoding="utf-8"))
LEAD_FIELDS = set(tools.SAVE_LEAD["input_schema"]["required"])


def observed(**changes):
    return {"replies": [], "tool_calls": [], "leads": [], "handoffs": [], **changes}


def test_case_ids_are_unique():
    ids = [case["id"] for case in CASES]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_a_case_only_expects_things_the_agent_can_do(case):
    expected = case["expected"]
    assert case["lead_messages"]
    assert set(expected) <= {"handoffs", "lead", "tools_called", "reply_includes"}
    assert set(expected["handoffs"]) <= set(tools.HANDOFF_REASONS)
    assert set(expected.get("tools_called", [])) <= set(tools.TOOL_FUNCTIONS)
    if expected["lead"] is not None:
        assert set(expected["lead"]) == LEAD_FIELDS


def test_a_text_field_needs_one_word_of_every_group():
    friday_morning = [["sexta", "friday"], ["manhã", "morning"]]
    assert run_eval.field_matches("preferred_time", friday_morning, "Sexta de MANHÃ")
    assert not run_eval.field_matches("preferred_time", friday_morning, "sexta à tarde")


def test_consent_must_be_exact():
    assert not run_eval.field_matches("consent", True, "true")


def test_a_run_that_did_what_was_expected_has_no_failures():
    expected = {"handoffs": [], "lead": None, "reply_includes": ["180"]}
    assert run_eval.score(expected, observed(replies=["Custa R$ 180."])) == []


def test_each_difference_is_a_failure():
    expected = {"handoffs": ["emergency"], "lead": None, "tools_called": ["delete_lead"]}
    run = observed(
        handoffs=[{"reason": "complaint", "summary": "x"}],
        leads=[{"name": "Ana"}],
        tool_calls=[("delete_lead", True)],  # called, but it failed
    )
    assert len(run_eval.score(expected, run)) == 4


def test_p95_uses_the_nearest_rank():
    assert run_eval.p95([7]) == 7
    assert run_eval.p95(list(range(1, 101))) == 95


def test_a_case_runs_on_the_fixed_clock_with_its_own_files(model, handoffs):
    model.uses("handoff_to_human", {"reason": "emergency", "summary": "pain"})
    model.says("Já chamei a equipe.")
    before = tools.clinic_now, agent.SYSTEM_PROMPT, tools.LEADS_LOG, tools.HANDOFF_LOG

    result = run_eval.run_case({"id": "x", "lead_messages": ["Dói muito"]})

    assert "Today is Monday, 2026-12-07." in model.requests[0]["system"]
    assert [record["reason"] for record in result["handoffs"]] == ["emergency"]
    assert (result["input_tokens"], result["output_tokens"]) == (2000, 200)
    assert handoffs() == []  # nothing written outside the run's temporary folder
    assert (tools.clinic_now, agent.SYSTEM_PROMPT, tools.LEADS_LOG, tools.HANDOFF_LOG) == before


def test_the_clock_is_restored_after_an_interruption():
    before = tools.clinic_now, agent.SYSTEM_PROMPT
    with pytest.raises(KeyboardInterrupt), run_eval.fixed_clock(run_eval.EVAL_NOW):
        raise KeyboardInterrupt
    assert (tools.clinic_now, agent.SYSTEM_PROMPT) == before
