"""SQLAlchemy models for the mock banking backend (see docs/PLAN.md Section C)."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    """A demo-app login account — unrelated to the mock banking Customer
    model above (that's the loan applicant data the agents operate on;
    this is who's allowed to operate the demo UI at all)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    dob: Mapped[str] = mapped_column(String, nullable=False)
    ssn_last4: Mapped[str] = mapped_column(String, nullable=False)
    employer: Mapped[str | None] = mapped_column(String, nullable=True)
    existing_customer: Mapped[bool] = mapped_column(Boolean, default=True)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), nullable=False)
    account_type: Mapped[str] = mapped_column(String, default="checking")
    balance: Mapped[float] = mapped_column(Float, default=0.0)


class LoanAccount(Base):
    __tablename__ = "loan_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    loan_type: Mapped[str] = mapped_column(String, nullable=False)
    loan_amount: Mapped[float] = mapped_column(Float, nullable=False)
    term_months: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String, default="pending")
    reference_number: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class DocumentStatusEvent(Base):
    __tablename__ = "document_status_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String, nullable=False)
    note: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class MockKYCRecord(Base):
    """Deterministic seed for the mock external KYC/AML provider (verify_identity)."""

    __tablename__ = "mock_kyc_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    ssn_last4: Mapped[str] = mapped_column(String, nullable=False, index=True)
    true_dob: Mapped[str] = mapped_column(String, nullable=False)
    match: Mapped[bool] = mapped_column(Boolean, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)


class MockPayrollRecord(Base):
    """Deterministic seed for the mock payroll/bureau provider (check_income_consistency)."""

    __tablename__ = "mock_payroll_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ssn_last4: Mapped[str] = mapped_column(String, nullable=False, index=True)
    payroll_reported_income: Mapped[float | None] = mapped_column(Float, nullable=True)
    consistent: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    delta_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
