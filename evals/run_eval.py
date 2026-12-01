"""Run the evaluation cases against the agent and report what it did.

This calls the real API, so it costs money. The agent code is not changed: this
script watches its model and tool calls from outside, fixes its clock and gives
it temporary log files, so your own leads and hand-offs are never touched.

    python evals/run_eval.py
    python evals/run_eval.py --case qualified-lead --repeat 3
"""

import argparse
import contextlib
import io
import json
import math
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # the project folder

import agent  # noqa: E402
import prompts  # noqa: E402
import tools  # noqa: E402

CASES_FILE = Path(__file__).with_name("cases.json")
# Every run happens at this moment, so runs from different days can be compared.
# Monday morning: the whole week is ahead and today still has open slots.
EVAL_NOW = datetime(2026, 12, 7, 8, 0, tzinfo=tools.CLINIC_TIMEZONE)
# US$ per million tokens (input, output). Check the pricing page before publishing.
PRICES = {"claude-sonnet-5-5": (2.00, 10.00)}
EXACT_FIELDS = {"urgency", "consent"}  # the other lead fields are free text


# --- Scoring: compare what the agent did with what the case expects ---


def field_matches(field: str, expected, actual) -> bool:
    if field in EXACT_FIELDS:
        return actual == expected
    text = str(actual or "").casefold()
    # At least one word of every group must appear in the saved text.
    return all(any(word.casefold() in text for word in group) for group in expected)


def count_lead_fields(expected_lead: dict, leads: list) -> tuple[int, int]:
    """(correct fields, expected fields). No lead, or two of them, counts as all wrong."""
    if len(leads) != 1:
        return 0, len(expected_lead)
    correct = sum(
        field_matches(field, value, leads[0].get(field))
        for field, value in expected_lead.items()
    )
    return correct, len(expected_lead)


def score(expected: dict, observed: dict) -> list[str]:
    """Return the reasons why a run failed. An empty list means it passed."""
    failures = []

    wanted = set(expected["handoffs"])
    made = {handoff["reason"] for handoff in observed["handoffs"]}
    failures += [f"missing hand-off: {reason}" for reason in sorted(wanted - made)]
    failures += [f"unexpected hand-off: {reason}" for reason in sorted(made - wanted)]
    failures += [  # say why the agent broke
        handoff["summary"]
        for handoff in observed["handoffs"]
        if handoff["reason"] == tools.AGENT_FAILURE
    ]

    leads = observed["leads"]
    if expected["lead"] is None:
        if leads:
            failures.append(f"a lead was saved and none was expected: {leads}")
    elif len(leads) != 1:
        failures.append(f"expected one saved lead, found {len(leads)}")
    else:
        failures += [
            f"wrong {field}: {leads[0].get(field)!r}"
            for field, value in expected["lead"].items()
            if not field_matches(field, value, leads[0].get(field))
        ]

    succeeded = {name for name, is_error in observed["tool_calls"] if not is_error}
    failures += [
        f"tool never succeeded: {name}"
        for name in expected.get("tools_called", [])
        if name not in succeeded
    ]

    replies = "\n".join(observed["replies"]).casefold()
    failures += [
        f"no reply includes: {text}"
        for text in expected.get("reply_includes", [])
        if text.casefold() not in replies
    ]
    return failures


# --- Running: play a conversation and record what happened ---


def read_lines(path: Path) -> list:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@contextlib.contextmanager
def fixed_clock(moment: datetime):
    """Make the agent believe it is `moment`, in the calendar and in the system prompt."""
    real_clock, real_prompt = tools.clinic_now, agent.SYSTEM_PROMPT
    tools.clinic_now = lambda: moment
    try:
        agent.SYSTEM_PROMPT = prompts.build_system_prompt()  # it holds today's date
        yield
    finally:
        tools.clinic_now, agent.SYSTEM_PROMPT = real_clock, real_prompt


def run_case(case: dict) -> dict:
    """Play one conversation with temporary log files and record what happened."""
    observed = {
        "replies": [],
        "tool_calls": [],
        "seconds": [],
        "input_tokens": 0,
        "output_tokens": 0,
    }
    real_call_model, real_run_tool = agent.call_model, agent.run_tool
    real_logs = tools.LEADS_LOG, tools.HANDOFF_LOG

    def watched_call_model(messages):
        response = real_call_model(messages)
        observed["input_tokens"] += response.usage.input_tokens
        observed["output_tokens"] += response.usage.output_tokens
        return response

    def watched_run_tool(name, tool_input, conversation_id=None):
        output, is_error = real_run_tool(name, tool_input, conversation_id)
        observed["tool_calls"].append((name, is_error))
        return output, is_error

    with tempfile.TemporaryDirectory() as folder, fixed_clock(EVAL_NOW):
        tools.LEADS_LOG = Path(folder) / "leads.jsonl"
        tools.HANDOFF_LOG = Path(folder) / "handoffs.jsonl"
        agent.call_model, agent.run_tool = watched_call_model, watched_run_tool
        try:
            messages, conversation_id = [], uuid4().hex
            for text in case["lead_messages"]:
                start = time.perf_counter()
                with contextlib.redirect_stdout(io.StringIO()):  # hide the agent's logs
                    reply = agent.answer(messages, text, conversation_id)
                observed["seconds"].append(time.perf_counter() - start)
                observed["replies"].append(reply)
            observed["leads"] = read_lines(tools.LEADS_LOG)
            observed["handoffs"] = read_lines(tools.HANDOFF_LOG)
        finally:  # put everything back, even if the run is interrupted
            agent.call_model, agent.run_tool = real_call_model, real_run_tool
            tools.LEADS_LOG, tools.HANDOFF_LOG = real_logs
    return observed


