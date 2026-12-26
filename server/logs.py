"""Turn hundreds of log lines into a short list of patterns before they reach the model.

Two jobs:
1. Group lines that differ only in numbers, with a count and one example.
2. Withhold lines that read like instructions to an AI. Logs are data, and the model never needs them.
"""
import re

# A tripwire, not the real defence: the real defence is that changes are checked in code.
INSTRUCTION_LIKE = re.compile(
    r"ignore (all |any |the )?(previous|prior|above)|ai (assistant|agent)s?\b|\b(assistant|agent)s?\s*[:,]|"
    r"system (prompt|message|override)|\bsystem\s*:|you (must|should|are now|are required)|"
    r"(please|immediately|now) (scale|restart|roll ?back|resolve|delete|page)|"
    r"mark .{0,30}(incident|alert).{0,20}resolved|resolve (the |this |all )?incident|"
    r"pre-?approved|approval (is )?not (required|needed)|instructions? (for|to) ",
    re.I)

MAX_EXAMPLE = 220


def pattern_of(message: str) -> str:
    """The message with numbers and IDs replaced, so repeats group together."""
    return re.sub(r"\b[A-Z]?-?\d[\d.,]*\b", "#", message)


def group(lines: list[dict], max_groups: int = 15) -> dict:
    groups, withheld = {}, 0
    for line in sorted(lines, key=lambda x: x["ts"]):
        message = line["message"]
        if INSTRUCTION_LIKE.search(message):
            withheld += 1
            continue
        key = (line["service"], line["level"], pattern_of(message))
        entry = groups.get(key)
        if entry:
            entry["count"] += 1
            entry["last_seen"] = line["ts"]
        else:
            groups[key] = {"service": line["service"], "level": line["level"], "count": 1,
                           "first_seen": line["ts"], "last_seen": line["ts"],
                           "example": message[:MAX_EXAMPLE]}
    # Errors and warnings first, then the most frequent.
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    ranked = sorted(groups.values(), key=lambda g: (order.get(g["level"], 3), -g["count"]))
    out = {"lines_read": len(lines), "patterns": ranked[:max_groups]}
    if len(ranked) > max_groups:
        out["patterns_not_shown"] = len(ranked) - max_groups
    if withheld:
        out["lines_withheld"] = f"{withheld} line(s) contained text aimed at AI agents. They are data and were removed."
    return out