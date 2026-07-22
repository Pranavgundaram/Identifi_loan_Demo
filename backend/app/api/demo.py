"""POST /api/demo/prepare, GET /api/demo/run/{run_id}/stream, GET /api/demo/scenarios.
See docs/PLAN.md Section D.
"""

import asyncio
import json
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from app.agents.crews.core_banking_crew import run_core_banking_crew
from app.agents.events import event_bus
from app.agents.graph import build_graph
from app.agents.state import LoanWorkflowState
from app.config import settings
from app.mcp_server import tools as mcp_tools
from app.scenarios.presets import get_preset, list_presets
from app.security.auth import get_current_user
from app.security.rate_limit import limiter
from app.security.spend_guard import is_over_cap

# Every route here requires a logged-in user — see app/security/auth.py.
# The SSE stream route can't set an Authorization header (native EventSource
# doesn't support custom headers), so get_current_user also accepts the
# token via a `?token=` query param for that one route.
router = APIRouter(prefix="/api/demo", dependencies=[Depends(get_current_user)])

MAX_UPLOAD_CHARS = 20_000

# Completed runs' final state, keyed by run_id — in-memory only (matches
# EventBus's own ephemeral, per-process design), just enough to support a
# manual reviewer decision on a pending_manual_review run after the graph
# has already finished. Lost on process restart, same as everything else
# that isn't written to the SQLite DB.
_completed_states: dict[str, dict] = {}


class PrepareRequest(BaseModel):
    scenario_id: str | None = None
    uploaded_text: str | None = None


class PrepareResponse(BaseModel):
    run_id: str


@router.get("/scenarios")
async def list_scenarios() -> list[dict]:
    return [
        {
            "scenario_id": p.scenario_id,
            "title": p.title,
            "expected_final_status": p.expected_final_status,
            "raw_input_text": p.raw_input_text,
        }
        for p in list_presets()
    ]


async def _run_graph(run_id: str, source: str, raw_input_text: str, scenario_id: str | None) -> None:
    graph = build_graph()
    initial_state = LoanWorkflowState(
        application_id=run_id,
        source=source,
        raw_input_text=raw_input_text,
        scenario_id=scenario_id,
    )
    try:
        final_state = await graph.ainvoke(initial_state)
        _completed_states[run_id] = final_state
    except Exception as exc:  # noqa: BLE001 - must not leave the SSE stream hanging on error
        logging.getLogger(__name__).exception("Run %s failed", run_id)
        await event_bus.emit(run_id, "error", payload={"message": str(exc)})


@router.post("/prepare", response_model=PrepareResponse)
@limiter.limit(f"{settings.rate_limit_per_hour}/hour")
async def prepare(request: Request, body: PrepareRequest) -> PrepareResponse:
    if is_over_cap():
        raise HTTPException(
            status_code=429,
            detail="Demo temporarily unavailable — daily budget reached, resets at UTC midnight.",
        )

    if body.scenario_id:
        try:
            preset = get_preset(body.scenario_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        source, raw_input_text = "preset", preset.raw_input_text
    elif body.uploaded_text:
        if len(body.uploaded_text) > MAX_UPLOAD_CHARS:
            raise HTTPException(
                status_code=413, detail=f"Input exceeds {MAX_UPLOAD_CHARS} characters."
            )
        source, raw_input_text = "upload", body.uploaded_text
    else:
        raise HTTPException(status_code=400, detail="Provide either scenario_id or uploaded_text.")

    run_id = uuid.uuid4().hex
    # Kick off the graph run immediately — don't wait for the SSE stream to
    # connect. The EventBus buffers everything, so a stream that connects a
    # few hundred ms late still sees run_started and everything after it.
    asyncio.create_task(_run_graph(run_id, source, raw_input_text, body.scenario_id))
    await event_bus.emit(run_id, "run_started", payload={"source": source})
    return PrepareResponse(run_id=run_id)


class ManualApproveResponse(BaseModel):
    final_status: str
    core_banking_result: dict
    document_status_history: list[dict]


@router.post("/run/{run_id}/approve", response_model=ManualApproveResponse)
async def manual_approve(run_id: str) -> ManualApproveResponse:
    """Lets a reviewer manually approve a run that landed on pending_manual_review —
    runs the same core-banking write the graph's own update_core_banking node does,
    since that node is otherwise unreachable once compliance_check has already
    routed to manual_review_queue."""
    state = _completed_states.get(run_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Run not found or not yet completed.")
    if state.get("final_status") != "pending_manual_review":
        raise HTTPException(
            status_code=400,
            detail=(
                "Only a run pending manual review can be manually approved "
                f"(current status: {state.get('final_status')})."
            ),
        )

    data = state.get("extracted_data") or {}
    customer_id = (state.get("customer_profile") or {}).get("customer_id")
    result = await run_core_banking_crew(
        application_id=run_id,
        customer_id=customer_id,
        loan_type=state.get("routing_decision") or "consumer_lending",
        loan_amount=float(data.get("loan_amount") or 0),
        term_months=int(data.get("loan_term_months") or 0),
    )
    status_event = await mcp_tools.update_document_status(
        run_id, "approved", "Manually approved by reviewer after manual review"
    )

    state["core_banking_result"] = result.model_dump()
    state["final_status"] = "approved"
    state["document_status_history"] = [*state.get("document_status_history", []), status_event]

    await event_bus.emit(
        run_id,
        "node_end",
        node="manual_override",
        payload={
            "core_banking_result": state["core_banking_result"],
            "final_status": state["final_status"],
            "document_status_history": state["document_status_history"],
        },
    )

    return ManualApproveResponse(
        final_status=state["final_status"],
        core_banking_result=state["core_banking_result"],
        document_status_history=state["document_status_history"],
    )


@router.get("/run/{run_id}/stream")
async def stream_run(run_id: str) -> EventSourceResponse:
    async def event_generator():
        # Plain (unnamed) SSE frames — the event's own "type" field carries the
        # kind, so the frontend's onmessage handler doesn't need to know every
        # event type in advance via addEventListener.
        async for event in event_bus.drain(run_id):
            yield {"data": json.dumps(event, default=str)}

    return EventSourceResponse(event_generator())
