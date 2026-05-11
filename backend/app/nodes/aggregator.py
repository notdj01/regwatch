from app.graph.state import RegWatchState


def run(state: RegWatchState) -> RegWatchState:
    seen_urls = set()
    aggregated = []

    for item in state.get("fetched_items", []):
        url = item.get("url")
        if url in seen_urls:
            continue
        seen_urls.add(url)
        aggregated.append(item)

    state["aggregated_items"] = aggregated
    return state
