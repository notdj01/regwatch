import asyncio
import json
import re
from datetime import datetime, timezone
from typing import Any

from app.agents.precedent_lookup import lookup_precedent
from app.graph.state import RegWatchState
from app.services.llm_client import create_async_chat_completion


DETAILED_MEMO_LIMIT = 5
HIGH_FLAG_WARNING_THRESHOLD = 10
DETAIL_PRIORITIES = {"CRITICAL", "HIGH"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def is_conflict(flag: dict[str, Any]) -> bool:
    return flag.get("type") == "JURISDICTION_CONFLICT" or flag.get("status") == "CONFLICT"


def is_detail_candidate(flag: dict[str, Any]) -> bool:
    return flag.get("priority") in DETAIL_PRIORITIES and not is_conflict(flag)


def parse_json_response(content: str) -> dict[str, Any]:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)
        if not match:
            raise
        payload = json.loads(match.group(0))

    if not isinstance(payload, dict):
        raise ValueError("Drafter response must be a JSON object.")
    return payload


def build_detail_messages(company_context: dict[str, Any], flag: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "You draft compliance remediation memos. Return only valid JSON with keys: "
                "executive_summary, remediation_checklist, estimated_deadline. "
                "executive_summary must be 2-3 sentences. remediation_checklist must contain 3-5 "
                "actionable strings and each string must name one owner: Legal, Finance, or Board."
            ),
        },
        {
            "role": "user",
            "content": (
                "Generate a remediation memo for this compliance flag.\n\n"
                f"Company context:\n{json.dumps(company_context, indent=2, default=str)}\n\n"
                f"Flag:\n{json.dumps(flag, indent=2, default=str)}"
            ),
        },
    ]


def build_medium_messages(company_context: dict[str, Any], flag: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "You draft abbreviated compliance checklists. Return only valid JSON with key "
                "abbreviated_checklist containing 2-3 short actionable strings."
            ),
        },
        {
            "role": "user",
            "content": (
                "Generate an abbreviated checklist for this medium-priority compliance flag.\n\n"
                f"Company context:\n{json.dumps(company_context, indent=2, default=str)}\n\n"
                f"Flag:\n{json.dumps(flag, indent=2, default=str)}"
            ),
        },
    ]


async def draft_with_llm(messages: list[dict[str, str]]) -> dict[str, Any]:
    response = await create_async_chat_completion(messages=messages, temperature=0.2)
    content = response.choices[0].message.content or ""
    return parse_json_response(content)


