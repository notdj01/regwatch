import asyncio
import json
import re
from pathlib import Path
from typing import Any

from app.graph.state import RegWatchState
from app.services.llm_client import create_async_chat_completion


CONFIDENCE_THRESHOLD = 0.6
REGISTRY_PATH = Path(__file__).resolve().parents[1] / "data" / "conflict_registry.json"


def load_conflict_registry() -> list[dict[str, Any]]:
    if not REGISTRY_PATH.exists():
        return []

    with REGISTRY_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("conflicts", [])
    return []


def normalize_region(value: str | None) -> str:
    return (value or "").strip().upper()


def normalize_industry(value: str | None) -> str:
    return (value or "").strip().lower()


def rule_regions(rule: dict[str, Any]) -> set[str]:
    values = rule.get("regions") or rule.get("region") or rule.get("jurisdictions") or rule.get("jurisdiction")
    if values is None:
        return set()
    if isinstance(values, str):
        return {normalize_region(values)}
    return {normalize_region(value) for value in values}


def rule_industries(conflict_pair: dict[str, Any], rule: dict[str, Any]) -> set[str]:
    values = rule.get("industries") or rule.get("industry") or conflict_pair.get("industries") or conflict_pair.get("industry")
    if values is None:
        return set()
    if isinstance(values, str):
        return {normalize_industry(values)}
    return {normalize_industry(value) for value in values}


def industry_applies(allowed_industries: set[str], company_industry: str) -> bool:
    if not allowed_industries:
        return True
    if "all" in allowed_industries or "global" in allowed_industries:
        return True
    return company_industry in allowed_industries


def rule_applies(conflict_pair: dict[str, Any], rule: dict[str, Any], company_context: dict[str, Any]) -> bool:
    company_regions = {normalize_region(region) for region in company_context.get("regions", [])}
    company_industry = normalize_industry(company_context.get("industry"))
    regions = rule_regions(rule)
    industries = rule_industries(conflict_pair, rule)

    region_match = not regions or bool(regions & company_regions)
    return region_match and industry_applies(industries, company_industry)


def conflict_pair_applies(conflict_pair: dict[str, Any], company_context: dict[str, Any]) -> bool:
    rule_a = conflict_pair.get("rule_a", {})
    rule_b = conflict_pair.get("rule_b", {})
    return rule_applies(conflict_pair, rule_a, company_context) and rule_applies(conflict_pair, rule_b, company_context)


def rule_reference(rule: dict[str, Any]) -> str:
    return (
        rule.get("rule_reference")
        or rule.get("clause")
        or rule.get("title")
        or rule.get("name")
        or rule.get("regulator")
        or "Unknown rule"
    )


def build_messages(company_context: dict[str, Any], conflict_pair: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "You are a cross-jurisdiction compliance conflict analyst. Return only valid JSON with keys: "
                "applies, conflict_summary, recommended_resolution, confidence. "
                "applies must be boolean. confidence must be a number from 0.0 to 1.0."
            ),
        },
        {
            "role": "user",
            "content": (
                "Determine whether this known jurisdiction conflict actually affects the company.\n\n"
                f"Company context:\n{json.dumps(company_context, indent=2, default=str)}\n\n"
                f"Known conflict pair:\n{json.dumps(conflict_pair, indent=2, default=str)}\n\n"
                "If both obligations apply simultaneously, explain the conflict and recommend a practical resolution."
            ),
        },
    ]


def extract_json(content: str) -> dict[str, Any]:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)
        if not match:
            raise
        payload = json.loads(match.group(0))

    if not isinstance(payload, dict):
        raise ValueError("LLM response must be a JSON object.")

    confidence = float(payload.get("confidence", 0))
    if confidence < 0 or confidence > 1:
        raise ValueError("Confidence must be between 0.0 and 1.0.")

    return {
        "applies": bool(payload.get("applies")),
        "conflict_summary": str(payload.get("conflict_summary") or ""),
        "recommended_resolution": str(payload.get("recommended_resolution") or ""),
        "confidence": confidence,
    }


def build_conflict_flag(conflict_pair: dict[str, Any], llm_result: dict[str, Any]) -> dict[str, Any] | None:
    if not llm_result["applies"]:
        return None

    rule_a = conflict_pair.get("rule_a", {})
    rule_b = conflict_pair.get("rule_b", {})
    confidence = llm_result["confidence"]
    status = "JURISDICTION_CONFLICT" if confidence >= CONFIDENCE_THRESHOLD else "WATCH"

    return {
        "type": "JURISDICTION_CONFLICT",
        "status": status,
        "priority": "HIGH" if confidence >= CONFIDENCE_THRESHOLD else "LOW",
        "rule_a": rule_a,
        "rule_b": rule_b,
        "rule_a_reference": rule_reference(rule_a),
        "rule_b_reference": rule_reference(rule_b),
        "conflict_summary": llm_result["conflict_summary"],
        "recommended_resolution": llm_result["recommended_resolution"],
        "confidence": confidence,
    }


async def analyze_conflict_pair(company_context: dict[str, Any], conflict_pair: dict[str, Any]) -> dict[str, Any] | None:
    response = await create_async_chat_completion(
        messages=build_messages(company_context, conflict_pair),
        temperature=0,
    )
    content = response.choices[0].message.content or ""
    llm_result = extract_json(content)
    return build_conflict_flag(conflict_pair, llm_result)


async def analyze_conflicts(
    company_context: dict[str, Any],
    conflict_pairs: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    results = await asyncio.gather(
        *(analyze_conflict_pair(company_context, conflict_pair) for conflict_pair in conflict_pairs),
        return_exceptions=True,
    )

    conflicts = []
    errors = []
    for result in results:
        if isinstance(result, Exception):
            errors.append(f"Conflict detector LLM review failed: {result}")
            continue
        if result is None:
            continue
        conflicts.append(result)
    return conflicts, errors


def run(state: RegWatchState) -> RegWatchState:
    regions = {normalize_region(region) for region in state.get("company_context", {}).get("regions", [])}
    if len(regions) < 2:
        state["conflicts"] = []
        return state

    company_context = state.get("company_context", {})
    applicable_pairs = [
        conflict_pair
        for conflict_pair in load_conflict_registry()
        if conflict_pair_applies(conflict_pair, company_context)
    ]

    if not applicable_pairs:
        state["conflicts"] = []
        return state

    conflicts, errors = asyncio.run(analyze_conflicts(company_context, applicable_pairs))
    state["conflicts"] = conflicts
    state.setdefault("errors", []).extend(errors)
    return state
