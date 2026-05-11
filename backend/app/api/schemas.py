from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


RunStatus = Literal["QUEUED", "RUNNING", "COMPLETED", "FAILED", "PARTIAL", "CLEAN_BILL"]
FlagStatus = Literal["VIOLATION", "AT_RISK", "WATCH", "CLEAR", "CONFLICT", "JURISDICTION_CONFLICT", "UNANALYZED", "DISPUTED"]
Priority = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
RegulatoryItemType = Literal["NEW_RULE", "AMENDMENT", "ENFORCEMENT_ACTION", "GUIDANCE", "CONSULTATION"]


class CompanyProfileRequest(BaseModel):
    company_name: str = Field(..., min_length=1)
    industry: str = Field(..., min_length=1)
    regions: list[str] = Field(..., min_length=1)
    size: str | None = None
    risk_appetite: str | None = None
    uploaded_document_ids: list[str] = Field(default_factory=list)


class CompanyContextResponse(BaseModel):
    company_name: str
    industry: str
    regions: list[str]
    size: str | None = None
    applicable_regulators: list[str] = Field(default_factory=list)
    risk_appetite: str | None = None
    last_updated: datetime


class RunAnalysisRequest(BaseModel):
    company_profile: CompanyProfileRequest
    force_refresh: bool = False


class RunAnalysisResponse(BaseModel):
    run_id: UUID
    status: RunStatus
    message: str
    created_at: datetime


class SummaryResponse(BaseModel):
    total_items_scanned: int = 0
    relevant_items: int = 0
    violations: int = 0
    at_risk: int = 0
    watch: int = 0
    clear: int = 0


class RegulatoryItemSchema(BaseModel):
    title: str
    date: str | None = None
    url: str
    body_snippet: str | None = None
    regulator: str
    jurisdiction: str | None = None
    type: RegulatoryItemType = "GUIDANCE"
    fetched_at: datetime
    source_status: str | None = None
    warning: str | None = None
    stale: bool = False
    url_hash: str


class FetchResultSchema(BaseModel):
    source: dict[str, Any] = Field(default_factory=dict)
    status: str
    items: list[dict[str, Any]] = Field(default_factory=list)
    cache_age: str | None = None
    warning: str | None = None


class FlagResponse(BaseModel):
    id: str
    status: FlagStatus
    priority: Priority
    regulator: str | None = None
    jurisdiction: str | None = None
    rule_reference: str | None = None
    title: str
    summary: str | None = None
    executive_summary: str | None = None
    remediation: list[str] = Field(default_factory=list)
    monitoring_note: str | None = None
    precedent_note: str | None = None
    deadline: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    source_url: HttpUrl | None = None
    detected_at: datetime


class ComplianceScoreResponse(BaseModel):
    score: int = Field(..., ge=0, le=100)
    label: str
    delta: int | None = None
    explanation: str | None = None
    calculated_at: datetime | None = None


class ConflictResponse(BaseModel):
    id: str | None = None
    type: Literal["JURISDICTION_CONFLICT"] | str = "JURISDICTION_CONFLICT"
    status: FlagStatus | str = "CONFLICT"
    priority: Priority | str = "HIGH"
    rule_a: dict[str, Any] | None = Field(default_factory=dict)
    rule_b: dict[str, Any] | None = Field(default_factory=dict)
    rule_a_reference: str | None = None
    rule_b_reference: str | None = None
    conflict_summary: str | None = None
    summary: str | None = None
    recommended_resolution: str | None = None
    resolution_recommendation: str | None = None
    confidence: float | None = None
    title: str | None = None


class RiskFingerprintModel(BaseModel):
    financial_reporting: int = 0
    data_privacy: int = 0
    aml_kyc: int = 0
    consumer_protection: int = 0
    market_conduct: int = 0
    cross_border_tax: int = 0
    dominant_risk_area: str | None = None
    calculated_at: str | None = None


class MemoModel(BaseModel):
    flag_id: str | None = None
    title: str
    body: str
    executive_summary: str | None = None
    remediation_checklist: list[str] = Field(default_factory=list)
    estimated_deadline: str | None = None
    precedent_note: str | None = None
    generated_at: datetime | str | None = None


class AnalysisResultResponse(BaseModel):
    run_id: UUID
    company: str
    status: RunStatus
    generated_at: datetime
    summary: SummaryResponse
    flags: list[FlagResponse] = Field(default_factory=list)
    conflicts: list[ConflictResponse] = Field(default_factory=list)
    compliance_score: ComplianceScoreResponse | None = None
    risk_fingerprint: RiskFingerprintModel | None = None
    memos: list[MemoModel] = Field(default_factory=list)
    data_freshness: dict[str, str] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    cached_result: bool = False


class MemoResponse(BaseModel):
    run_id: UUID
    flag_id: str
    title: str
    body: str
    generated_at: datetime


class FeedbackRequest(BaseModel):
    flag_id: str
    reason: str = Field(..., min_length=1)
    submitted_by: str | None = None


class FeedbackResponse(BaseModel):
    flag_id: str
    status: Literal["DISPUTED"]
    message: str
    received_at: datetime


class DataCollectionResponse(BaseModel):
    name: str
    items: list[dict[str, Any]]


class ErrorResponse(BaseModel):
    status: Literal["error"]
    message: str


class DisputeRequest(BaseModel):
    reason: str = Field(..., min_length=1)


class DisputeResponse(BaseModel):
    status: Literal["ok"]
    flag_id: str
    flag_status: Literal["DISPUTED"]
    message: str
    disputed_at: datetime


class ScoreHistoryPoint(BaseModel):
    score: int = Field(..., ge=0, le=100)
    timestamp: datetime


class ScoreHistoryResponse(BaseModel):
    status: Literal["ok"]
    company: str
    history: list[ScoreHistoryPoint]


class FingerprintResponse(BaseModel):
    status: Literal["ok"]
    company: str
    fingerprint: dict[str, Any]
