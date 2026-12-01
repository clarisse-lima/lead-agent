"""Shared setup. The tests never read .env, call the real API or touch your log files."""

import json
import os
from datetime import datetime

import dotenv
import pytest

# This runs before the project is imported: agent.py loads .env and creates a client on import.
dotenv.load_dotenv = lambda *args, **kwargs: False
os.environ["ANTHROPIC_API_KEY"] = "fake-key-for-tests"
for variable in ("MODEL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL"):
    os.environ.pop(variable, None)

import anthropic  # noqa: E402
import httpx2  # noqa: E402  (the HTTP library the Anthropic SDK is built on)

import agent  # noqa: E402
import tools  # noqa: E402


class FakeModel:
    """Stands in for the API: plays scripted responses and keeps what the agent sent.

    Only the network is faked. The real SDK still builds the requests and reads the responses.
    """

    def __init__(self):
        self.script = []  # responses still to be played, in order
        self.requests = []  # request bodies the agent sent
        self.unexpected_calls = 0

    def says(self, text: str, stop_reason: str = "end_turn") -> None:
        self.responds([{"type": "text", "text": text}], stop_reason)

    def uses(self, name: str, tool_input: dict) -> None:
        block_id = f"toolu_{len(self.script) + len(self.requests)}"
        block = {"type": "tool_use", "id": block_id, "name": name, "input": tool_input}
        self.responds([block], "tool_use")

    def responds(self, content: list, stop_reason: str) -> None:
        body = {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "test-model",
            "content": content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 1000, "output_tokens": 100},
        }
        self.script.append((200, body))

    def fails(self, status: int) -> None:
        error = {"type": "error", "error": {"type": "api_error", "message": "test error"}}
        self.script.append((status, error))

    def handle(self, request):
        self.requests.append(json.loads(request.content))
        if not self.script:  # reported after the test: the agent would swallow an error here
            self.unexpected_calls += 1
            return httpx2.Response(500, json={})
        status, body = self.script.pop(0)
        return httpx2.Response(status, json=body)


@pytest.fixture(autouse=True)  # autouse: no test can reach the real API by accident
def model(monkeypatch):
    fake = FakeModel()
    transport = httpx2.MockTransport(fake.handle)
    client = anthropic.Anthropic(
        api_key="fake-key-for-tests",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(transport=transport),
    )
    monkeypatch.setattr(agent, "client", client)
    yield fake
    assert fake.unexpected_calls == 0, "the agent called the model more times than scripted"
    assert not fake.script, "the test scripted responses the agent never asked for"


@pytest.fixture(autouse=True)
def temporary_logs(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "LEADS_LOG", tmp_path / "leads.jsonl")
    monkeypatch.setattr(tools, "HANDOFF_LOG", tmp_path / "handoffs.jsonl")


@pytest.fixture
def handoffs():
    """Call it to read the hand-offs recorded so far."""

    def read() -> list:
        if not tools.HANDOFF_LOG.exists():
            return []
        lines = tools.HANDOFF_LOG.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    return read


@pytest.fixture
def set_clock(monkeypatch):
    """Call it with "2030-01-07T08:00" to choose the time at the clinic."""

    def set_to(moment: str) -> None:
        fixed = datetime.fromisoformat(moment).replace(tzinfo=tools.CLINIC_TIMEZONE)
        monkeypatch.setattr(tools, "clinic_now", lambda: fixed)

    return set_to
