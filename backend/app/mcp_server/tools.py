"""Tool implementations backing the mock-banking MCP server.
Each function owns its own DB session since MCP tool calls are stateless
from the server's perspective. See docs/PLAN.md Section C for the tool spec.
"""

from datetime import datetime, timezone

from sqlalchemy import select

from app.db.models import (
    Account,
    Customer,
    DocumentStatusEvent,
    LoanAccount,
    MockKYCRecord,
    MockPayrollRecord,
)
from app.db.session import async_session_factory


async def lookup_customer_profile(name_or_id: str) -> dict:
    async with async_session_factory() as session:
        result = await session.execute(
            select(Customer).where(Customer.name.ilike(f"%{name_or_id}%"))
        )
        customer = result.scalars().first()
        if customer is None:
            return {"found": False}

        acct_result = await session.execute(
            select(Account).where(Account.customer_id == customer.id)
        )
        accounts = acct_result.scalars().all()
        return {
            "found": True,
            "customer_id": customer.id,
            "name": customer.name,
            "existing_customer": customer.existing_customer,
            "employer": customer.employer,
            "accounts": [
                {"account_id": a.id, "account_type": a.account_type, "balance": a.balance}
                for a in accounts
            ],
        }


async def verify_identity(name: str, dob: str, id_last4: str) -> dict:
    """Mock external KYC/AML provider lookup. Deterministic per seeded scenario."""
    async with async_session_factory() as session:
        result = await session.execute(
            select(MockKYCRecord).where(MockKYCRecord.ssn_last4 == id_last4)
        )
        record = result.scalars().first()
        if record is None:
            # No record on file — distinct from a confirmed mismatch. This is
            # an unverifiable/new identity, not evidence of fraud, so `match`
            # is None (inconclusive) rather than False (definite non-match).
            # See compliance_crew.py's lead_task rule: only an explicit
            # `match: false` triggers an automatic fail; None routes to
            # manual_review instead.
            return {
                "match": None,
                "confidence": 0.0,
                "source": "MockKYCProvider",
                "note": "no identity record on file",
            }
        return {
            "match": record.match,
            "confidence": record.confidence,
            "source": "MockKYCProvider",
            "dob_on_file": record.true_dob,
            "dob_matches": record.true_dob == dob,
        }


async def check_income_consistency(
    stated_income: float, employer: str | None, applicant_key: str
) -> dict:
    """Mock payroll/bureau consistency check, keyed by SSN last-4."""
    async with async_session_factory() as session:
        result = await session.execute(
            select(MockPayrollRecord).where(MockPayrollRecord.ssn_last4 == applicant_key)
        )
        record = result.scalars().first()
        if record is None or record.payroll_reported_income is None:
            return {"consistent": None, "payroll_reported_income": None, "delta_pct": None}
        return {
            "consistent": record.consistent,
            "payroll_reported_income": record.payroll_reported_income,
            "delta_pct": record.delta_pct,
        }


async def fraud_score(
    identity_match: bool | None,
    income_consistent: bool | None,
    loan_amount: float,
    applicant_income: float,
) -> dict:
    """Pure heuristic fraud score from prior KYC/income findings + loan-to-income ratio.
    Explicit typed params (rather than a free-form payload dict) so tool-calling models
    get a fully-specified schema instead of guessing what keys to fill in."""
    flags: list[str] = []
    score = 0.0

    if identity_match is False:
        flags.append("identity_mismatch")
        score += 0.6

    if income_consistent is False:
        flags.append("income_inconsistent")
        score += 0.5

    loan_amount = loan_amount or 0
    applicant_income = applicant_income or 1
    if loan_amount and applicant_income and loan_amount / max(applicant_income * 12, 1) > 8:
        flags.append("high_loan_to_income_ratio")
        # Weighted to land in the compliance crew's "elevated" manual_review
        # band (roughly 0.3-0.6, see compliance_crew.py's lead_task prompt) on
        # its own — a >8x ratio is a real risk signal even with no other flags.
        score += 0.35

    score = min(score, 1.0)
    return {"fraud_score": round(score, 2), "flags": flags}


async def core_banking_create_or_update_loan_account(
    customer_id: int | None,
    application_id: str,
    loan_type: str,
    loan_amount: float,
    term_months: int,
    status: str = "active",
) -> dict:
    async with async_session_factory() as session:
        result = await session.execute(
            select(LoanAccount).where(LoanAccount.application_id == application_id)
        )
        loan = result.scalars().first()
        reference_number = f"LN-{application_id[:8].upper()}"

        if loan is None:
            loan = LoanAccount(
                application_id=application_id,
                customer_id=customer_id,
                loan_type=loan_type,
                loan_amount=loan_amount,
                term_months=term_months,
                status=status,
                reference_number=reference_number,
            )
            session.add(loan)
        else:
            loan.status = status
            loan.loan_amount = loan_amount
            loan.term_months = term_months

        await session.commit()
        await session.refresh(loan)
        return {
            "account_id": loan.id,
            "reference_number": loan.reference_number,
            "status": loan.status,
        }


async def update_document_status(application_id: str, status: str, note: str | None = None) -> dict:
    async with async_session_factory() as session:
        event = DocumentStatusEvent(application_id=application_id, status=status, note=note)
        session.add(event)
        await session.commit()
        await session.refresh(event)
        return {
            "event_id": event.id,
            "application_id": application_id,
            "status": status,
            "note": note,
            "ts": event.created_at.replace(tzinfo=timezone.utc).isoformat(),
        }


async def get_document_status(application_id: str) -> dict:
    async with async_session_factory() as session:
        result = await session.execute(
            select(DocumentStatusEvent)
            .where(DocumentStatusEvent.application_id == application_id)
            .order_by(DocumentStatusEvent.created_at)
        )
        events = result.scalars().all()
        return {
            "application_id": application_id,
            "history": [
                {
                    "status": e.status,
                    "note": e.note,
                    "ts": e.created_at.replace(tzinfo=timezone.utc).isoformat(),
                }
                for e in events
            ],
        }
