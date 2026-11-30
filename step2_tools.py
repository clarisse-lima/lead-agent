"""Step 2: declare one tool and watch the model ask for it.

Nothing is executed here. The model only returns a request (a `tool_use` block).
Running the function and sending the result back comes in step 3.
"""

import os
from datetime import date

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()  # reads ANTHROPIC_API_KEY (and MODEL, if set) from the .env file

client = Anthropic()  # picks up ANTHROPIC_API_KEY from the environment
MODEL = os.getenv("MODEL", "claude-sonnet-5-5")

SYSTEM_PROMPT = (
    "You are the first-contact assistant of Sorriso Bom, a fictional dental clinic. "
    "Reply in Brazilian Portuguese, in short WhatsApp-style messages. "
    "Be warm and direct. Never invent prices. "
    # The model has no clock: without this it cannot turn "tomorrow" into a date.
    f"Today is {date.today():%A, %Y-%m-%d}."
)

# A tool is only a description. The model reads it to decide when to ask for it
# and which arguments to send.
CHECK_AVAILABILITY = {
    "name": "check_availability",
    "description": (
        "Return the open appointment slots of Sorriso Bom for one day. "
        "Use it when the lead asks about free times or wants to book on a given day. "
        "Never state available times without calling this tool."
    ),
    "input_schema": {  # JSON Schema of the arguments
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


def ask(user_message: str) -> None:
    """Send one message with the tool declared and show every block that comes back."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        tools=[CHECK_AVAILABILITY],
        messages=[{"role": "user", "content": user_message}],
    )

    usage = response.usage
    print(f"[tokens: in={usage.input_tokens} out={usage.output_tokens} | stop={response.stop_reason}]")

    for block in response.content:
        if block.type == "text":
            print(f"text: {block.text}")
        elif block.type == "tool_use":
            print(f"tool_use: name={block.name} input={block.input} id={block.id}")
        else:
            print(f"({block.type} block)")


if __name__ == "__main__":
    # One message that needs the calendar and one that does not.
    for message in ("Oi, tem horário amanhã?", "Oi, vocês fazem clareamento?"):
        print(f"\nLead: {message}")
        ask(message)
