"""Step 1 of the agent loop: a single call to Claude. Message in, response out.

No tools and no memory yet. The goal is to see exactly what goes to the model
and what comes back.
"""

import os

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()  # reads ANTHROPIC_API_KEY (and MODEL, if set) from the .env file

client = Anthropic()  # picks up ANTHROPIC_API_KEY from the environment
MODEL = os.getenv("MODEL", "claude-sonnet-5-5")

SYSTEM_PROMPT = (
    "You are the first-contact assistant of Sorriso Bom, a fictional dental clinic. "
    "Reply in Brazilian Portuguese, in short WhatsApp-style messages. "
    "Be warm and direct. Never invent prices."
)


def ask(user_message: str) -> str:
    """Send one message to Claude and return the text of its reply."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=500,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    # Production habit from day one: always look at what each call costs.
    usage = response.usage
    print(f"[tokens: in={usage.input_tokens} out={usage.output_tokens} | stop={response.stop_reason}]")
    print([block.type for block in response.content])
    for block in response.content:
        if block.type == "text":
            return block.text


if __name__ == "__main__":
    print(ask("Oi, queria saber o preço do clareamento"))
