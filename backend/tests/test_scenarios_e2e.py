"""End-to-end regression test: runs all 5 preset scenarios through the real
LangGraph + CrewAI + MCP pipeline with real OpenAI API calls, and checks
the resulting final_status against each preset's expected outcome.

Costs real money and is slow (5 scenarios x several LLM calls each), so it's
skipped by default. Run explicitly with:

    pytest -m slow backend/tests/test_scenarios_e2e.py
"""

import os
import uuid

import pytest

from app.agents.graph import build_graph
from app.agents.state import LoanWorkflowState
from app.scenarios.presets import list_presets

pytestmark = [
    pytest.mark.slow,
    pytest.mark.usefixtures("seeded_db"),
    pytest.mark.skipif(
        not os.environ.get("OPENAI_API_KEY"),
        reason="requires a real OPENAI_API_KEY (costs money) — set it or run with -m slow explicitly",
    ),
]


@pytest.mark.parametrize("preset", list_presets(), ids=lambda p: p.scenario_id)
async def test_scenario_reaches_expected_final_status(preset):
    initial_state = LoanWorkflowState(
        application_id=f"{preset.scenario_id}-{uuid.uuid4().hex[:8]}",
        source="preset",
        raw_input_text=preset.raw_input_text,
        scenario_id=preset.scenario_id,
    )
    graph = build_graph()
    result = await graph.ainvoke(initial_state)

    assert result["final_status"] == preset.expected_final_status
