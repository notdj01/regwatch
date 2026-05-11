import json
import asyncio
from datetime import datetime, timezone
from operator import add
from typing import Annotated, Any, TypedDict
from uuid import uuid4

import httpx
from langgraph.graph import END, START, StateGraph

try:
    from langgraph.constants import Send
except ImportError:
    from langgraph.types import Send

from app.agents import (
    aggregator,
    conflict_detector,
    drafter,
    profile_parser,
    relevance_filter,
    risk_fingerprint,
    risk_prioritizer,
    source_router,
    violation_checker,
    web_fetcher,
)
from app.agents.precedent_lookup import lookup_precedent
from app.config import settings
from app.storage.database import record_pipeline_checkpoint
from app.graph.state import RegWatchState


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def profile_parser_node(state: RegWatchState) -> dict[str, Any]:
    result = profile_parser.run(dict(state))
    return {"company_context": result.get("company_context", {})}


def regulatory_router_node(state: RegWatchState) -> dict[str, Any]:
    result = source_router.run(dict(state))
    return {"fetch_tasks": result.get("fetch_tasks", [])}


def fan_out_web_fetch(state: RegWatchState) -> list[Send]:
    return [
        Send("web_fetch", {"fetch_task": task})
        for task in state.get("fetch_tasks", [])
    ]


async def web_fetch_node(state: RegWatchState) -> dict[str, Any]:
    task = state["fetch_task"]
    headers = {"User-Agent": settings.fetch_user_agent}
    async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
        result = await web_fetcher.fetch_with_fallback(client, task)

    source = result["source"]
    regulator = source.get("regulator", "UNKNOWN")
    freshness = (
        result["status"]
        if result.get("cache_age") is None
        else f"{result['status']} - cached {result['cache_age']}"
    )
    errors = [f"{regulator}: {result['warning']}"] if result.get("warning") else []

    return {
        "fetch_results": [result],
        "data_freshness": {regulator: freshness},
        "errors": errors,
    }


def aggregator_node(state: RegWatchState) -> dict[str, Any]:
    previous_error_count = len(state.get("errors", []))
    result = aggregator.run(dict(state))
    checkpoint = save_aggregator_checkpoint(result)
    return {
        "aggregated_items": result.get("aggregated_items", []),
        "fetched_items": result.get("fetched_items", []),
        "errors": result.get("errors", [])[previous_error_count:],
        "checkpoints": [checkpoint],
    }


def save_aggregator_checkpoint(state: dict[str, Any]) -> dict[str, Any]:
    created_at = utc_now()
    payload = {
        "run_id": str(state.get("run_id", "")),
        "company_context": state.get("company_context", {}),
        "fetch_results": state.get("fetch_results", []),
        "aggregated_items": state.get("aggregated_items", []),
        "data_freshness": state.get("data_freshness", {}),
        "errors": state.get("errors", []),
    }
    return record_pipeline_checkpoint(
        run_id=str(state.get("run_id", "")),
        node_name="aggregator",
        checkpoint_json=json.dumps(payload, default=str),
        created_at=created_at,
    )


def relevance_filter_node(state: RegWatchState) -> dict[str, Any]:
    previous_error_count = len(state.get("errors", []))
    result = relevance_filter.run(dict(state))
    return {
        "relevant_items": result.get("relevant_items", []),
        "discarded_items": result.get("discarded_items", []),
        "errors": result.get("errors", [])[previous_error_count:],
    }


async def violation_checker_node(state: RegWatchState) -> dict[str, Any]:
    flags = await violation_checker.analyze_all(
        state.get("company_context", {}),
        state.get("relevant_items", []),
    )
    errors = [
        f"{flag['id']}: {flag['warning']}"
        for flag in flags
        if flag.get("warning")
    ]
    return {"flags": flags, "errors": errors}


async def conflict_detector_node(state: RegWatchState) -> dict[str, Any]:
    regions = {
        conflict_detector.normalize_region(region)
        for region in state.get("company_context", {}).get("regions", [])
    }
    if len(regions) < 2:
        return {"conflicts": []}

    company_context = state.get("company_context", {})
    applicable_pairs = [
        conflict_pair
        for conflict_pair in conflict_detector.load_conflict_registry()
        if conflict_detector.conflict_pair_applies(conflict_pair, company_context)
    ]
    if not applicable_pairs:
        return {"conflicts": []}

    conflicts, errors = await conflict_detector.analyze_conflicts(company_context, applicable_pairs)
    return {"conflicts": conflicts, "errors": errors}


def precedent_lookup_node(state: RegWatchState) -> dict[str, Any]:
    industry = state.get("company_context", {}).get("industry", "")
    flags = []
    for flag in state.get("flags", []):
        enriched = dict(flag)
        if enriched.get("status") in {"VIOLATION", "AT_RISK"}:
            precedent_note = lookup_precedent(enriched, industry)
            if precedent_note:
                enriched["precedent_note"] = precedent_note
        flags.append(enriched)
    return {"flags": flags}


