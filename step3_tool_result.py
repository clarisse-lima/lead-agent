"""Step 3: execute the tool the model asked for and send the result back.

Exactly one round: call the model, run its tool request, call the model again.
If it asks for another tool after that, we stop. The loop comes in step 4.
"""

import os
from datetime import date

from anthropic import Anthropic
from dotenv import load_dotenv

from tools import CHECK_AVAILABILITY, run_tool

load_dotenv()  # reads ANTHROPIC_API_KEY (and MODEL, if set) from the .env file

client = Anthropic()  # picks up ANTHROPIC_API_KEY from the environment
MODEL = os.getenv("MODEL", "claude-sonnet-5-5")

SYSTEM_PROMPT = (
    "You are the first-contact assistant of Sorriso Bom, a fictional dental clinic. "
    "Reply in Brazilian Portuguese, in short WhatsApp-style messages. "
    "Be warm and direct. Never invent prices. "
    f"Today is {date.today():%A, %Y-%m-%d}."
)


def call_model(messages: list):
    """One API call with the tool declared, logging tokens and stop reason."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        tools=[CHECK_AVAILABILITY],
        messages=messages,
    )
    usage = response.usage
    print(f"[tokens: in={usage.input_tokens} out={usage.output_tokens} | stop={response.stop_reason}]")
    return response


def print_text(response) -> None:
    for block in response.content:
        if block.type == "text":
            print(f"Agent: {block.text}")


def ask(user_message: str) -> None:
    messages = [{"role": "user", "content": user_message}]
    response = call_model(messages)

    if response.stop_reason != "tool_use":
        print_text(response)  # no tool needed: this is already the answer
        return

    # 1. Keep the model's request in the history, with every block, unchanged.
    messages.append({"role": "assistant", "content": response.content})

    # 2. Run each request. The model may ask for more than one at once.
    results = []
    for block in response.content:
        if block.type == "tool_use":
            content, is_error = run_tool(block.name, block.input)
            print(f"[tool {block.name} {block.input} -> {content}]")
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,  # links this result to that request
                    "content": content,
                    "is_error": is_error,
                }
            )

    # 3. All results go back together, in a single "user" message.
    messages.append({"role": "user", "content": results})

    # 4. Second call: now the model can answer with real data.
    response = call_model(messages)
    print_text(response)
    if response.stop_reason == "tool_use":
        print("[the model asked for another tool: step 4 adds the loop]")


if __name__ == "__main__":
    message = "Oi, tem horário amanhã?"
    print(f"Lead: {message}")
    ask(message)
