from uuid import uuid4

from app.agents import (
    aggregator,
    conflict_detector,
    drafter,
    profile_parser,
    relevance_filter,
    risk_fingerprint,
    source_router,
    violation_checker,
    web_fetcher,
    risk_prioritizer,
)
from app.graph.state import RegWatchState
from app.nodes import output_renderer


NODE_SEQUENCE = [
    profile_parser.run,
    risk_fingerprint.run,
    source_router.run,
    web_fetcher.run,
    aggregator.run,
    relevance_filter.run,
    violation_checker.run,
    conflict_detector.run,
    risk_prioritizer.run,
    drafter.run,
    output_renderer.run,
]


def run_mock_pipeline(company_profile: dict) -> RegWatchState:
    state: RegWatchState = {
        "run_id": uuid4(),
        "status": "RUNNING",
        "company_profile": company_profile,
        "errors": [],
    }

    app = build_langgraph_app()
    if app is not None:
        return app.invoke(state)

    for node in NODE_SEQUENCE:
        state = node(state)

    return state


def build_langgraph_app():
    try:
        from langgraph.graph import END, StateGraph
    except ImportError:
        return None

    graph = StateGraph(RegWatchState)
    graph.add_node("profile_parser", profile_parser.run)
    graph.add_node("risk_fingerprint", risk_fingerprint.run)
    graph.add_node("source_router", source_router.run)
    graph.add_node("web_fetcher", web_fetcher.run)
    graph.add_node("aggregator", aggregator.run)
    graph.add_node("relevance_filter", relevance_filter.run)
    graph.add_node("violation_checker", violation_checker.run)
    graph.add_node("conflict_detector", conflict_detector.run)
    graph.add_node("risk_prioritizer", risk_prioritizer.run)
    graph.add_node("drafter", drafter.run)
    graph.add_node("output_renderer", output_renderer.run)

    graph.set_entry_point("profile_parser")
    graph.add_edge("profile_parser", "risk_fingerprint")
    graph.add_edge("risk_fingerprint", "source_router")
    graph.add_edge("source_router", "web_fetcher")
    graph.add_edge("web_fetcher", "aggregator")
    graph.add_edge("aggregator", "relevance_filter")
    graph.add_edge("relevance_filter", "violation_checker")
    graph.add_edge("violation_checker", "conflict_detector")
    graph.add_edge("conflict_detector", "risk_prioritizer")
    graph.add_edge("risk_prioritizer", "drafter")
    graph.add_edge("drafter", "output_renderer")
    graph.add_edge("output_renderer", END)

    return graph.compile()
