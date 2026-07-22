"""1-agent CrewAI crew: the Routing Agent decides which internal team handles
a loan application, based on loan type/size/keywords and existing-customer
status (see docs/PLAN.md Section B node -> implementation table).
"""

from typing import Literal

from crewai import Agent, Crew, Process, Task
from pydantic import BaseModel

from app.agents.llm import get_llm

RoutingDecision = Literal[
    "consumer_lending", "mortgage_underwriting", "fraud_review", "high_risk_review"
]


class RoutingResult(BaseModel):
    routing_decision: RoutingDecision
    rationale: str


async def run_routing_crew(extracted_data: dict, customer_profile: dict) -> RoutingResult:
    agent = Agent(
        role="Loan Routing Specialist",
        goal="Route each loan application to the correct internal team",
        backstory=(
            "You work the intake desk at a bank, triaging incoming loan applications "
            "to the right specialist team before underwriting begins."
        ),
        llm=get_llm(),
        verbose=False,
    )

    task = Task(
        description=(
            "Decide which team should handle this loan application.\n\n"
            f"Extracted application data:\n{extracted_data}\n\n"
            f"Existing-customer lookup result:\n{customer_profile}\n\n"
            "Routing rules:\n"
            "- 'mortgage_underwriting': loan is for property/real-estate/home purchase, "
            "or loan_amount is large (roughly $300,000+).\n"
            "- 'fraud_review': the application data itself contains signals of "
            "inconsistency or suspicious framing (e.g. self-employed with high stated "
            "income and no verifiable employer detail).\n"
            "- 'high_risk_review': applicant has a poor/limited credit history signal, "
            "large loan relative to income, or 4+ dependents combined with modest income.\n"
            "- 'consumer_lending': everything else (the default path for a "
            "straightforward personal loan from a clear applicant).\n"
            "Pick exactly one."
        ),
        expected_output="A routing_decision (one of the 4 categories) and a one-sentence rationale.",
        agent=agent,
        output_pydantic=RoutingResult,
    )

    crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
    output = await crew.kickoff_async()
    return output.pydantic
