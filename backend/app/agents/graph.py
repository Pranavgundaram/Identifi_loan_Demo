"""LangGraph StateGraph for the loan-origination workflow.
See docs/PLAN.md Section B for the node/edge design.
"""

from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from app.agents.a2a.message_envelope import build_message
from app.agents.crews.compliance_crew import run_compliance_crew
from app.agents.crews.core_banking_crew import run_core_banking_crew, run_status_tracking_crew
from app.agents.crews.routing_crew import run_routing_crew
from app.agents.events import event_bus
from app.agents.state import LoanWorkflowState
from app.config import settings
from app.mcp_server import tools as mcp_tools


class ExtractedLoanData(BaseModel):
    applicant_name: str | None = None
    married: bool | None = None
    dependents: int | None = None
    education: str | None = None
    self_employed: bool | None = None
    employer: str | None = None
    applicant_income: float | None = None
    coapplicant_income: float | None = None
    loan_amount: float | None = None
    loan_term_months: int | None = None
    property_area: str | None = None
    dob: str | None = None
    ssn_last4: str | None = None


REQUIRED_FIELDS = [
    "applicant_name",
    "applicant_income",
    "loan_amount",
    "loan_term_months",
    "property_area",
]
# 3 of 5 required fields missing (as in the missing_docs preset) yields a
# score of 0.4; a single missing field yields 0.8. 0.65 cleanly separates
# "a couple of fields missing" from "materially incomplete".
MISSING_DOCS_THRESHOLD = 0.65


def _extraction_confidence(data: ExtractedLoanData) -> float:
    present = sum(1 for f in REQUIRED_FIELDS if getattr(data, f) not in (None, ""))
    return present / len(REQUIRED_FIELDS)


async def _emit(application_id: str, event_type: str, node: str, payload=None) -> None:
    await event_bus.emit(application_id, event_type, node=node, payload=payload)


def _log_tool_call(state: LoanWorkflowState, tool_name: str, args: dict, result) -> list[dict]:
    entry = {"tool": tool_name, "args": args, "result": result}
    return [*state.mcp_tool_calls, entry]


async def intake(state: LoanWorkflowState) -> dict:
    await _emit(state.application_id, "node_start", "intake")
    result = await mcp_tools.update_document_status(
        state.application_id, "received", "Application intake started"
    )
    updates = {
        "document_status_history": [*state.document_status_history, result],
        "mcp_tool_calls": _log_tool_call(
            state, "update_document_status", {"status": "received"}, result
        ),
    }
    await _emit(state.application_id, "node_end", "intake", payload=updates)
    return updates


async def extract_data(state: LoanWorkflowState) -> dict:
    await _emit(state.application_id, "node_start", "extract_data")
    llm = ChatOpenAI(model=settings.model_name, max_tokens=2048)
    structured_llm = llm.with_structured_output(ExtractedLoanData)
    prompt = (
        "Extract structured loan-application fields from this raw applicant text. "
        "Leave a field null if it is not stated or only vaguely implied — do not guess.\n\n"
        f"{state.raw_input_text}"
    )
    extracted: ExtractedLoanData = await structured_llm.ainvoke(prompt)
    confidence = _extraction_confidence(extracted)
    updates = {
        "extracted_data": extracted.model_dump(),
        "extraction_confidence": confidence,
    }
    await _emit(state.application_id, "node_end", "extract_data", payload=updates)
    return updates


def route_after_extraction(state: LoanWorkflowState) -> str:
    if (state.extraction_confidence or 0.0) < MISSING_DOCS_THRESHOLD:
        return "missing_documents"
    return "route_application"


async def route_application(state: LoanWorkflowState) -> dict:
    await _emit(state.application_id, "node_start", "route_application")
    applicant_name = (state.extracted_data or {}).get("applicant_name") or ""
    profile = await mcp_tools.lookup_customer_profile(applicant_name)
    routing_result = await run_routing_crew(state.extracted_data or {}, profile)
    updates = {
        "customer_profile": profile,
        "routing_decision": routing_result.routing_decision,
        "mcp_tool_calls": _log_tool_call(
            state, "lookup_customer_profile", {"name_or_id": applicant_name}, profile
        ),
        "a2a_messages": [
            *state.a2a_messages,
            build_message(
                "orchestrator",
                "banking_ops_service",
                "route_application",
                {"routing_decision": routing_result.routing_decision},
            ),
        ],
    }
    await _emit(state.application_id, "node_end", "route_application", payload=updates)
    return updates


async def compliance_check(state: LoanWorkflowState) -> dict:
    await _emit(state.application_id, "node_start", "compliance_check")
    data = state.extracted_data or {}

    kyc_result = await mcp_tools.verify_identity(
        data.get("applicant_name") or "", data.get("dob") or "", data.get("ssn_last4") or ""
    )
    income_result = await mcp_tools.check_income_consistency(
        data.get("applicant_income") or 0, data.get("employer"), data.get("ssn_last4") or ""
    )

    compliance_result = await run_compliance_crew(data)

    tool_calls = _log_tool_call(
        state, "verify_identity", {"ssn_last4": data.get("ssn_last4")}, kyc_result
    )
    tool_calls = [
        *tool_calls,
        {
            "tool": "check_income_consistency",
            "args": {"ssn_last4": data.get("ssn_last4")},
            "result": income_result,
        },
    ]

    updates = {
        "compliance_status": compliance_result.compliance_status,
        "compliance_flags": [{"flag": f} for f in compliance_result.compliance_flags],
        "compliance_rationale": compliance_result.rationale,
        "mcp_tool_calls": tool_calls,
        "a2a_messages": [
            *state.a2a_messages,
            build_message(
                "orchestrator",
                "extraction_service",
                "run_compliance_check",
                {
                    "compliance_status": compliance_result.compliance_status,
                    "flags": compliance_result.compliance_flags,
                    "rationale": compliance_result.rationale,
                },
            ),
        ],
    }
    await _emit(state.application_id, "node_end", "compliance_check", payload=updates)
    return updates


