from datetime import datetime, timezone

from app.graph.state import RegWatchState


def run(state: RegWatchState) -> RegWatchState:
    generated_at = datetime.now(timezone.utc).isoformat()
    state["memos"] = [
        {
            "flag_id": flag["id"],
            "title": f"Mock memo for {flag['title']}",
            "body": "This is placeholder memo content. Real LLM drafting is not wired yet.",
            "generated_at": generated_at,
        }
        for flag in state.get("prioritized_flags", [])
    ]
    return state
