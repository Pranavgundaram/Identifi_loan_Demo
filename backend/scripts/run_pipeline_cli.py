"""CLI: run one scenario through the LangGraph pipeline, printing each state
transition. Milestone 1 tool — de-risks the LangGraph + CrewAI + MCP wiring
before any FastAPI/A2A/frontend code exists. See docs/PLAN.md Section G.

Usage:
    python -m scripts.run_pipeline_cli --scenario clean_approval
    python -m scripts.run_pipeline_cli --all
"""

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agents.graph import build_graph
from app.agents.state import LoanWorkflowState
from app.db.seed import seed_db
from app.scenarios.presets import PRESETS, get_preset


async def run_scenario(scenario_id: str) -> bool:
    preset = get_preset(scenario_id)
    application_id = f"{scenario_id}-{uuid.uuid4().hex[:8]}"

    print(f"\n{'=' * 70}")
    print(f"Scenario: {scenario_id}  ({preset.title})")
    print(f"application_id: {application_id}")
    print(f"expected_final_status: {preset.expected_final_status}")
    print("=" * 70)

    initial_state = LoanWorkflowState(
        application_id=application_id,
        source="preset",
        raw_input_text=preset.raw_input_text,
        scenario_id=scenario_id,
    )

    graph = build_graph()
    state_dict = initial_state.model_dump()
    async for step in graph.astream(initial_state, stream_mode="updates"):
        for node_name, node_update in step.items():
            print(f"\n--- node: {node_name} ---")
            print(json.dumps(node_update, indent=2, default=str)[:1500])
            if node_update:
                state_dict.update(node_update)

    actual_status = state_dict.get("final_status")
    passed = actual_status == preset.expected_final_status
    print(f"\nRESULT: final_status={actual_status!r} expected={preset.expected_final_status!r} "
          f"-> {'PASS' if passed else 'FAIL'}")
    return passed


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=sorted(PRESETS.keys()), help="Run a single scenario")
    parser.add_argument("--all", action="store_true", help="Run all 5 preset scenarios")
    args = parser.parse_args()

    if not args.scenario and not args.all:
        parser.error("Pass --scenario <id> or --all")

    print("Seeding database...")
    await seed_db()

    scenario_ids = list(PRESETS.keys()) if args.all else [args.scenario]
    results = {}
    for sid in scenario_ids:
        results[sid] = await run_scenario(sid)

    print(f"\n{'=' * 70}\nSUMMARY\n{'=' * 70}")
    for sid, passed in results.items():
        print(f"  {sid}: {'PASS' if passed else 'FAIL'}")
    if not all(results.values()):
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
