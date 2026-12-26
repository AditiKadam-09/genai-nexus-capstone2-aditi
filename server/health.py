"""One compact health table for all services, with severity worked out from the policy.

Severity is arithmetic, so it is done here in code and not by the language model.
"""
from server.backend_bridge import backend


def severity_of(tier: int, error_pct: float, p95_ms: float, slo_p95_ms: float) -> int:
    """Section 2 of the severity policy, applied to the last-5-minute averages."""
    if tier == 1 and error_pct >= 10:
        return 1
    if error_pct >= 2 or p95_ms >= 2 * slo_p95_ms:
        return 2
    return 3


def _bad_minutes(points: list, limit: float) -> list:
    return [ts for ts, value in points if value >= limit]


def _metric(service: str, environment: str, metric: str, minutes: int) -> dict | None:
    try:
        return backend.query_metrics(service, environment, metric, minutes)
    except backend.BackendError:
        return None


def service_health(environment: str = "production", minutes: int = 60) -> list[dict]:
    rows = []
    for info in backend.list_services(environment):
        name = info["service"]
        data = {m: _metric(name, environment, m, minutes)
                for m in ("latency_p95_ms", "error_rate_pct", "throughput_rpm")}
        if any(value is None for value in data.values()):
            continue
        latency, errors, traffic = (data[m]["summary"] for m in
                                    ("latency_p95_ms", "error_rate_pct", "throughput_rpm"))
        usual_latency = latency["avg_same_window_24h_earlier"] or info["slo_p95_ms"]
        usual_errors = errors["avg_same_window_24h_earlier"] or 0.3
        usual_traffic = traffic["avg_same_window_24h_earlier"] or traffic["avg_last_5_minutes"]

        # "Abnormal" means well above the same time yesterday, so we can say when it started.
        slow = _bad_minutes(data["latency_p95_ms"]["points"], 1.5 * usual_latency)
        failing = _bad_minutes(data["error_rate_pct"]["points"], max(3 * usual_errors, 0.8))
        bad = sorted(set(slow) | set(failing))
        rows.append({
            "service": name,
            "tier": info["tier"],
            "severity_now": severity_of(info["tier"], errors["avg_last_5_minutes"],
                                        latency["avg_last_5_minutes"], info["slo_p95_ms"]),
            "p95_ms": latency["avg_last_5_minutes"],
            "p95_slo_ms": info["slo_p95_ms"],
            "p95_yesterday_ms": usual_latency,
            "p95_max_ms": latency["max"],
            "error_pct": errors["avg_last_5_minutes"],
            "error_pct_max": errors["max"],
            "traffic_vs_yesterday": round(traffic["avg_last_5_minutes"] / usual_traffic, 2) if usual_traffic else None,
            "abnormal_from": bad[0] if len(bad) >= 2 else None,
            "abnormal_until": bad[-1] if len(bad) >= 2 else None,
            "depends_on": info["depends_on"],
            "owner_id": (info["owner"] or {}).get("employee_id"),
            "owner_name": (info["owner"] or {}).get("name"),
            "live_deployment_id": info["live_deployment_id"],
            "replicas": info["replicas"],
        })
    return rows