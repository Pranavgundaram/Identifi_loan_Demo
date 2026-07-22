"""Core-Banking-Update Agent (writes the loan account record) and
Status-Tracking Agent (writes/reads document status history).
See docs/PLAN.md Section B.
"""

from crewai import Agent, Crew, Process, Task
from pydantic import BaseModel

from app.agents.llm import get_llm
from app.mcp_server.client_wiring import get_banking_tools_for_crewai


class CoreBankingResult(BaseModel):
    account_id: int
    reference_number: str
    status: str


class StatusTrackingResult(BaseModel):
    event_id: int
    status: str


async def run_core_banking_crew(
    application_id: str,
    customer_id: int | None,
    loan_type: str,
    loan_amount: float,
    term_months: int,
) -> CoreBankingResult:
    tools = await get_banking_tools_for_crewai()
    write_tool = next(t for t in tools if t.name == "core_banking_create_or_update_loan_account")

    agent = Agent(
        role="Core Banking Update Specialist",
        goal="Write the approved loan into the core banking system",
        backstory="You post approved loans into the bank's core account records.",
        tools=[write_tool],
        llm=get_llm(),
        verbose=False,
    )
    task = Task(
        description=(
            "Call core_banking_create_or_update_loan_account with exactly these "
            f"arguments: application_id={application_id!r}, customer_id={customer_id!r}, "
            f"loan_type={loan_type!r}, loan_amount={loan_amount!r}, "
            f"term_months={term_months!r}, status='active'. Report the resulting "
            "account_id, reference_number, and status."
        ),
        expected_output="The account_id, reference_number, and status from the tool result.",
        agent=agent,
        output_pydantic=CoreBankingResult,
    )
    crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
    output = await crew.kickoff_async()
    return output.pydantic


async def run_status_tracking_crew(application_id: str, status: str, note: str) -> StatusTrackingResult:
    tools = await get_banking_tools_for_crewai()
    write_tool = next(t for t in tools if t.name == "update_document_status")

    agent = Agent(
        role="Document Status Tracker",
        goal="Record document/application status transitions for audit and UI display",
        backstory="You keep the application's status history accurate and up to date.",
        tools=[write_tool],
        llm=get_llm(),
        verbose=False,
    )
    task = Task(
        description=(
            f"Call update_document_status with application_id={application_id!r}, "
            f"status={status!r}, note={note!r}. Report the resulting event_id and status."
        ),
        expected_output="The event_id and status from the tool result.",
        agent=agent,
        output_pydantic=StatusTrackingResult,
    )
    crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
    output = await crew.kickoff_async()
    return output.pydantic
