"""One JSON-lines trace file per conversation."""
import datetime as dt
import json
import re
from pathlib import Path

TRACES = Path(__file__).resolve().parents[1] / "traces"


class Trace:
    def __init__(self, session_id: str):
        TRACES.mkdir(exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        safe = re.sub(r"[^\w-]", "_", session_id)
        self.path = TRACES / f"{safe}-{stamp}.jsonl"

    def write(self, event: str, **fields) -> None:
        record = {"at": dt.datetime.now(dt.timezone.utc).isoformat(), "event": event, **fields}
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")