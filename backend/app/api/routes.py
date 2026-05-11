import json
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.api.schemas import (
    AnalysisResultResponse,
    CompanyContextResponse,
    CompanyProfileRequest,
    DataCollectionResponse,
    DisputeRequest,
    DisputeResponse,
    FeedbackRequest,
    FeedbackResponse,
    FingerprintResponse,
    MemoResponse,
    ScoreHistoryResponse,
)
from app.core.pipeline import build_risk_fingerprint_graph, run_pipeline
from app.storage.database import (
    find_recent_analysis_run,
    get_analysis_run,
    get_compliance_score_history,
    get_latest_risk_fingerprint,
    record_analysis_run,
    record_flag_dispute,
)


router = APIRouter()
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DUPLICATE_RUN_WINDOW = timedelta(minutes=30)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def api_error(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"status": "error", "message": message},
    )


def profile_hash(profile: dict) -> str:
    normalized = {
        "company_name": profile.get("company_name"),
        "industry": profile.get("industry"),
        "regions": sorted(region.upper() for region in profile.get("regions", [])),
        "size": profile.get("size"),
        "risk_appetite": profile.get("risk_appetite"),
        "uploaded_document_ids": sorted(profile.get("uploaded_document_ids", [])),
    }
    payload = json.dumps(normalized, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def read_data_array(name: str) -> list[dict]:
    path = DATA_DIR / f"{name}.json"
    if not path.exists():
        return []

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    return data if isinstance(data, list) else []


def decode_result(row) -> dict:
    return json.loads(row["result_json"])


def fingerprint_from_row(row) -> dict:
    fingerprint = json.loads(row["fingerprint_json"])
    fingerprint["dominant_risk_area"] = row["dominant_risk_area"]
    fingerprint["calculated_at"] = row["calculated_at"]
    return fingerprint


@router.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "regwatch-api"}


@router.post("/analyze", response_model=AnalysisResultResponse)
async def analyze(profile: CompanyProfileRequest):
    profile_payload = profile.dict()
    run_hash = profile_hash(profile_payload)
    cutoff = (utc_now() - DUPLICATE_RUN_WINDOW).isoformat()
    recent_run = find_recent_analysis_run(run_hash, cutoff)
    if recent_run:
        cached_result = decode_result(recent_run)
        cached_result["cached_result"] = True
        cached_result["message"] = f"Analysis last run at {recent_run['created_at']}. Showing cached results."
        return cached_result

    run_id = str(uuid4())
    try:
        state = await run_pipeline(profile_payload, run_id=run_id)
        result = state.get("final_response", {})
        if not result:
            return api_error(500, "Pipeline completed without a final analysis result.")

        fingerprint_graph = build_risk_fingerprint_graph()
        fingerprint_state = fingerprint_graph.invoke(
            {
                "company_context": state.get("company_context", {}),
                "prioritized_flags": state.get("prioritized_flags", []),
                "errors": [],
            }
        )
        result["risk_fingerprint"] = fingerprint_state.get("risk_fingerprint")
        if fingerprint_state.get("errors"):
            result.setdefault("errors", []).extend(fingerprint_state["errors"])

        record_analysis_run(
            run_id=run_id,
            profile_hash=run_hash,
            company_name=profile.company_name,
            status=result.get("status", "COMPLETED"),
            result_json=json.dumps(result, default=str),
            created_at=result.get("generated_at") or utc_now().isoformat(),
        )
        return result
    except Exception as error:
        failed_result = {
            "run_id": run_id,
            "company": profile.company_name,
            "status": "FAILED",
            "generated_at": utc_now().isoformat(),
            "summary": {
                "total_items_scanned": 0,
                "relevant_items": 0,
                "violations": 0,
                "at_risk": 0,
                "watch": 0,
                "clear": 0,
            },
            "flags": [],
            "conflicts": [],
            "compliance_score": None,
            "data_freshness": {},
            "errors": [str(error)],
        }
        record_analysis_run(
            run_id=run_id,
            profile_hash=run_hash,
            company_name=profile.company_name,
            status="FAILED",
            result_json=json.dumps(failed_result, default=str),
            created_at=failed_result["generated_at"],
        )
        return api_error(500, f"Analysis failed: {error}")


