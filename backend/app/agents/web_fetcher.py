import asyncio
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin
from xml.etree import ElementTree

import httpx
from bs4 import BeautifulSoup

from app.config import settings
from app.graph.state import RegWatchState
from app.services.cache import get_cache_age, load_cache, save_cache


MAX_ITEMS_PER_SOURCE = 10


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_item(
    source: dict[str, Any],
    title: str,
    url: str,
    body_snippet: str,
    published_at: str | None = None,
) -> dict[str, Any]:
    return {
        "title": title.strip() or f"{source['regulator']} update",
        "date": published_at or utc_now(),
        "url": url,
        "body_snippet": body_snippet.strip()[:500],
        "regulator": source["regulator"],
        "jurisdiction": source.get("jurisdiction", "UNKNOWN"),
        "type": "UNCLASSIFIED",
        "fetched_at": utc_now(),
    }


def parse_rss(content: str, source: dict[str, Any]) -> list[dict[str, Any]]:
    root = ElementTree.fromstring(content)
    items = []

    for element in root.findall(".//item")[:MAX_ITEMS_PER_SOURCE]:
        title = element.findtext("title") or ""
        link = element.findtext("link") or source["url"]
        description = element.findtext("description") or ""
        published_at = element.findtext("pubDate")
        items.append(build_item(source, title, link, description, published_at))

    if not items:
        for element in root.findall(".//{http://www.w3.org/2005/Atom}entry")[:MAX_ITEMS_PER_SOURCE]:
            title = element.findtext("{http://www.w3.org/2005/Atom}title") or ""
            link_element = element.find("{http://www.w3.org/2005/Atom}link")
            link = link_element.attrib.get("href", source["url"]) if link_element is not None else source["url"]
            summary = element.findtext("{http://www.w3.org/2005/Atom}summary") or ""
            published_at = element.findtext("{http://www.w3.org/2005/Atom}updated")
            items.append(build_item(source, title, link, summary, published_at))

    return items


def parse_html(content: str, source: dict[str, Any]) -> list[dict[str, Any]]:
    soup = BeautifulSoup(content, "html.parser")
    items = []

    for candidate in soup.select("article, li, .views-row, .news-item, .listing-item")[:MAX_ITEMS_PER_SOURCE]:
        link = candidate.find("a", href=True)
        title = " ".join(link.get_text(" ", strip=True).split()) if link else ""
        if not title:
            heading = candidate.find(["h1", "h2", "h3", "h4"])
            title = " ".join(heading.get_text(" ", strip=True).split()) if heading else ""
        if not title:
            continue

        url = urljoin(source["url"], link["href"]) if link else source["url"]
        text = " ".join(candidate.get_text(" ", strip=True).split())
        items.append(build_item(source, title, url, text))

    if items:
        return items

    for link in soup.find_all("a", href=True)[:MAX_ITEMS_PER_SOURCE]:
        title = " ".join(link.get_text(" ", strip=True).split())
        if not title or len(title) < 8:
            continue
        items.append(build_item(source, title, urljoin(source["url"], link["href"]), title))

    return items[:MAX_ITEMS_PER_SOURCE]


def parse_response(content: str, source: dict[str, Any]) -> list[dict[str, Any]]:
    feed_type = source.get("feed_type", "HTML").upper()
    if feed_type == "RSS":
        try:
            return parse_rss(content, source)
        except ElementTree.ParseError:
            return parse_html(content, source)

    items = parse_html(content, source)
    if items:
        return items

    try:
        return parse_rss(content, source)
    except ElementTree.ParseError:
        return []


def cached_result(source: dict[str, Any], status: str, warning: str) -> dict[str, Any]:
    cached_items, cached_at = load_cache(source)
    return {
        "source": source,
        "status": status,
        "items": cached_items,
        "cache_age": cached_at or get_cache_age(source),
        "warning": warning,
    }


async def fetch_with_fallback(client: httpx.AsyncClient, source: dict[str, Any]) -> dict[str, Any]:
    try:
        response = await client.get(source["url"], timeout=settings.fetch_timeout_seconds)
        response.raise_for_status()
        items = parse_response(response.text, source)
        if not items:
            return cached_result(source, "PARSE_FAILED", "No parseable items found; using cached data.")

        save_cache(source, items)
        return {
            "source": source,
            "status": "OK",
            "items": items,
            "cache_age": None,
            "warning": None,
        }
    except httpx.TimeoutException:
        try:
            response = await client.get(source["url"], timeout=settings.fetch_retry_timeout_seconds)
            response.raise_for_status()
            items = parse_response(response.text, source)
            if not items:
                return cached_result(source, "PARSE_FAILED", "Retry succeeded but parsing failed; using cached data.")

            save_cache(source, items)
            return {
                "source": source,
                "status": "OK_AFTER_RETRY",
                "items": items,
                "cache_age": None,
                "warning": None,
            }
        except Exception:
            return cached_result(source, "TIMEOUT", "Using cached data; live fetch timed out.")
    except httpx.HTTPStatusError as error:
        return cached_result(
            source,
            f"HTTP_{error.response.status_code}",
            f"Source returned {error.response.status_code}; using cached data.",
        )
    except Exception as error:
        return cached_result(source, "FETCH_FAILED", f"Unknown fetch error: {error}; using cached data.")


async def fetch_all(fetch_tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    headers = {"User-Agent": settings.fetch_user_agent}
    async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
        return await asyncio.gather(
            *(fetch_with_fallback(client, task) for task in fetch_tasks),
        )


def run(state: RegWatchState) -> RegWatchState:
    fetch_results = asyncio.run(fetch_all(state.get("fetch_tasks", [])))
    fetched_items = []
    freshness = {}
    errors = state.get("errors", [])

    for result in fetch_results:
        source = result["source"]
        regulator = source["regulator"]
        fetched_items.extend(result["items"])
        freshness[regulator] = result["status"] if result["cache_age"] is None else f"{result['status']} - cached {result['cache_age']}"
        if result["warning"]:
            errors.append(f"{regulator}: {result['warning']}")

    state["fetch_results"] = fetch_results
    state["fetched_items"] = fetched_items
    state["data_freshness"] = freshness
    state["errors"] = errors
    return state
