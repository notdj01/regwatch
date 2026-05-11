from datetime import datetime, timezone

from app.graph.state import RegWatchState


def run(state: RegWatchState) -> RegWatchState:
    state["status"] = "COMPLETED"
    state["generated_at"] = datetime.now(timezone.utc)
    state["errors"] = state.get("errors", [])
    return state
