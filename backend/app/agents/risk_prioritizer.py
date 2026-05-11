import json
from datetime import date, datetime, timezone
from typing import Any

from app.graph.state import RegWatchState
from app.storage.database import record_compliance_score


SEVERITY_WEIGHTS = {
    "VIOLATION": 1.0,
    "AT_RISK": 0.7,
    "WATCH": 0.4,
    "CONFLICT": 0.6,
    "JURISDICTION_CONFLICT": 0.6,
    "CLEAR": 0.0,
    "UNANALYZED": 0.2,
}

TIER_THRESHOLDS = [
    ("CRITICAL", 0.85),
    ("HIGH", 0.65),
    ("MEDIUM", 0.4),
    ("LOW", 0.15),
    ("INFO", 0.0),
]

SCORE_DEDUCTIONS = {
    "CRITICAL": {"per_item": 20, "max": 40},
    "HIGH": {"per_item": 12, "max": 24},
    "MEDIUM": {"per_item": 5, "max": 15},
    "WATCH": {"per_item": 1, "max": 5},
    "CONFLICT": {"per_item": 8, "max": 16},
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_deadline(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        return None

    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None


def deadline_urgency(flag: dict[str, Any]) -> float:
    deadline = parse_deadline(flag.get("deadline"))
    if deadline is None:
        return 0.2 if flag_status(flag) not in {"CLEAR", "UNANALYZED"} else 0.0

    days_until_deadline = (deadline - utc_now().date()).days
    if days_until_deadline < 0:
        return 1.0
    if days_until_deadline <= 7:
        return 1.0
    if days_until_deadline <= 14:
        return 0.75
    if days_until_deadline <= 30:
        return 0.5
    return 0.25


def flag_status(flag: dict[str, Any]) -> str:
    status = str(flag.get("status") or flag.get("type") or "CLEAR").upper()
    if status == "JURISDICTION_CONFLICT":
        return "CONFLICT"
    return status


def severity_weight(flag: dict[str, Any]) -> float:
    status = flag_status(flag)
    if flag.get("type") == "JURISDICTION_CONFLICT" and status != "WATCH":
        status = "CONFLICT"
    return SEVERITY_WEIGHTS.get(status, 0.0)


def confidence(flag: dict[str, Any]) -> float:
    value = flag.get("confidence")
    if value is None:
        return 0.0
    return max(0.0, min(1.0, float(value)))


def risk_score(flag: dict[str, Any]) -> float:
    return round(
        (severity_weight(flag) * 0.5)
        + (deadline_urgency(flag) * 0.3)
        + (confidence(flag) * 0.2),
        4,
    )


def tier_for_score(score: float, flag: dict[str, Any]) -> str:
    if flag_status(flag) == "CLEAR":
        return "INFO"
    if flag_status(flag) == "WATCH":
        return "LOW" if score >= 0.15 else "INFO"
    for tier, threshold in TIER_THRESHOLDS:
        if score >= threshold:
            return tier
    return "INFO"


def normalize_flag(flag: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(flag)
    score = risk_score(normalized)
    tier = tier_for_score(score, normalized)
    normalized["risk_score"] = score
    normalized["priority"] = tier
    if normalized.get("type") == "JURISDICTION_CONFLICT" and normalized.get("status") != "WATCH":
        normalized["status"] = "CONFLICT"
    normalized.setdefault("title", build_title(normalized))
    normalized.setdefault("summary", normalized.get("conflict_summary") or normalized.get("reasoning"))
    normalized.setdefault("detected_at", utc_now().isoformat())
    normalized.setdefault("rule_reference", normalized.get("rule_a_reference") or normalized.get("rule_reference"))
    normalized.setdefault("confidence", confidence(normalized))
    return normalized


def build_title(flag: dict[str, Any]) -> str:
    if flag.get("type") == "JURISDICTION_CONFLICT":
        left = flag.get("rule_a_reference") or "Rule A"
        right = flag.get("rule_b_reference") or "Rule B"
        return f"Jurisdiction conflict: {left} vs {right}"
    return flag.get("title") or "Compliance flag"


def score_label(score: int) -> str:
    if score >= 85:
        return "Compliant"
    if score >= 65:
        return "Monitor"
    if score >= 40:
        return "At Risk"
    return "Critical"


def capped_deduction(count: int, tier: str) -> int:
    config = SCORE_DEDUCTIONS[tier]
    return min(count * config["per_item"], config["max"])


def compute_compliance_score(flags: list[dict[str, Any]]) -> dict[str, Any]:
    tier_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "WATCH": 0, "CONFLICT": 0}

    for flag in flags:
        if (
            flag.get("type") == "JURISDICTION_CONFLICT"
            and flag.get("status") != "WATCH"
        ) or flag_status(flag) == "CONFLICT":
            tier_counts["CONFLICT"] += 1

        priority = flag.get("priority")
        if priority in {"CRITICAL", "HIGH", "MEDIUM"}:
            tier_counts[priority] += 1
        elif flag_status(flag) == "WATCH":
            tier_counts["WATCH"] += 1

    total_deduction = sum(capped_deduction(count, tier) for tier, count in tier_counts.items())
    score = max(0, 100 - total_deduction)
    return {
        "score": score,
        "label": score_label(score),
        "delta": None,
        "explanation": build_score_explanation(tier_counts, total_deduction),
        "tier_counts": tier_counts,
    }


def build_score_explanation(tier_counts: dict[str, int], total_deduction: int) -> str:
    if total_deduction == 0:
        return "No score deductions were applied."

    parts = [f"{count} {tier.lower()} item(s)" for tier, count in tier_counts.items() if count]
    return f"Deducted {total_deduction} point(s) for " + ", ".join(parts) + "."


def run(state: RegWatchState) -> RegWatchState:
    combined_flags = list(state.get("flags", [])) + list(state.get("conflicts", []))
    prioritized_flags = sorted(
        (normalize_flag(flag) for flag in combined_flags),
        key=lambda flag: flag["risk_score"],
        reverse=True,
    )

    compliance_score = compute_compliance_score(prioritized_flags)
    calculated_at = utc_now().isoformat()
    compliance_score["calculated_at"] = calculated_at

    db_record = record_compliance_score(
        run_id=str(state.get("run_id", "")),
        company_name=state.get("company_context", {}).get("company_name"),
        score=compliance_score["score"],
        label=compliance_score["label"],
        calculated_at=calculated_at,
        details_json=json.dumps(
            {
                "tier_counts": compliance_score["tier_counts"],
                "flags": prioritized_flags,
            },
            default=str,
        ),
    )
    compliance_score["storage"] = db_record

    state["prioritized_flags"] = prioritized_flags
    state["flags"] = prioritized_flags
    state["compliance_score"] = compliance_score
    return state
