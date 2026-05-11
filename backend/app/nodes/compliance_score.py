from app.graph.state import RegWatchState


def run(state: RegWatchState) -> RegWatchState:
    flags = state.get("prioritized_flags", [])
    conflicts = state.get("conflicts", [])
    score = max(0, 100 - len(flags) - (8 * len(conflicts)))

    if score >= 85:
        label = "Compliant"
    elif score >= 65:
        label = "Monitor"
    elif score >= 40:
        label = "At Risk"
    else:
        label = "Critical"

    state["compliance_score"] = {
        "score": score,
        "label": label,
        "delta": None,
        "explanation": "Mock score calculated from placeholder flags and conflicts.",
    }
    return state
