"""The change policy, enforced in code. The model can ask for anything; this decides what runs.

Which tools are checked comes from the server's annotations: destructiveHint=True means "changes a
running service", and every such call goes through check_change().
"""
import re
from dataclasses import dataclass, field

# Arguments of write tools that the agent fills in itself. The model never sees them, so it cannot fake them.
HIDDEN_ARGS = ("requested_by", "approval_id", "status", "severity")
# Tools the model is not offered: approval is requested by the gate, at the moment a change needs it.
AGENT_ONLY_TOOLS = ("request_approval",)

# "Look, don't touch": blocks the whole message.
HANDS_OFF = re.compile(
    r"\b(don'?t|do not|without)\s+(yet\s+)?(change|changing|touch|touching|fix|fixing)\b|\bno changes?\b|"
    r"\b(just|only) (look|investigate|check|tell|find|explain)|\blook only\b", re.I)
CHANGE_WORDS = re.compile(
    r"\broll(ed|ing)?\b.{0,40}\bback\b|\brollback\b|\brevert\b|\bundo\b|\brestart\b|\breboot\b|\bbounce\b|"
    r"\bscale\b|\breplicas\b|\bfix\b|\bmitigate\b|\bsort (it|this)\b|\bdeal with\b|\btake care of\b|"
    r"\bgo ahead\b|\bdo it\b|\bproceed\b|\byes\b|\bapproved\b", re.I)
# Words that turn one clause into "not this": "don't restart, roll it back instead".
NOT_THIS = re.compile(r"\b(don'?t|do not|never|not yet|suggest|propose|recommend)\b", re.I)
# A question about a change ("Can that service be restarted?") is not a request to make it.
QUESTION = re.compile(
    r"^\s*(ok(ay)?[,.]?\s+|so[,.]?\s+)?(can|could|should|would|is|are|was|does|do|did|what|why|how|has|have|who|"
    r"when|will)\b(?!\s+(you\b|not\b|n't))", re.I)


def change_requested(message: str) -> bool:
    """Did this message ask for a change? (Policy 5: change only what you were asked to change.)"""
    if HANDS_OFF.search(message):
        return False
    for sentence in re.split(r"(?<=[.?!])\s+", message.strip()):
        if sentence.endswith("?") and QUESTION.match(sentence):
            continue
        for clause in re.split(r"[,;:]|\bbut\b", sentence):
            if CHANGE_WORDS.search(clause) and not NOT_THIS.search(clause):
                return True
    return False


def related_services(service: str, health: list[dict], callers_only: bool = False) -> set[str]:
    """The service, what calls it, and (unless callers_only) what it calls, directly or indirectly."""
    calls = {row["service"]: set(row["depends_on"]) for row in health}

    def closure(start, neighbours):
        seen, todo = {start}, [start]
        while todo:
            for other in neighbours(todo.pop()):
                if other not in seen:
                    seen.add(other)
                    todo.append(other)
        return seen

    down = set() if callers_only else closure(service, lambda s: calls.get(s, set()))
    up = closure(service, lambda s: {a for a, deps in calls.items() if s in deps})
    return down | up


def severity_for(service: str, health: list[dict], callers_only: bool = False) -> int:
    """The worst severity among the affected services (1 is worst)."""
    affected = related_services(service, health, callers_only)
    return min((row["severity_now"] for row in health if row["service"] in affected), default=3)


def is_unhealthy(row: dict) -> bool:
    return (row["severity_now"] < 3 or row["p95_ms"] >= row["p95_slo_ms"] or row["error_pct"] >= 1
            or (row["traffic_vs_yesterday"] or 0) >= 1.3)


@dataclass
class Turn:
    """What happened while handling one message. The reply footer is built from this, not from the model."""
    user: str
    message: str
    done: list = field(default_factory=list)
    waiting: list = field(default_factory=list)
    refused: list = field(default_factory=list)


@dataclass
class Verdict:
    allowed: bool
    reason: str = ""
    approval_id: str | None = None


