"""Step 4: the agent loop, as a terminal chat.

For each lead message: call the model, run the tools it asks for, send the
results back, and repeat until it gives a final answer.
"""

import os
from datetime import date

import anthropic
from dotenv import load_dotenv

from tools import CHECK_AVAILABILITY, run_tool

load_dotenv()  # reads ANTHROPIC_API_KEY (and MODEL, if set) from the .env file

client = anthropic.Anthropic()  # picks up ANTHROPIC_API_KEY from the environment
MODEL = os.getenv("MODEL", "claude-sonnet-5-5")
MAX_TOKENS = 16000  # a ceiling, not a target: thinking and reply share it
MAX_MODEL_CALLS = 5  # per lead message: stops a runaway loop and its cost
EXIT_WORDS = {"sair", "exit"}

SYSTEM_PROMPT = (
    "You are the first-contact assistant of Sorriso Bom, a fictional dental clinic. "
    "Reply in Brazilian Portuguese, in short WhatsApp-style messages. "
    "Be warm and direct. Never invent prices. "
    f"Today is {date.today():%A, %Y-%m-%d}."
)


def call_model(messages: list):
    """One API call with the tools declared, logging tokens and stop reason."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        tools=[CHECK_AVAILABILITY],
        messages=messages,
    )
    usage = response.usage
    print(f"[tokens: in={usage.input_tokens} out={usage.output_tokens} | stop={response.stop_reason}]")
    return response


def run_requested_tools(content: list) -> list:
    """Run every tool_use block and return one tool_result for each."""
    results = []
    for block in content:
        if block.type == "tool_use":
            output, is_error = run_tool(block.name, block.input)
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


def run_turn(messages: list, user_text: str) -> str | None:
    """Answer one lead message, using as many tool rounds as needed.

    The turn is built apart and added to `messages` only when it ends with a
    reply, so the history never keeps a tool request without its result.
    Returns None when there is no reply to give.
    """
    turn = [{"role": "user", "content": user_text}]

    for _ in range(MAX_MODEL_CALLS):
        response = call_model(messages + turn)
        turn.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "tool_use":
            turn.append({"role": "user", "content": run_requested_tools(response.content)})
            continue  # let the model read the results

        if response.stop_reason != "end_turn":
            return None  # refused or cut off: not something to send to a lead

        reply = "\n".join(block.text for block in response.content if block.type == "text")
        if not reply:
            return None
        messages.extend(turn)
        return reply

    print(f"[stopped after {MAX_MODEL_CALLS} model calls without a final answer]")
    return None


def main() -> None:
    messages = []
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

        try:
            reply = run_turn(messages, user_text)
        except anthropic.APIConnectionError:
            print("[network error: check your connection and send the message again]")
            continue
        except anthropic.APIStatusError as error:
            print(f"[API error {error.status_code}: {error.message}]")
            continue

        if reply is None:
            print("[no reply for this message; it was not saved to the history]")
        else:
            print(f"Agent: {reply}")


if __name__ == "__main__":
    main()
