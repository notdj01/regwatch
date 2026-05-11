import asyncio
import json
import re
from datetime import datetime, timezone
from typing import Any

from app.graph.state import RegWatchState
from app.services.llm_client import create_async_chat_completion


VALID_STATUSES = {"VIOLATION", "AT_RISK", "WATCH", "CLEAR"}
STATUS_PRIORITY = {
    "VIOLATION": "HIGH",
    "AT_RISK": "MEDIUM",
    "WATCH": "LOW",
    "CLEAR": "INFO",
    "UNANALYZED": "INFO",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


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

    status = str(payload.get("status", "")).upper()
    confidence = float(payload.get("confidence"))
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid status: {status}")
    if confidence < 0 or confidence > 1:
        raise ValueError("Confidence must be between 0.0 and 1.0.")

    return {
        "status": status,
        "rule_reference": str(payload.get("rule_reference") or "Unspecified rule"),
        "confidence": confidence,
        "reasoning": str(payload.get("reasoning") or ""),
        "clause": str(payload.get("clause") or ""),
    }


def build_messages(company_context: dict[str, Any], item: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "You are a compliance violation checker. Return only valid JSON with keys: "
                "status, rule_reference, confidence, reasoning, clause. "
                "status must be one of VIOLATION, AT_RISK, WATCH, CLEAR. "
                "confidence must be a number from 0.0 to 1.0."
            ),
        },
        {
            "role": "user",
            "content": (
                "Assess this regulatory item against the company profile.\n\n"
                f"Company profile:\n{json.dumps(company_context, indent=2, default=str)}\n\n"
                f"Regulatory item:\n{json.dumps(item, indent=2, default=str)}\n\n"
                "Use VIOLATION only when the company appears currently non-compliant. "
                "Use AT_RISK when the company may become non-compliant or needs review. "
                "Use WATCH for monitoring-only items. Use CLEAR when no action is needed."
            ),
        },
    ]


async def analyze_item(index: int, company_context: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    messages = build_messages(company_context, item)
    last_error = None

    for _ in range(2):
        try:
            response = await create_async_chat_completion(messages=messages, temperature=0)
            content = response.choices[0].message.content or ""
            result = extract_json(content)
            return build_flag(index, item, result)
        except Exception as error:
            last_error = error

    warning = f"LLM violation analysis returned malformed output after retry: {last_error}"
    return build_unanalyzed_flag(index, item, warning)


def build_flag(index: int, item: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    status = result["status"]
    return {
        "id": f"flag-{index:03d}",
        "status": status,
        "priority": STATUS_PRIORITY[status],
        "regulator": item.get("regulator", "UNKNOWN"),
        "jurisdiction": item.get("jurisdiction", "UNKNOWN"),
        "rule_reference": result["rule_reference"],
        "title": item.get("title", "Regulatory item"),
        "summary": result["reasoning"],
        "reasoning": result["reasoning"],
        "clause": result["clause"],
        "remediation": [],
        "deadline": None,
        "confidence": result["confidence"],
        "source_url": item.get("url", "https://example.com"),
        "detected_at": utc_now(),
    }


def build_unanalyzed_flag(index: int, item: dict[str, Any], warning: str) -> dict[str, Any]:
    return {
        "id": f"flag-{index:03d}",
        "status": "UNANALYZED",
        "priority": STATUS_PRIORITY["UNANALYZED"],
        "regulator": item.get("regulator", "UNKNOWN"),
        "jurisdiction": item.get("jurisdiction", "UNKNOWN"),
        "rule_reference": None,
        "title": item.get("title", "Regulatory item"),
        "summary": warning,
        "reasoning": warning,
        "clause": None,
        "remediation": [],
        "deadline": None,
        "confidence": None,
        "source_url": item.get("url", "https://example.com"),
        "detected_at": utc_now(),
        "warning": warning,
    }


async def analyze_all(company_context: dict[str, Any], items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return await asyncio.gather(
        *(analyze_item(index, company_context, item) for index, item in enumerate(items, start=1))
    )


def run(state: RegWatchState) -> RegWatchState:
    relevant_items = state.get("relevant_items", [])
    if not relevant_items:
        state["flags"] = []
        return state

    flags = asyncio.run(analyze_all(state.get("company_context", {}), relevant_items))
    for flag in flags:
        if flag.get("warning"):
            state.setdefault("errors", []).append(f"{flag['id']}: {flag['warning']}")
    state["flags"] = flags
    return state