def risk_prioritizer_node(state: RegWatchState) -> dict[str, Any]:
    result = risk_prioritizer.run(dict(state))
    return {
        "flags": result.get("flags", []),
        "prioritized_flags": result.get("prioritized_flags", []),
        "compliance_score": result.get("compliance_score", {}),
    }


async def drafter_node(state: RegWatchState) -> dict[str, Any]:
    flags = state.get("prioritized_flags", state.get("flags", []))
    errors = []
    if len(flags) > drafter.HIGH_FLAG_WARNING_THRESHOLD:
        errors.append("High number of flags detected. Consider narrowing your company profile.")

    enriched_flags, memos, draft_warnings = await drafter.draft_flags(
        state.get("company_context", {}),
        flags,
    )
    errors.extend(draft_warnings)
    generated_at = utc_now()

    next_state = {
        **dict(state),
        "flags": enriched_flags,
        "prioritized_flags": enriched_flags,
        "memos": memos,
        "errors": state.get("errors", []) + errors,
        "generated_at": generated_at,
        "status": "COMPLETED",
    }

    return {
        "flags": enriched_flags,
        "prioritized_flags": enriched_flags,
        "memos": memos,
        "errors": errors,
        "generated_at": generated_at,
        "status": "COMPLETED",
        "final_response": build_final_response(next_state),
    }


def build_final_response(state: dict[str, Any]) -> dict[str, Any]:
    flags = state.get("prioritized_flags", state.get("flags", []))
    company_context = state.get("company_context", {})
    generated_at = state.get("generated_at") or utc_now()

    return {
        "run_id": str(state.get("run_id", "")),
        "company": company_context.get("company_name", ""),
        "generated_at": generated_at,
        "status": state.get("status", "COMPLETED"),
        "summary": {
            "total_items_scanned": len(state.get("aggregated_items", [])),
            "relevant_items": len(state.get("relevant_items", [])),
            "violations": count_status(flags, "VIOLATION"),
            "at_risk": count_status(flags, "AT_RISK"),
            "watch": count_status(flags, "WATCH"),
            "clear": count_status(flags, "CLEAR"),
        },
        "flags": flags,
        "conflicts": state.get("conflicts", []),
        "compliance_score": state.get("compliance_score"),
        "risk_fingerprint": state.get("risk_fingerprint"),
        "memos": state.get("memos", []),
        "data_freshness": state.get("data_freshness", {}),
        "errors": state.get("errors", []),
    }


def count_status(flags: list[dict[str, Any]], status: str) -> int:
    return sum(1 for flag in flags if flag.get("status") == status)


def build_pipeline_graph():
    graph = StateGraph(RegWatchState)
    graph.add_node("profile_parser", profile_parser_node)
    graph.add_node("regulatory_router", regulatory_router_node)
    graph.add_node("web_fetch", web_fetch_node)
    graph.add_node("aggregator", aggregator_node)
    graph.add_node("relevance_filter", relevance_filter_node)
    graph.add_node("violation_checker", violation_checker_node)
    graph.add_node("conflict_detector", conflict_detector_node)
    graph.add_node("precedent_lookup", precedent_lookup_node)
    graph.add_node("risk_prioritizer", risk_prioritizer_node)
    graph.add_node("drafter", drafter_node)

    graph.add_edge(START, "profile_parser")
    graph.add_edge("profile_parser", "regulatory_router")
    graph.add_conditional_edges("regulatory_router", fan_out_web_fetch)
    graph.add_edge("web_fetch", "aggregator")
    graph.add_edge("aggregator", "relevance_filter")
    graph.add_edge("relevance_filter", "violation_checker")
    graph.add_edge("relevance_filter", "conflict_detector")
    graph.add_edge(["violation_checker", "conflict_detector"], "precedent_lookup")
    graph.add_edge("precedent_lookup", "risk_prioritizer")
    graph.add_edge("risk_prioritizer", "drafter")
    graph.add_edge("drafter", END)

    return graph.compile()


def build_risk_fingerprint_graph():
    graph = StateGraph(RegWatchState)
    graph.add_node("risk_fingerprint", lambda state: risk_fingerprint.run(dict(state)))
    graph.add_edge(START, "risk_fingerprint")
    graph.add_edge("risk_fingerprint", END)
    return graph.compile()


async def run_pipeline(company_profile: dict[str, Any], run_id: str | None = None) -> dict[str, Any]:
    graph = build_pipeline_graph()
    initial_state: RegWatchState = {
        "run_id": run_id or str(uuid4()),
        "status": "RUNNING",
        "company_profile": company_profile,
        "fetch_results": [],
        "data_freshness": {},
        "errors": [],
        "checkpoints": [],
    }
    return await graph.ainvoke(initial_state)


async def run_pipeline_response(company_profile: dict[str, Any], run_id: str | None = None) -> dict[str, Any]:
    state = await run_pipeline(company_profile, run_id=run_id)
    return state.get("final_response", build_final_response(state))


def run_pipeline_sync(company_profile: dict[str, Any], run_id: str | None = None) -> dict[str, Any]:
    return asyncio.run(run_pipeline(company_profile, run_id=run_id))
