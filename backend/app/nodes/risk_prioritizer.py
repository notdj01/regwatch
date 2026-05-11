from app.graph.state import RegWatchState


PRIORITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}


def run(state: RegWatchState) -> RegWatchState:
    state["prioritized_flags"] = sorted(
        state.get("flags", []),
        key=lambda flag: PRIORITY_ORDER.get(flag.get("priority", "INFO"), 4),
    )
    return state
