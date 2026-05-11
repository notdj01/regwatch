from datetime import datetime
from operator import add
from typing import Annotated, Any, Literal, TypedDict
from uuid import UUID

def merge_dicts(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    return {**left, **right}


class CompanyProfile(TypedDict, total=False):
    company_name: str
    industry: str
    regions: list[str]
    size: str | None
    risk_appetite: str | None
    uploaded_document_ids: list[str]


class CompanyContext(TypedDict, total=False):
    company_name: str
    industry: str
    regions: list[str]
    size: str | None
    applicable_regulators: list[str]
    risk_appetite: str | None
    last_updated: str


class RegulatoryItem(TypedDict, total=False):
    title: str
    date: str
    url: str
    body_snippet: str
    regulator: str
    jurisdiction: str
    type: str
    fetched_at: str
    source_status: str
    warning: str
    stale: bool
    url_hash: str


class ComplianceFlag(TypedDict, total=False):
    id: str
    status: Literal["VIOLATION", "AT_RISK", "WATCH", "CLEAR", "CONFLICT", "UNANALYZED", "DISPUTED"]
    priority: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
    regulator: str
    jurisdiction: str
    rule_reference: str
    title: str
    summary: str
    executive_summary: str | None
    remediation: list[str]
    monitoring_note: str | None
    precedent_note: str | None
    deadline: str | None
    confidence: float
    source_url: str
    detected_at: str


class RegWatchState(TypedDict, total=False):
    run_id: str
    status: str
    company_profile: CompanyProfile
    company_context: CompanyContext
    fetch_tasks: list[dict[str, Any]]
    fetch_task: dict[str, Any]
    fetch_results: Annotated[list[dict[str, Any]], add]
    fetched_items: list[RegulatoryItem]
    aggregated_items: list[RegulatoryItem]
    relevant_items: list[RegulatoryItem]
    discarded_items: list[RegulatoryItem]
    flags: list[ComplianceFlag]
    conflicts: list[dict[str, Any]]
    prioritized_flags: list[ComplianceFlag]
    memos: list[dict[str, Any]]
    risk_fingerprint: dict[str, Any]
    compliance_score: dict[str, Any]
    data_freshness: Annotated[dict[str, str], merge_dicts]
    errors: Annotated[list[str], add]
    checkpoints: Annotated[list[dict[str, Any]], add]
    final_response: dict[str, Any]
    generated_at: str
