"""3-agent CrewAI crew: KYC/AML Agent (verify_identity), Income-Verification
Agent (check_income_consistency), and a Compliance-Lead Agent that
synthesizes their findings (+ fraud_score) into a single verdict.
See docs/PLAN.md Section B.
"""

from typing import Literal

from crewai import Agent, Crew, Process, Task
from pydantic import BaseModel

from app.agents.llm import get_llm
from app.mcp_server.client_wiring import get_banking_tools_for_crewai


class ComplianceResult(BaseModel):
    compliance_status: Literal["pass", "fail", "manual_review"]
    compliance_flags: list[str]
    rationale: str


async def run_compliance_crew(extracted_data: dict) -> ComplianceResult:
    tools = await get_banking_tools_for_crewai()
    verify_identity_tool = next(t for t in tools if t.name == "verify_identity")
    check_income_tool = next(t for t in tools if t.name == "check_income_consistency")
    fraud_score_tool = next(t for t in tools if t.name == "fraud_score")

    kyc_agent = Agent(
        role="KYC/AML Analyst",
        goal="Verify the applicant's identity against the KYC/AML provider",
        backstory="You confirm applicant identity before any loan can proceed.",
        tools=[verify_identity_tool],
        llm=get_llm(),
        verbose=False,
    )
    income_agent = Agent(
        role="Income Verification Analyst",
        goal="Confirm the applicant's stated income is consistent with payroll/bureau records",
        backstory="You cross-check stated income against external payroll data.",
        tools=[check_income_tool],
        llm=get_llm(),
        verbose=False,
    )
    lead_agent = Agent(
        role="Compliance Lead",
        goal="Synthesize KYC and income findings into a single compliance verdict",
        backstory=(
            "You are the final compliance sign-off before a loan can be approved, "
            "weighing identity verification, income consistency, and fraud risk."
        ),
        tools=[fraud_score_tool],
        llm=get_llm(),
        verbose=False,
    )

    kyc_task = Task(
        description=(
            "Call verify_identity using this applicant's name, date of birth, and "
            f"last-4 SSN, exactly as given here (do not alter them): {extracted_data}. "
            "Report whether the identity matches and the confidence score."
        ),
        expected_output="The verify_identity tool result and a one-sentence summary.",
        agent=kyc_agent,
    )

    income_task = Task(
        description=(
            "Call check_income_consistency with the applicant's stated monthly income, "
            "employer, and SSN last-4 as the applicant_key, exactly as given here: "
            f"{extracted_data}. Report whether the stated income is consistent with the "
            "payroll record."
        ),
        expected_output="The check_income_consistency tool result and a one-sentence summary.",
        agent=income_agent,
    )

    lead_task = Task(
        description=(
            "Step 1: you MUST call the fraud_score tool — do not skip this — with "
            "these four arguments: identity_match (the boolean match value from the "
            "KYC finding above), income_consistent (the boolean consistent value from "
            "the income finding above), loan_amount, and applicant_income (both taken "
            f"from this application data: {extracted_data}).\n\n"
            "Step 2: decide compliance_status by checking these conditions IN THIS EXACT "
            "ORDER, stopping at the first one that matches (a later condition must NOT "
            "override an earlier match — e.g. if condition 1 matches, the status is "
            "'fail' even if fraud_score's flags list is also non-empty):\n"
            "1. 'fail' — ONLY if the KYC identity check came back as an explicit, "
            "confirmed non-match (match is exactly false — a record exists on file and "
            "it does not match), OR income consistency explicitly failed (consistent=false) "
            "with a large delta. Check this FIRST, before looking at fraud_score at all.\n"
            "IMPORTANT: a KYC result of match=null/None (no record on file at all — an "
            "applicant unknown to the system) is NOT a confirmed mismatch and must NOT "
            "trigger 'fail' here. An unverifiable new identity is inconclusive, not fraud "
            "— it belongs in condition 2 below.\n"
            "2. 'manual_review' — only evaluate this if condition 1 did NOT match. "
            "Triggers if fraud_score's returned score >= 0.3, OR its flags list is "
            "non-empty, OR a finding was inconclusive (including match=null/None from an "
            "unknown identity, or consistent=null/None from an unverifiable income check).\n"
            "3. 'pass' — only if neither condition above matched.\n"
            "Copy every flag from fraud_score's flags list into compliance_flags, plus "
            "any other concrete concern as a short string."
        ),
        expected_output="A compliance_status, a list of compliance_flags, and a rationale.",
        agent=lead_agent,
        context=[kyc_task, income_task],
        output_pydantic=ComplianceResult,
    )

    crew = Crew(
        agents=[kyc_agent, income_agent, lead_agent],
        tasks=[kyc_task, income_task, lead_task],
        process=Process.sequential,
        verbose=False,
    )
    output = await crew.kickoff_async()
    return output.pydantic