@router.get("/results/{run_id}", response_model=AnalysisResultResponse)
def get_result(run_id: UUID):
    row = get_analysis_run(str(run_id))
    if not row:
        return api_error(404, "Analysis run not found.")
    return decode_result(row)


@router.get("/score/history", response_model=ScoreHistoryResponse)
def get_score_history(company_name: str = Query(..., min_length=1)):
    rows = get_compliance_score_history(company_name, limit=10)
    return ScoreHistoryResponse(
        status="ok",
        company=company_name,
        history=[
            {"score": row["score"], "timestamp": row["calculated_at"]}
            for row in reversed(rows)
        ],
    )


@router.post("/flags/{flag_id}/dispute", response_model=DisputeResponse)
def dispute_flag(flag_id: str, request: DisputeRequest):
    disputed_at = utc_now()
    record_flag_dispute(flag_id=flag_id, reason=request.reason, disputed_at=disputed_at.isoformat())
    return DisputeResponse(
        status="ok",
        flag_id=flag_id,
        flag_status="DISPUTED",
        message="Flag marked as disputed.",
        disputed_at=disputed_at,
    )


@router.get("/fingerprint", response_model=FingerprintResponse)
def get_fingerprint(company_name: str = Query(..., min_length=1)):
    row = get_latest_risk_fingerprint(company_name)
    if not row:
        return api_error(404, "Risk fingerprint not found for this company.")

    return FingerprintResponse(
        status="ok",
        company=company_name,
        fingerprint=fingerprint_from_row(row),
    )


@router.post("/profiles/parse", response_model=CompanyContextResponse)
def parse_company_profile(profile: CompanyProfileRequest) -> CompanyContextResponse:
    return CompanyContextResponse(
        company_name=profile.company_name,
        industry=profile.industry,
        regions=profile.regions,
        size=profile.size,
        applicable_regulators=[],
        risk_appetite=profile.risk_appetite,
        last_updated=utc_now(),
    )


@router.get("/runs/{run_id}/memos/{flag_id}", response_model=MemoResponse)
def get_memo(run_id: UUID, flag_id: str):
    row = get_analysis_run(str(run_id))
    if not row:
        return api_error(404, "Analysis run not found.")

    result = decode_result(row)
    for memo in result.get("memos", []):
        if memo.get("flag_id") == flag_id:
            return MemoResponse(
                run_id=run_id,
                flag_id=flag_id,
                title=memo.get("title", "Compliance memo"),
                body=memo.get("body", ""),
                generated_at=memo.get("generated_at", result.get("generated_at")),
            )

    return api_error(404, "Memo not found for this flag.")


@router.post("/feedback", response_model=FeedbackResponse)
def submit_feedback(feedback: FeedbackRequest) -> FeedbackResponse:
    received_at = utc_now()
    record_flag_dispute(flag_id=feedback.flag_id, reason=feedback.reason, disputed_at=received_at.isoformat())
    return FeedbackResponse(
        flag_id=feedback.flag_id,
        status="DISPUTED",
        message="Feedback received and flag marked as disputed.",
        received_at=received_at,
    )


@router.get("/data/{collection_name}", response_model=DataCollectionResponse)
def get_data_collection(collection_name: str):
    allowed_collections = {
        "regulatory_sources",
        "conflict_registry",
        "precedents",
        "enforcement_actions",
    }
    if collection_name not in allowed_collections:
        return api_error(404, "Data collection not found.")

    return DataCollectionResponse(
        name=collection_name,
        items=read_data_array(collection_name),
    )
