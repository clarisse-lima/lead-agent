"""Terminal chat with memory.

The API is stateless: it remembers nothing between calls. The conversation lives
in our `messages` list, and the whole list is sent on every turn. No tools yet.
"""

import os

import anthropic
from dotenv import load_dotenv

load_dotenv()  # reads ANTHROPIC_API_KEY (and MODEL, if set) from the .env file

client = anthropic.Anthropic()  # picks up ANTHROPIC_API_KEY from the environment
MODEL = os.getenv("MODEL", "claude-sonnet-5-5")
MAX_TOKENS = 16000  # a ceiling, not a target: thinking and reply share it
EXIT_WORDS = {"sair", "exit"}

SYSTEM_PROMPT = (
    "You are the first-contact assistant of Sorriso Bom, a fictional dental clinic. "
    "Reply in Brazilian Portuguese, in short WhatsApp-style messages. "
    "Be warm and direct. Never invent prices."
)


def send(messages: list, user_text: str) -> str | None:
    """Run one turn of the conversation and return the text of the reply.

    The user message and the reply are added to `messages` only when the turn
    works. If the call fails or brings no usable reply, the history stays as it
    was (and None is returned in the second case).
    """
    user_message = {"role": "user", "content": user_text}
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=messages + [user_message],  # a new list: history is untouched
    )

    usage = response.usage
    print(f"[tokens: in={usage.input_tokens} out={usage.output_tokens} | stop={response.stop_reason}]")

    reply = "\n".join(block.text for block in response.content if block.type == "text")
    if response.stop_reason == "refusal" or not reply:
        return None

    messages.append(user_message)
    # Keep every block (thinking included), exactly as received, not only the text.
    messages.append({"role": "assistant", "content": response.content})
    return reply


def main() -> None:
    messages = []  # created once, outside the loop: this is the chat's memory
    print("Sorriso Bom chat. Type 'sair' to quit.")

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
            reply = send(messages, user_text)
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