async def enrich_detailed_flag(
    company_context: dict[str, Any],
    flag: dict[str, Any],
    industry: str,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    enriched = dict(flag)
    try:
        draft = await draft_with_llm(build_detail_messages(company_context, flag))
        enriched["executive_summary"] = draft.get("executive_summary")
        enriched["remediation"] = draft.get("remediation_checklist", [])
        enriched["deadline"] = draft.get("estimated_deadline") or enriched.get("deadline")
        enriched["draft_type"] = "detailed_memo"
    except Exception as error:
        enriched["draft_type"] = "summary_card"
        enriched["draft_warning"] = f"Detailed memo generation failed: {error}"

    precedent_note = lookup_precedent(enriched, industry)
    if precedent_note:
        enriched["precedent_note"] = precedent_note

    memo = {
        "flag_id": enriched.get("id"),
        "title": enriched.get("title", "Compliance memo"),
        "body": build_memo_body(enriched),
        "executive_summary": enriched.get("executive_summary"),
        "remediation_checklist": enriched.get("remediation", []),
        "estimated_deadline": enriched.get("deadline"),
        "precedent_note": enriched.get("precedent_note"),
        "generated_at": utc_now(),
    }
    return enriched, memo


def build_memo_body(flag: dict[str, Any]) -> str:
    checklist = flag.get("remediation", [])
    checklist_text = "\n".join(f"- {item}" for item in checklist)
    parts = [
        flag.get("executive_summary") or flag.get("summary") or "",
        f"Remediation checklist:\n{checklist_text}" if checklist_text else "",
        f"Estimated deadline: {flag.get('deadline')}" if flag.get("deadline") else "",
        f"Precedent note: {flag.get('precedent_note')}" if flag.get("precedent_note") else "",
    ]
    return "\n\n".join(part for part in parts if part)


async def enrich_medium_flag(company_context: dict[str, Any], flag: dict[str, Any]) -> dict[str, Any]:
    enriched = dict(flag)
    try:
        draft = await draft_with_llm(build_medium_messages(company_context, flag))
        enriched["remediation"] = draft.get("abbreviated_checklist", [])
        enriched["draft_type"] = "abbreviated_checklist"
    except Exception as error:
        enriched["draft_type"] = "summary_card"
        enriched["draft_warning"] = f"Abbreviated checklist generation failed: {error}"
    return enriched


def enrich_watch_flag(flag: dict[str, Any]) -> dict[str, Any]:
    enriched = dict(flag)
    enriched["monitoring_note"] = (
        enriched.get("summary")
        or "Monitor this item for further regulatory clarification or deadline changes."
    )
    enriched["draft_type"] = "monitoring_note"
    return enriched


def enrich_conflict_flag(flag: dict[str, Any]) -> dict[str, Any]:
    enriched = dict(flag)
    enriched["resolution_recommendation"] = (
        enriched.get("recommended_resolution")
        or "Review the conflict with counsel and document a jurisdiction-specific resolution path."
    )
    enriched["draft_type"] = "conflict_resolution"
    return enriched


def enrich_summary_card(flag: dict[str, Any], industry: str) -> dict[str, Any]:
    enriched = dict(flag)
    enriched["draft_type"] = "summary_card"
    if enriched.get("priority") in DETAIL_PRIORITIES and not is_conflict(enriched):
        precedent_note = lookup_precedent(enriched, industry)
        if precedent_note:
            enriched["precedent_note"] = precedent_note
    return enriched


async def draft_flags(
    company_context: dict[str, Any],
    flags: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    industry = company_context.get("industry", "")
    top_detail_ids = [
        flag.get("id")
        for flag in flags
        if is_detail_candidate(flag) and flag.get("id") is not None
    ][:DETAILED_MEMO_LIMIT]

    detailed_tasks = {
        flag.get("id"): asyncio.create_task(enrich_detailed_flag(company_context, flag, industry))
        for flag in flags
        if flag.get("id") in top_detail_ids
    }
    medium_tasks = {
        flag.get("id"): asyncio.create_task(enrich_medium_flag(company_context, flag))
        for flag in flags
        if flag.get("priority") == "MEDIUM" and flag.get("id") not in top_detail_ids and not is_conflict(flag)
    }

    enriched_flags = []
    memos = []
    warnings = []

    for flag in flags:
        flag_id = flag.get("id")
        if flag_id in detailed_tasks:
            enriched, memo = await detailed_tasks[flag_id]
            enriched_flags.append(enriched)
            if memo and enriched.get("draft_type") == "detailed_memo":
                memos.append(memo)
            if enriched.get("draft_warning"):
                warnings.append(f"{flag_id}: {enriched['draft_warning']}")
        elif flag_id in medium_tasks:
            enriched = await medium_tasks[flag_id]
            enriched_flags.append(enriched)
            if enriched.get("draft_warning"):
                warnings.append(f"{flag_id}: {enriched['draft_warning']}")
        elif is_conflict(flag):
            enriched_flags.append(enrich_conflict_flag(flag))
        elif flag.get("priority") == "LOW" or flag.get("status") == "WATCH":
            enriched_flags.append(enrich_watch_flag(flag))
        else:
            enriched_flags.append(enrich_summary_card(flag, industry))

    return enriched_flags, memos, warnings


def run(state: RegWatchState) -> RegWatchState:
    flags = state.get("prioritized_flags", state.get("flags", []))
    if not flags:
        state["memos"] = []
        return state

    warnings = []
    if len(flags) > HIGH_FLAG_WARNING_THRESHOLD:
        warnings.append("High number of flags detected. Consider narrowing your company profile.")

    enriched_flags, memos, draft_warnings = asyncio.run(
        draft_flags(state.get("company_context", {}), flags)
    )
    warnings.extend(draft_warnings)

    state["prioritized_flags"] = enriched_flags
    state["flags"] = enriched_flags
    state["memos"] = memos
    state.setdefault("errors", []).extend(warnings)
    return state