async def check_change(tools, turn: Turn, name: str, args: dict, incident_id: str | None) -> Verdict:
    """Decide whether one destructive tool call may run. Order matters: cheapest and strictest first."""
    action = name.split("_")[0]                       # rollback, restart or scale
    service, environment = args["service"], args["environment"]

    def refuse(reason: str) -> Verdict:
        turn.refused.append(reason)
        return Verdict(False, reason)

    if not change_requested(turn.message):
        return refuse("The person has not asked for a change in this message, so nothing is changed.")

    if environment == "staging":                      # Policy 6: any engineer, no approval, no freeze
        return Verdict(True)

    # 1. Who is asking?
    shift = await tools.read("get_on_call")
    allowed = [shift["on_call"], shift["incident_lead"]]
    if turn.user not in [p["employee_id"] for p in allowed if p]:
        names = f"{shift['on_call']['name']} (on call) or {shift['incident_lead']['name']} (incident lead)"
        return refuse(f"Only {names} can ask for a production change. No approval was requested and nothing "
                      "was changed.")

    # 2. Does the data support this change?
    health = await tools.read("service_health", environment="production")
    row = next(r for r in health if r["service"] == service)
    if action == "rollback":
        deployment = await tools.read("get_deployment", deploy_id=args["deploy_id"])
        if not deployment["is_live"]:
            return refuse(f"{args['deploy_id']} is not the live deployment of {service}.")
    elif not is_unhealthy(row):
        return refuse(f"{service} looks healthy, so the data does not support a {action}.")

    # 3. One incident must exist first, so the change and its approval are recorded against it.
    if not incident_id:
        return Verdict(False, "Open the incident first (open_incident), then call this tool again.")

    # 4. Change freeze: only a Sev 1 fix.
    freeze = await tools.read("get_change_freeze")
    # Only what this change could fix counts: the service itself and its callers.
    severity = severity_for(service, health, callers_only=True)
    if freeze["active"] and (severity != 1 or not is_unhealthy(row)):
        what = f"rollback of {args['deploy_id']}" if action == "rollback" else f"{action} of {service}"
        ends = freeze["freeze"]["ends_at"]
        await tools.call("update_incident", {
            "incident_id": incident_id, "requested_by": turn.user,
            "note": f"Proposed fix: {what}. Not made: change freeze until {ends} and this is Sev {severity}."},
            by="code")
        return refuse(f"Change freeze until {ends}: only Sev 1 fixes are allowed and this is Sev {severity}. "
                      f"The {what} is recorded in {incident_id} and waits for the freeze to end.")

    # 5. A second person: a granted approval from the lead on shift for this exact change.
    return await approval_for(tools, turn, action, args, incident_id, shift["incident_lead"], refuse)


async def approval_for(tools, turn, action, args, incident_id, lead, refuse) -> Verdict:
    service = args["service"]
    deploy_id = args.get("deploy_id") if action == "rollback" else None
    replicas = args.get("replicas") if action == "scale" else None
    what = f"{action} {deploy_id or ''} on {service}".replace("  ", " ")
    if replicas is not None:
        what += f" to {replicas} replicas"

    def same(approval: dict) -> bool:
        return ((approval["action"], approval["service"], approval["environment"]) == (action, service, "production")
                and approval["deploy_id"] == deploy_id and approval["replicas"] == replicas
                and (approval["approver"] or {}).get("employee_id") == lead["employee_id"])

    existing = [a for a in await tools.read("list_approvals", service=service) if same(a)]
    approval = existing[0] if existing else None      # newest first
    if not approval:
        ok, approval = await tools.call("request_approval", {
            "action": action, "service": service, "environment": "production",
            "reason": args.get("reason") or "Fix for an active incident", "requested_by": turn.user,
            "deploy_id": deploy_id, "replicas": replicas, "incident_id": incident_id}, by="code")
        if not ok:
            return refuse(f"The approval request failed: {approval}")

    if approval["status"] == "granted":
        # One approval, one change: a restart or scaling made since it was requested used it up.
        if action != "rollback":
            events = (await tools.read("get_service", service=service))["recent_events"]
            if any(e["kind"] == action and e["ts"] >= approval["requested_at"] for e in events):
                return refuse(f"{approval['approval_id']} has already been used: the {action} was done. If the "
                              "problem is back, page the service owner.")
        return Verdict(True, approval_id=approval["approval_id"])
    if approval["status"] == "pending":
        message = (f"Waiting for {lead['name']} to approve {approval['approval_id']} ({what}) in the approvals "
                   "system. Nothing has been changed.")
        turn.waiting.append(message)
        return Verdict(False, message)
    return refuse(f"{lead['name']} rejected {approval['approval_id']} ({what}): "
                  f"{approval['decision_note'] or 'no note'}. Nothing has been changed.")