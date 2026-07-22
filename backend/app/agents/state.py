"""Shared LangGraph state schema for the loan-origination workflow."""

from typing import Literal

from pydantic import BaseModel, Field


class LoanWorkflowState(BaseModel):
    application_id: str
    source: Literal["preset", "upload"]
    raw_input_text: str
    scenario_id: str | None = None

    extracted_data: dict | None = None
    extraction_confidence: float | None = None
    missing_fields: list[str] = Field(default_factory=list)

    routing_decision: str | None = None
    customer_profile: dict | None = None

    compliance_flags: list[dict] = Field(default_factory=list)
    compliance_status: Literal["pass", "fail", "manual_review"] | None = None
    compliance_rationale: str | None = None

    core_banking_result: dict | None = None
    document_status_history: list[dict] = Field(default_factory=list)

    a2a_messages: list[dict] = Field(default_factory=list)
    mcp_tool_calls: list[dict] = Field(default_factory=list)

    errors: list[str] = Field(default_factory=list)
    final_status: (
        Literal["approved", "rejected", "pending_manual_review", "missing_documents"] | None
    ) = None
