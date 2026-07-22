"""Asserts the compiled LangGraph's node/edge topology matches the documented
design in docs/PLAN.md Section B. No LLM calls — only inspects graph shape.
"""

from app.agents.graph import build_graph

EXPECTED_NODES = {
    "__start__",
    "intake",
    "extract_data",
    "route_application",
    "compliance_check",
    "update_core_banking",
    "missing_documents",
    "reject",
    "manual_review_queue",
    "track_status",
    "finalize",
    "__end__",
}

TERMINAL_BRANCHES = {"update_core_banking", "missing_documents", "reject", "manual_review_queue"}


def test_node_set_matches_design():
    graph = build_graph()
    node_names = set(graph.get_graph().nodes.keys())
    assert node_names == EXPECTED_NODES


def test_all_terminal_branches_converge_on_track_status():
    graph = build_graph()
    edges = graph.get_graph().edges
    targets_from = {}
    for edge in edges:
        targets_from.setdefault(edge.source, set()).add(edge.target)

    for branch in TERMINAL_BRANCHES:
        assert targets_from[branch] == {"track_status"}


def test_track_status_flows_to_finalize_then_end():
    graph = build_graph()
    edges = graph.get_graph().edges
    targets_from = {}
    for edge in edges:
        targets_from.setdefault(edge.source, set()).add(edge.target)

    assert targets_from["track_status"] == {"finalize"}
    assert targets_from["finalize"] == {"__end__"}


def test_extraction_has_conditional_branch_to_missing_documents():
    graph = build_graph()
    edges = graph.get_graph().edges
    targets_from = {}
    for edge in edges:
        targets_from.setdefault(edge.source, set()).add(edge.target)

    assert targets_from["extract_data"] == {"missing_documents", "route_application"}


def test_compliance_check_has_three_way_branch():
    graph = build_graph()
    edges = graph.get_graph().edges
    targets_from = {}
    for edge in edges:
        targets_from.setdefault(edge.source, set()).add(edge.target)

    assert targets_from["compliance_check"] == {
        "reject",
        "manual_review_queue",
        "update_core_banking",
    }
