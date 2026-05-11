import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

from app.graph.state import RegWatchState
from app.services.llm_client import create_chat_completion
from app.storage.database import get_risk_fingerprint, record_risk_fingerprint


FINGERPRINT_AXES = [
    "financial_reporting",
    "data_privacy",
    "aml_kyc",
    "consumer_protection",
    "market_conduct",
    "cross_border_tax",
]

SAFE_DEFAULT_SCORE = 50


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def profile_hash(company_context: dict[str, Any], flags: list[dict[str, Any]]) -> str:
    stable_context = {
        "company_name": company_context.get("company_name"),
        "industry": company_context.get("industry"),
        "regions": sorted(company_context.get("regions", [])),
        "size": company_context.get("size"),
        "applicable_regulators": sorted(company_context.get("applicable_regulators", [])),
        "risk_appetite": company_context.get("risk_appetite"),
        "flags_hash": hashlib.md5(json.dumps([f.get("id") for f in flags], sort_keys=True).encode()).hexdigest(),
    }
    payload = json.dumps(stable_context, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_messages(company_context: dict[str, Any], flags: list[dict[str, Any]]) -> list[dict[str, str]]:
    flags_summary = [{"rule": f.get("rule_reference"), "status": f.get("status"), "priority": f.get("priority")} for f in flags]
    return [
        {
            "role": "system",
            "content": (
                "You score company compliance exposure. Return only valid JSON with exactly these keys: "
                "financial_reporting, data_privacy, aml_kyc, consumer_protection, market_conduct, cross_border_tax. "
                "Every value must be an integer from 0 to 100. Higher score means higher risk exposure in that area based on recent flags."
            ),
        },
        {
            "role": "user",
            "content": (
                "Score this company profile across the six compliance risk axes based on their profile and the detected compliance flags.\n\n"
                f"CompanyContext:\n{json.dumps(company_context, indent=2, default=str)}\n\n"
                f"Detected Flags:\n{json.dumps(flags_summary, indent=2, default=str)}"
            ),
        },
    ]


def extract_json(content: str) -> dict[str, Any]:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)
        if not match:
            return {}
        try:
            payload = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}

    return payload if isinstance(payload, dict) else {}


def normalize_fingerprint(payload: dict[str, Any]) -> dict[str, int]:
    fingerprint = {}
    for axis in FINGERPRINT_AXES:
        value = payload.get(axis)
        if isinstance(value, bool):
            fingerprint[axis] = SAFE_DEFAULT_SCORE
            continue
        try:
            score = int(value)
        except (TypeError, ValueError):
            fingerprint[axis] = SAFE_DEFAULT_SCORE
            continue

        fingerprint[axis] = score if 0 <= score <= 100 else SAFE_DEFAULT_SCORE
    return fingerprint


def dominant_risk_area(fingerprint: dict[str, int]) -> str:
    return max(FINGERPRINT_AXES, key=lambda axis: fingerprint.get(axis, SAFE_DEFAULT_SCORE))


def cached_fingerprint(row) -> dict[str, Any]:
    scores = json.loads(row["fingerprint_json"])
    return {
        **scores,
        "dominant_risk_area": row["dominant_risk_area"],
        "calculated_at": row["calculated_at"],
        "cached": True,
    }


def generate_fingerprint(company_context: dict[str, Any], flags: list[dict[str, Any]]) -> dict[str, int]:
    response = create_chat_completion(
        messages=build_messages(company_context, flags),
        temperature=0,
    )
    content = response.choices[0].message.content or ""
    return normalize_fingerprint(extract_json(content))


def run(state: RegWatchState) -> RegWatchState:
    company_context = state.get("company_context", {})
    flags = state.get("prioritized_flags", [])
    fingerprint_hash = profile_hash(company_context, flags)
    cached = get_risk_fingerprint(fingerprint_hash)
    if cached:
        state["risk_fingerprint"] = cached_fingerprint(cached)
        return state

    try:
        fingerprint = generate_fingerprint(company_context, flags)
    except Exception as error:
        state.setdefault("errors", []).append(f"Risk fingerprint LLM call failed: {error}")
        fingerprint = {axis: SAFE_DEFAULT_SCORE for axis in FINGERPRINT_AXES}

    dominant_area = dominant_risk_area(fingerprint)
    calculated_at = utc_now()
    record = record_risk_fingerprint(
        profile_hash=fingerprint_hash,
        company_name=company_context.get("company_name"),
        fingerprint_json=json.dumps(fingerprint, sort_keys=True),
        dominant_risk_area=dominant_area,
        calculated_at=calculated_at,
    )

    state["risk_fingerprint"] = {
        **fingerprint,
        "dominant_risk_area": dominant_area,
        "calculated_at": calculated_at,
        "cached": False,
        "storage": record,
    }
    return state
