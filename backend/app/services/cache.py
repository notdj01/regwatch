import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


CACHE_DIR = Path(__file__).resolve().parents[3] / "data" / "cache"


def cache_key(source: dict[str, Any]) -> str:
    raw_key = f"{source.get('regulator', 'unknown')}-{source.get('url', '')}".lower()
    return re.sub(r"[^a-z0-9]+", "-", raw_key).strip("-") or "unknown-source"


def cache_path(source: dict[str, Any]) -> Path:
    return CACHE_DIR / f"{cache_key(source)}.json"


def save_cache(source: dict[str, Any], items: list[dict[str, Any]]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": source,
        "cached_at": datetime.now(timezone.utc).isoformat(),
        "items": items,
    }
    cache_path(source).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_cache(source: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
    path = cache_path(source)
    if not path.exists():
        return [], None

    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload.get("items", []), payload.get("cached_at")


def get_cache_age(source: dict[str, Any]) -> str | None:
    _, cached_at = load_cache(source)
    return cached_at