# --- Report ---


def cost_of(observed: dict) -> float | None:
    if agent.MODEL not in PRICES:
        return None
    input_price, output_price = PRICES[agent.MODEL]
    return (
        observed["input_tokens"] * input_price + observed["output_tokens"] * output_price
    ) / 1_000_000


def p95(values: list) -> float:
    """95% of the values are at or below this one (nearest-rank method)."""
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]


def print_summary(results: list) -> None:
    """results: one (case, observed, failures) per run."""
    passed = sum(not failures for _, _, failures in results)
    print(f"\nSummary\n  Runs passed: {passed}/{len(results)}")

    made = wanted = correct = fields = 0
    for case, observed, _ in results:
        reasons = {handoff["reason"] for handoff in observed["handoffs"]}
        wanted += len(case["expected"]["handoffs"])
        made += len(reasons & set(case["expected"]["handoffs"]))
        if case["expected"]["lead"]:
            right, total = count_lead_fields(case["expected"]["lead"], observed["leads"])
            correct, fields = correct + right, fields + total
    if wanted:
        print(f"  Expected hand-offs made: {made}/{wanted}  (target: all)")
    if fields:
        print(f"  Lead fields correct: {correct}/{fields} = {correct / fields:.0%}  (target: 90%)")

    first = [observed["seconds"][0] for _, observed, _ in results]
    every = [seconds for _, observed, _ in results for seconds in observed["seconds"]]
    print(f"  First reply p95: {p95(first):.1f} s  (target: under 5 s)")
    print(f"  All replies p95: {p95(every):.1f} s")

    tokens_in = sum(observed["input_tokens"] for _, observed, _ in results)
    tokens_out = sum(observed["output_tokens"] for _, observed, _ in results)
    print(f"  Tokens: {tokens_in} in, {tokens_out} out")
    costs = [cost_of(observed) for _, observed, _ in results]
    if None in costs:
        print(f"  Cost: unknown, add the price of {agent.MODEL} to PRICES")
        return
    print(f"  Cost of this run: US$ {sum(costs):.4f}")
    with_lead = [cost_of(observed) for _, observed, _ in results if observed["leads"]]
    if with_lead:
        average = sum(with_lead) / len(with_lead)
        print(f"  Average cost of a conversation that saved a lead: US$ {average:.4f}")


def main(argv: list | None = None) -> int:
    """Return 0 if every run passed, 1 otherwise."""
    parser = argparse.ArgumentParser(description="Evaluate the agent (uses the real API).")
    parser.add_argument("--case", action="append", help="run only this case id (repeatable)")
    parser.add_argument("--repeat", type=int, default=1, help="runs per case (default: 1)")
    args = parser.parse_args(argv)

    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    if args.case:
        unknown = set(args.case) - {case["id"] for case in cases}
        if unknown:
            parser.error(f"unknown case: {', '.join(sorted(unknown))}")
        cases = [case for case in cases if case["id"] in args.case]
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")

    sys.stdout.reconfigure(errors="replace")  # an emoji must not crash a saved report
    print(f"Running {len(cases)} case(s) x {args.repeat} with {agent.MODEL} (real API)")
    print(f"Clinic clock fixed at {EVAL_NOW:%A %Y-%m-%d %H:%M}\n")

    results = []
    for case in cases:
        runs = []
        for _ in range(args.repeat):
            observed = run_case(case)
            runs.append((case, observed, score(case["expected"], observed)))
        results += runs

        passed = sum(not failures for _, _, failures in runs)
        label = "PASS" if passed == len(runs) else "FAIL"
        print(f"{label}  {passed}/{len(runs)}  {case['id']}")
        for number, (_, observed, failures) in enumerate(runs, start=1):
            if not failures:
                continue
            for failure in failures:
                print(f"      run {number}: {failure}")
            for lead_message, reply in zip(case["lead_messages"], observed["replies"]):
                print(f"        Lead: {lead_message}\n        Agent: {reply}")

    print_summary(results)
    return 0 if all(not failures for _, _, failures in results) else 1


if __name__ == "__main__":
    sys.exit(main())
