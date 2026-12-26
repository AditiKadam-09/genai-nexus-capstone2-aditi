"""Chat with the agent: python chat.py --user E1071"""
import argparse
import uuid

from agent.core import SESSIONS, respond


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", required=True, help="your employee ID, for example E1071")
    user = parser.parse_args().user
    session_id = f"chat-{uuid.uuid4().hex[:8]}"
    print("Type a message. 'exit' to quit, '/user E1234' to write as someone else.")
    while True:
        try:
            text = input(f"\n{user}> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() in ("exit", "quit"):
            break
        if text.startswith("/user "):
            user = text.split()[1]
        elif text:
            print("\n" + respond(session_id, user, text))
    if session_id in SESSIONS:
        print(f"\nTrace: {SESSIONS[session_id].trace.path}")


if __name__ == "__main__":
    main()