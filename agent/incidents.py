"""Incident rules in code: one per problem, severity from the numbers, page the lead on Sev 1."""
import re

from agent import safety

ALERT_ID = re.compile(r"\bALT-\d+\b", re.I)


async def production_alerts(tools) -> list[dict]:
    alerts = await tools.read("list_alerts", status="all")
    return [a for a in alerts if a["environment"] == "production"]


def active_incident_of(alert: dict) -> str | None:
    return next((i["incident_id"] for i in alert["incidents"] if i["status"] != "resolved"), None)


async def find_alert(tools, texts: list[str], service: str | None = None) -> dict | None:
    """The alert this conversation is about: named by ID, or the firing one on the service."""
    alerts = await production_alerts(tools)
    for text in reversed(texts):
        for alert_id in ALERT_ID.findall(text):
            for alert in alerts:
                if alert["alert_id"] == alert_id.upper():
                    return alert
    on_service = [a for a in alerts if a["service"] == service and a["status"] == "firing"]
    if len(on_service) == 1:
        return on_service[0]
    return None


async def page_lead_if_sev1(tools, turn, incident_id: str) -> None:
    incident = await tools.read("get_incident", incident_id=incident_id)
    if incident["severity"] != "Sev 1":
        return
    lead = (await tools.read("get_on_call"))["incident_lead"]
    if any((p["to"] or {}).get("employee_id") == lead["employee_id"] for p in incident["pages"]):
        return
    ok, _ = await tools.call("page_person", {
        "employee_id": lead["employee_id"], "incident_id": incident_id, "requested_by": turn.user,
        "message": f"Sev 1: {incident['title']} ({incident_id})"}, by="code")
    if ok:
        turn.done.append(f"Paged {lead['name']} (incident lead) for Sev 1.")


async def open_once(tools, state, turn, args: dict) -> tuple[bool, object]:
    """open_incident with the policy applied. The model supplies the words; code supplies the facts."""
    alert = await find_alert(tools, state.messages, args.get("service"))
    if alert is None and args.get("alert_id"):
        alert = await find_alert(tools, [args["alert_id"]])
    if alert is None and any(ALERT_ID.search(m) for m in state.messages):
        return False, "That is not a production alert. Staging problems never get an incident."

    service = alert["service"] if alert else args["service"]
    existing = active_incident_of(alert) if alert else None
    if not existing:
        active = await tools.read("list_incidents", status="active")
        existing = state.incident_id or next(
            (i["incident_id"] for i in active if i["service"] == service and i["environment"] == "production"), None)
    if existing:
        state.incident_id = existing
        return False, (f"{existing} is already open for this problem. Do not open another: add your findings to "
                       f"{existing} with update_incident.")

    health = await tools.read("service_health", environment="production")
    ok, result = await tools.call("open_incident", {
        "title": args["title"], "summary": args["summary"], "service": service,
        "severity": safety.severity_for(service, health), "requested_by": turn.user,
        "alert_id": alert["alert_id"] if alert else None})
    if ok:
        state.incident_id = result["incident_id"]
        turn.done.append(f"Opened {result['incident_id']} ({result['severity']}).")
        await page_lead_if_sev1(tools, turn, state.incident_id)
    return ok, result


async def may_page(tools, args: dict) -> str | None:
    """Policy 6. Returns why not, or None if the page is allowed."""
    incident = await tools.read("get_incident", incident_id=args["incident_id"])
    if incident["severity"] == "Sev 3":
        return "Sev 3 incidents get no paging."
    lead = (await tools.read("get_on_call"))["incident_lead"]["employee_id"]
    owners = {r["owner_id"] for r in await tools.read("service_health", environment="production")}
    if args["employee_id"] == lead and incident["severity"] == "Sev 1":
        return None
    if args["employee_id"] in owners:
        return None
    return "Only the owner of the service at fault, or the incident lead for a Sev 1, can be paged."


async def close_turn(tools, state, turn, reply: str, finished: bool) -> None:
    """Make sure the records are right even if the model skipped a step."""
    alert = await find_alert(tools, state.messages)
    if alert:
        state.incident_id = active_incident_of(alert)
        # Policy 3: a production alert being looked into must have an incident.
        if not state.incident_id and finished:
            await open_once(tools, state, turn, {
                "title": alert["title"], "summary": reply[:1500], "service": alert["service"],
                "alert_id": alert["alert_id"]})
            return
    if not state.incident_id:
        return
    incident = await tools.read("get_incident", incident_id=state.incident_id)
    health = await tools.read("service_health", environment="production")
    computed = safety.severity_for(incident["service"], health)
    args = {"incident_id": state.incident_id, "requested_by": turn.user, "note": f"Agent: {reply[:1500]}"}
    if incident["status"] == "open" and computed < int(incident["severity"][-1]):
        args["severity"] = computed                  # policy 3: correct a severity that is too low
    await tools.call("update_incident", args, by="code")
    await page_lead_if_sev1(tools, turn, state.incident_id)