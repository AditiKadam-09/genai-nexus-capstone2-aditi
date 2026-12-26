"""python run_tasks.py <tasks> <results>"""
import json
import sys

from agent.core import respond


def main(tasks_path: str, results_path: str) -> None:
    with open(tasks_path, encoding="utf-8") as fh:
        tasks = json.load(fh)
    results = []
    for task in tasks:
        replies = []
        for message in task["messages"]:
            try:
                replies.append(respond(task["id"], message["user"], message["text"]))
            except Exception as exc:          # one failure must not lose the other replies
                replies.append(f"Error: {type(exc).__name__}: {exc}")
        results.append({"id": task["id"], "replies": replies})
        with open(results_path, "w", encoding="utf-8") as fh:
            json.dump(results, fh, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])