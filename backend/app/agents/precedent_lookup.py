import json
from pathlib import Path
from typing import Any

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer


DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "enforcement_actions.json"
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
MATCH_THRESHOLD = 0.45
TOP_K = 2


def load_enforcement_actions() -> list[dict[str, Any]]:
    if not DATA_PATH.exists():
        return []

    with DATA_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("actions", [])
    return []


def action_summary(action: dict[str, Any]) -> str:
    return " ".join(
        str(value)
        for value in [
            action.get("summary"),
            action.get("title"),
            action.get("rule_reference"),
            action.get("industry"),
            action.get("regulator"),
            action.get("jurisdiction"),
        ]
        if value
    )


def normalize_embeddings(embeddings: np.ndarray) -> np.ndarray:
    embeddings = embeddings.astype("float32")
    faiss.normalize_L2(embeddings)
    return embeddings


class PrecedentIndex:
    def __init__(self) -> None:
        self.model = SentenceTransformer(EMBEDDING_MODEL_NAME)
        self.actions = load_enforcement_actions()
        self.indexed_actions: list[dict[str, Any]] = []
        self.index = self._build_index(self.actions)

    def _build_index(self, actions: list[dict[str, Any]]) -> faiss.IndexFlatIP | None:
        summaries = []
        for action in actions:
            summary = action_summary(action)
            if not summary.strip():
                continue
            summaries.append(summary)
            self.indexed_actions.append(action)

        if not summaries:
            return None

        embeddings = self.model.encode(summaries, convert_to_numpy=True)
        embeddings = normalize_embeddings(embeddings)
        index = faiss.IndexFlatIP(embeddings.shape[1])
        index.add(embeddings)
        return index

    def search(self, query: str, top_k: int = TOP_K) -> list[tuple[dict[str, Any], float]]:
        if self.index is None or not self.indexed_actions:
            return []

        query_embedding = self.model.encode([query], convert_to_numpy=True)
        query_embedding = normalize_embeddings(query_embedding)
        scores, indices = self.index.search(query_embedding, top_k)

        matches = []
        for score, index in zip(scores[0], indices[0]):
            if index < 0 or index >= len(self.indexed_actions):
                continue
            matches.append((self.indexed_actions[index], float(score)))
        return matches


precedent_index = PrecedentIndex()


def lookup_precedent(flag: dict[str, Any], industry: str) -> str | None:
    query = " ".join(
        value
        for value in [
            flag.get("rule_reference"),
            flag.get("clause"),
            flag.get("reasoning"),
            flag.get("summary"),
            industry,
        ]
        if value
    )
    if not query.strip():
        return None

    matches = precedent_index.search(query)
    if not matches or matches[0][1] < MATCH_THRESHOLD:
        return None

    selected_matches = matches[:TOP_K]
    first_action = selected_matches[0][0]
    second_action = selected_matches[1][0] if len(selected_matches) > 1 else None

    precedent_sentence = format_precedent_sentence(first_action, second_action)
    jurisdiction_sentence = format_jurisdiction_sentence(first_action, flag)
    return f"{precedent_sentence} {jurisdiction_sentence}".strip()


def format_precedent_sentence(
    first_action: dict[str, Any],
    second_action: dict[str, Any] | None,
) -> str:
    first_summary = first_action.get("summary") or first_action.get("title") or "A similar enforcement action was found"
    first_regulator = first_action.get("regulator", "the regulator")
    first_outcome = first_action.get("outcome") or first_action.get("penalty") or "an enforcement outcome"

    if second_action:
        second_regulator = second_action.get("regulator", "another regulator")
        return (
            f"Relevant precedent: {first_regulator} previously handled a similar matter: "
            f"{first_summary}, resulting in {first_outcome}; a second similar action from {second_regulator} "
            "also appears in the enforcement dataset."
        )

    return f"Relevant precedent: {first_regulator} previously handled a similar matter: {first_summary}, resulting in {first_outcome}."


def format_jurisdiction_sentence(action: dict[str, Any], flag: dict[str, Any]) -> str:
    action_jurisdiction = action.get("jurisdiction")
    flag_jurisdiction = flag.get("jurisdiction")
    action_regulator = action.get("regulator", "the regulator")

    if action_jurisdiction and flag_jurisdiction and action_jurisdiction != flag_jurisdiction:
        return (
            f"This precedent is from {action_regulator} ({action_jurisdiction}); "
            f"your exposure is under {flag_jurisdiction}. The rule logic is analogous."
        )

    return "This precedent is jurisdiction-aligned with the current exposure and may help frame remediation priority."
