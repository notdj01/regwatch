import hashlib
import math
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from app.api.schemas import FetchResultSchema, RegulatoryItemSchema, RegulatoryItemType
from app.graph.state import RegWatchState


TITLE_SIMILARITY_THRESHOLD = 0.9


CLASSIFICATION_KEYWORDS: list[tuple[RegulatoryItemType, tuple[str, ...]]] = [
    ("ENFORCEMENT_ACTION", ("enforcement", "fine", "penalty", "sanction", "settlement", "charged", "order")),
    ("CONSULTATION", ("consultation", "comment period", "request for comment", "discussion paper", "proposal")),
    ("AMENDMENT", ("amendment", "amended", "revised", "update to", "modification", "changes to")),
    ("NEW_RULE", ("new rule", "final rule", "adopts rule", "new regulation", "effective date")),
    ("GUIDANCE", ("guidance", "statement", "notice", "circular", "faq", "advisory")),
]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_url(url: str) -> str:
    return url.strip().lower().rstrip("/")


def hash_url(url: str) -> str:
    return hashlib.sha256(normalize_url(url).encode("utf-8")).hexdigest()


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def cosine_similarity(left: str, right: str) -> float:
    left_counts = Counter(tokenize(left))
    right_counts = Counter(tokenize(right))
    if not left_counts or not right_counts:
        return 0.0

    vocabulary = set(left_counts) | set(right_counts)
    dot_product = sum(left_counts[token] * right_counts[token] for token in vocabulary)
    left_norm = math.sqrt(sum(count * count for count in left_counts.values()))
    right_norm = math.sqrt(sum(count * count for count in right_counts.values()))
    if left_norm == 0 or right_norm == 0:
        return 0.0

    return dot_product / (left_norm * right_norm)


def classify_item(item: dict[str, Any]) -> RegulatoryItemType:
    text = f"{item.get('title', '')} {item.get('body_snippet', '')}".lower()
    for item_type, keywords in CLASSIFICATION_KEYWORDS:
        if any(keyword in text for keyword in keywords):
            return item_type
    return "GUIDANCE"


def coerce_fetch_results(state: RegWatchState) -> list[FetchResultSchema]:
    raw_results = state.get("fetch_results")
    if raw_results:
        return [FetchResultSchema(**result) for result in raw_results]

    items = state.get("fetched_items", [])
    if not items:
        return []

    return [
        FetchResultSchema(
            source={"regulator": "UNKNOWN"},
            status="OK",
            items=items,
            cache_age=None,
            warning=None,
        )
    ]


def make_item(raw_item: dict[str, Any], fetch_result: FetchResultSchema) -> RegulatoryItemSchema:
    fetched_at = raw_item.get("fetched_at") or utc_now()
    if isinstance(fetched_at, str):
        parsed_fetched_at = datetime.fromisoformat(fetched_at.replace("Z", "+00:00"))
    else:
        parsed_fetched_at = fetched_at

    source_status = fetch_result.status
    warning = raw_item.get("warning") or fetch_result.warning
    stale = bool(fetch_result.cache_age or source_status not in {"OK", "OK_AFTER_RETRY"})
    url = raw_item.get("url") or fetch_result.source.get("url") or "https://example.com/missing-source"

    return RegulatoryItemSchema(
        title=raw_item.get("title") or "Untitled regulatory update",
        date=raw_item.get("date"),
        url=url,
        body_snippet=raw_item.get("body_snippet"),
        regulator=raw_item.get("regulator") or fetch_result.source.get("regulator", "UNKNOWN"),
        jurisdiction=raw_item.get("jurisdiction") or fetch_result.source.get("jurisdiction"),
        type=classify_item(raw_item),
        fetched_at=parsed_fetched_at,
        source_status=source_status,
        warning=warning,
        stale=stale,
        url_hash=hash_url(url),
    )


def find_duplicate(
    candidate: RegulatoryItemSchema,
    accepted_items: list[RegulatoryItemSchema],
) -> RegulatoryItemSchema | None:
    for accepted in accepted_items:
        if candidate.url_hash == accepted.url_hash:
            return accepted
        if cosine_similarity(candidate.title, accepted.title) >= TITLE_SIMILARITY_THRESHOLD:
            return accepted
    return None


def merge_warning_flags(accepted: RegulatoryItemSchema, duplicate: RegulatoryItemSchema) -> None:
    warnings = [warning for warning in [accepted.warning, duplicate.warning] if warning]
    statuses = [status for status in [accepted.source_status, duplicate.source_status] if status]

    accepted.warning = " | ".join(dict.fromkeys(warnings)) or None
    accepted.source_status = " | ".join(dict.fromkeys(statuses)) or None
    accepted.stale = accepted.stale or duplicate.stale


def run(state: RegWatchState) -> RegWatchState:
    accepted_items: list[RegulatoryItemSchema] = []
    fetch_results = coerce_fetch_results(state)

    for fetch_result in fetch_results:
        if fetch_result.warning:
            state.setdefault("errors", []).append(
                f"{fetch_result.source.get('regulator', 'UNKNOWN')}: {fetch_result.warning}"
            )

        for raw_item in fetch_result.items:
            item = make_item(raw_item, fetch_result)
            duplicate = find_duplicate(item, accepted_items)
            if duplicate:
                merge_warning_flags(duplicate, item)
                continue
            accepted_items.append(item)

    state["aggregated_items"] = [item.dict() for item in accepted_items]
    state["fetched_items"] = state["aggregated_items"]
    return state
