import json
import math
from functools import lru_cache
from typing import Any

from sentence_transformers import SentenceTransformer

from app.graph.state import RegWatchState
from app.services.llm_client import create_chat_completion


KEEP_THRESHOLD = 0.4
BORDERLINE_THRESHOLD = 0.3
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    return SentenceTransformer(EMBEDDING_MODEL_NAME)


def cosine_similarity(left: list[float], right: list[float]) -> float:
    dot_product = sum(left_value * right_value for left_value, right_value in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot_product / (left_norm * right_norm)


def company_context_text(company_context: dict[str, Any]) -> str:
    return " ".join(
        [
            f"Company: {company_context.get('company_name', '')}",
            f"Industry: {company_context.get('industry', '')}",
            f"Regions: {', '.join(company_context.get('regions', []))}",
            f"Size: {company_context.get('size', '')}",
            f"Regulators: {', '.join(company_context.get('applicable_regulators', []))}",
            f"Risk appetite: {company_context.get('risk_appetite', '')}",
        ]
    )


def item_text(item: dict[str, Any]) -> str:
    return " ".join(
        [
            item.get("title", ""),
            item.get("body_snippet", "") or "",
            item.get("regulator", ""),
            item.get("jurisdiction", "") or "",
            item.get("type", ""),
        ]
    )


def parse_llm_decision(content: str) -> tuple[bool, str]:
    normalized = content.strip()
    try:
        payload = json.loads(normalized)
        return bool(payload.get("relevant")), payload.get("reason", "LLM relevance review completed.")
    except json.JSONDecodeError:
        lowered = normalized.lower()
        if "relevant" in lowered and "not relevant" not in lowered:
            return True, normalized[:300]
        return False, normalized[:300] or "LLM did not mark the item as relevant."


def review_borderline_item(item: dict[str, Any], company_context: dict[str, Any], score: float) -> tuple[bool, str]:
    messages = [
        {
            "role": "system",
            "content": (
                "You are a compliance relevance reviewer. Return only JSON with keys "
                "'relevant' as a boolean and 'reason' as a short string."
            ),
        },
        {
            "role": "user",
            "content": (
                "Decide whether this regulatory update is relevant to the company.\n\n"
                f"Company context:\n{company_context_text(company_context)}\n\n"
                f"Regulatory item:\n{item_text(item)}\n\n"
                f"Embedding similarity score: {score:.3f}"
            ),
        },
    ]
    response = create_chat_completion(messages=messages, temperature=0)
    content = response.choices[0].message.content or ""
    return parse_llm_decision(content)


def run(state: RegWatchState) -> RegWatchState:
    company_context = state.get("company_context", {})
    aggregated_items = state.get("aggregated_items", [])
    relevant_items = []
    discarded_items = []
    errors = state.get("errors", [])

    if not aggregated_items:
        state["relevant_items"] = []
        state["discarded_items"] = []
        return state

    model = get_embedding_model()
    company_embedding = model.encode(company_context_text(company_context)).tolist()

    for item in aggregated_items:
        score = cosine_similarity(
            company_embedding,
            model.encode(item_text(item)).tolist(),
        )
        enriched = dict(item)
        enriched["relevance_score"] = round(score, 4)

        if score > KEEP_THRESHOLD:
            enriched["relevance_reason"] = "Kept by embedding similarity threshold."
            relevant_items.append(enriched)
            continue

        if BORDERLINE_THRESHOLD <= score <= KEEP_THRESHOLD:
            try:
                is_relevant, reason = review_borderline_item(enriched, company_context, score)
            except Exception as error:
                is_relevant = False
                reason = f"LLM borderline review failed: {error}"
                errors.append(reason)

            enriched["relevance_reason"] = reason
            enriched["llm_reviewed"] = True
            if is_relevant:
                relevant_items.append(enriched)
            else:
                discarded_items.append(enriched)
            continue

        enriched["relevance_reason"] = "Discarded because embedding similarity is below 0.3."
        discarded_items.append(enriched)

    state["relevant_items"] = relevant_items
    state["discarded_items"] = discarded_items
    state["errors"] = errors
    return state
