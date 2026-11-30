"""Step 4: the agent loop, as a terminal chat.

For each lead message: call the model, run the tools it asks for, send the
results back, and repeat until it gives a final answer.
"""

import os
from uuid import uuid4

import anthropic
from dotenv import load_dotenv

from prompts import build_system_prompt
from tools import AGENT_FAILURE, TOOLS, record_handoff, run_tool

load_dotenv()  # reads ANTHROPIC_API_KEY (and MODEL, if set) from the .env file

client = anthropic.Anthropic()  # picks up ANTHROPIC_API_KEY from the environment
MODEL = os.getenv("MODEL", "claude-sonnet-5-5")
MAX_TOKENS = 16000  # a ceiling, not a target: thinking and reply share it
MAX_MODEL_CALLS = 5  # per lead message: stops a runaway loop and its cost
EXIT_WORDS = {"sair", "exit"}

SYSTEM_PROMPT = build_system_prompt()  # built once, so it stays the same in a chat

# Fixed texts, written by us: they are used exactly when the model cannot be relied on.
FALLBACK_REPLY = "Vou pedir para alguém da equipe te responder, tá?"
NOT_SAVED_REPLY = (
    "Desculpa, não consegui registrar sua mensagem agora. "
    "Pode tentar de novo em alguns minutos?"
)
MEDIA_REPLY = (
    "Por aqui ainda não consigo ouvir áudios nem ver imagens. Pode me escrever? "
    "Se for algo grave (inchaço no rosto, febre, sangramento que não para, pancada no rosto "
    "ou dificuldade para respirar ou engolir), procure um pronto-socorro agora ou ligue "
    "para o SAMU (192)."
)
# The terminal only carries text, so typing one of these simulates sending a file.
MEDIA_MARKERS = {"[audio]", "[áudio]", "[imagem]"}


class AgentFailure(Exception):
    """The model was reached but gave no reply that can be sent to the lead."""

    def __init__(self, why: str, keep_message: bool = True):
        super().__init__(why)
        self.keep_message = keep_message  # may the lead's message go to the history?


def call_model(messages: list):
    """One API call with the tools declared, logging tokens and stop reason."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        tools=TOOLS,
        messages=messages,
    )
    usage = response.usage
    print(f"[tokens: in={usage.input_tokens} out={usage.output_tokens} | stop={response.stop_reason}]")
    return response


def run_requested_tools(content: list, conversation_id: str) -> list:
    """Run every tool_use block and return one tool_result for each."""
    results = []
    for block in content:
        if block.type == "tool_use":
            output, is_error = run_tool(block.name, block.input, conversation_id)
            print(f"[tool {block.name} {block.input} -> {output}]")
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output,
                    "is_error": is_error,
                }
            )
    return results


def run_turn(messages: list, user_text: str, conversation_id: str) -> str:
    """Answer one lead message, using as many tool rounds as needed.

    The turn is built apart and added to `messages` only when it ends with a
    reply, so the history never keeps a tool request without its result.
    Raises AgentFailure when there is no reply to give.
    """
    turn = [{"role": "user", "content": user_text}]

    for _ in range(MAX_MODEL_CALLS):
        response = call_model(messages + turn)
        turn.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "tool_use":
            results = run_requested_tools(response.content, conversation_id)
            turn.append({"role": "user", "content": results})
            continue  # let the model read the results

        if response.stop_reason != "end_turn":
            # Refused or cut off: not something to send to a lead. A refused message
            # is left out of the history, or later calls could be refused too.
            raise AgentFailure(
                f"stop_reason={response.stop_reason}",
                keep_message=response.stop_reason != "refusal",
            )

        reply = "\n".join(block.text for block in response.content if block.type == "text")
        if not reply:
            raise AgentFailure("empty reply")
        messages.extend(turn)
        return reply

    raise AgentFailure(f"no final answer after {MAX_MODEL_CALLS} model calls")


def answer(messages: list, user_text: str, conversation_id: str) -> str:
    """Always return something to send: the agent's reply, or a fixed text."""
    if user_text.lower() in MEDIA_MARKERS:  # no model call: the answer never changes
        remember(messages, user_text, MEDIA_REPLY)
        return MEDIA_REPLY

    try:
        return run_turn(messages, user_text, conversation_id)
    except AgentFailure as failure:
        return fall_back(messages, user_text, str(failure), failure.keep_message)
    except anthropic.APIError as error:  # the SDK has already retried what it could
        # A rejected request (400) would be rejected again if kept in the history.
        keep_message = not isinstance(error, anthropic.BadRequestError)
        return fall_back(messages, user_text, f"{type(error).__name__}: {error}", keep_message)


def fall_back(messages: list, user_text: str, why: str, keep_message: bool) -> str:
    """Hand the conversation to a person without asking the model anything."""
    print(f"[agent failure: {why}]")
    try:
        record_handoff(
            AGENT_FAILURE,
            f"The agent could not reply ({why}). Lead's message: {user_text}",
        )
        reply = FALLBACK_REPLY
    except OSError as error:
        print(f"[hand-off NOT saved: {error}]")
        reply = NOT_SAVED_REPLY  # never promise a person who was not told

    if keep_message:
        remember(messages, user_text, reply)
    return reply


def remember(messages: list, user_text: str, reply: str) -> None:
    """Add a fixed reply to the history, so the next turn knows what was said."""
    messages.append({"role": "user", "content": user_text})
    messages.append({"role": "assistant", "content": reply})


def main() -> None:
    messages = []
    conversation_id = uuid4().hex  # one per chat, so a lead is updated, not duplicated
    print("Sorriso Bom agent. Type 'sair' to quit.")

    while True:
        try:
            user_text = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if user_text.lower() in EXIT_WORDS:
            break
        if not user_text:
            continue  # the API rejects empty messages

        print(f"Agent: {answer(messages, user_text, conversation_id)}")


if __name__ == "__main__":
    main()