def route_after_compliance(state: LoanWorkflowState) -> str:
    return {
        "fail": "reject",
        "manual_review": "manual_review_queue",
        "pass": "update_core_banking",
    }[state.compliance_status or "manual_review"]


async def update_core_banking(state: LoanWorkflowState) -> dict:
    await _emit(state.application_id, "node_start", "update_core_banking")
    data = state.extracted_data or {}
    customer_id = (state.customer_profile or {}).get("customer_id")
    result = await run_core_banking_crew(
        application_id=state.application_id,
        customer_id=customer_id,
        loan_type=state.routing_decision or "consumer_lending",
        loan_amount=float(data.get("loan_amount") or 0),
        term_months=int(data.get("loan_term_months") or 0),
    )
    updates = {
        "core_banking_result": result.model_dump(),
        "final_status": "approved",
        "a2a_messages": [
            *state.a2a_messages,
            build_message(
                "orchestrator",
                "banking_ops_service",
                "update_core_banking_record",
                result.model_dump(),
            ),
        ],
    }
    await _emit(state.application_id, "node_end", "update_core_banking", payload=updates)
    return updates


async def missing_documents(state: LoanWorkflowState) -> dict:
    await _emit(state.application_id, "node_start", "missing_documents")
    data = state.extracted_data or {}
    missing = [f for f in REQUIRED_FIELDS if not data.get(f)]
    updates = {"final_status": "missing_documents", "missing_fields": missing}
    await _emit(state.application_id, "node_end", "missing_documents", payload=updates)
    return updates


async def reject(state: LoanWorkflowState) -> dict:
    await _emit(state.application_id, "node_start", "reject")
    updates = {"final_status": "rejected"}
    await _emit(state.application_id, "node_end", "reject", payload=updates)
    return updates


async def manual_review_queue(state: LoanWorkflowState) -> dict:
    await _emit(state.application_id, "node_start", "manual_review_queue")
    updates = {"final_status": "pending_manual_review"}
    await _emit(state.application_id, "node_end", "manual_review_queue", payload=updates)
    return updates


async def track_status(state: LoanWorkflowState) -> dict:
    await _emit(state.application_id, "node_start", "track_status")
    note_by_status = {
        "approved": "Loan account created and application approved",
        "rejected": "Application rejected by compliance review",
        "pending_manual_review": "Application routed to manual review queue",
        "missing_documents": "Application incomplete — missing required fields",
    }
    status = state.final_status or "pending_manual_review"
    result = await run_status_tracking_crew(
        state.application_id, status, note_by_status.get(status, "")
    )
    updates = {
        "document_status_history": [*state.document_status_history, result.model_dump()],
        "a2a_messages": [
            *state.a2a_messages,
            build_message(
                "orchestrator", "banking_ops_service", "track_document_status", result.model_dump()
            ),
        ],
    }
    await _emit(state.application_id, "node_end", "track_status", payload=updates)
    return updates


async def finalize(state: LoanWorkflowState) -> dict:
    await _emit(
        state.application_id,
        "done",
        "finalize",
        payload={
            "final_status": state.final_status,
            "routing_decision": state.routing_decision,
            "compliance_status": state.compliance_status,
            "core_banking_result": state.core_banking_result,
        },
    )
    return {}


def build_graph():
    graph = StateGraph(LoanWorkflowState)

    graph.add_node("intake", intake)
    graph.add_node("extract_data", extract_data)
    graph.add_node("route_application", route_application)
    graph.add_node("compliance_check", compliance_check)
    graph.add_node("update_core_banking", update_core_banking)
    graph.add_node("missing_documents", missing_documents)
    graph.add_node("reject", reject)
    graph.add_node("manual_review_queue", manual_review_queue)
    graph.add_node("track_status", track_status)
    graph.add_node("finalize", finalize)

    graph.add_edge(START, "intake")
    graph.add_edge("intake", "extract_data")
    graph.add_conditional_edges(
        "extract_data",
        route_after_extraction,
        {"missing_documents": "missing_documents", "route_application": "route_application"},
    )
    graph.add_edge("route_application", "compliance_check")
    graph.add_conditional_edges(
        "compliance_check",
        route_after_compliance,
        {
            "reject": "reject",
            "manual_review_queue": "manual_review_queue",
            "update_core_banking": "update_core_banking",
        },
    )
    graph.add_edge("update_core_banking", "track_status")
    graph.add_edge("missing_documents", "track_status")
    graph.add_edge("reject", "track_status")
    graph.add_edge("manual_review_queue", "track_status")
    graph.add_edge("track_status", "finalize")
    graph.add_edge("finalize", END)

    return graph.compile()
