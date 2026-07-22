"""Idempotent DB seed: drop-and-recreate schema, then seed scenario fixtures
plus a handful of extra fake customers for "existing customer" lookup variety,
plus a larger bulk batch of Faker-generated customers for scale/realism.
Runs at FastAPI startup and from scripts/run_pipeline_cli.py.
"""

import asyncio
import os
import random

from faker import Faker

from app.db.models import Account, Base, Customer, MockKYCRecord, MockPayrollRecord, User
from app.db.session import async_session_factory, engine
from app.scenarios.presets import list_presets

# Fixed seed so bulk-generated data (and therefore every mock KYC/payroll
# lookup against it) is reproducible across restarts — same spirit as the
# hand-tuned presets/extras, just generated instead of hand-written.
BULK_SEED = 20260721
# Overridable so tests (conftest.py reseeds before every test) aren't stuck
# regenerating thousands of rows dozens of times per run — real app startup
# and run_pipeline_cli both want the full count.
BULK_CUSTOMER_COUNT = int(os.environ.get("SEED_BULK_CUSTOMER_COUNT", "2000"))

# Extra sampled customers (Faker-style names), not tied to any scenario, so
# "existing customer" lookups have some realistic variety beyond the 5 presets.
# Each also gets a MockKYCRecord + MockPayrollRecord (unlike a bare Customer
# row, which alone isn't enough to pass compliance_check's verify_identity /
# check_income_consistency — those key off ssn_last4 in their own tables).
# kyc/income outcomes are deliberately varied so free-text testing against
# these identities exercises different compliance paths, not just clean ones.
EXTRA_CUSTOMERS = [
    {
        "name": "Linda Chen", "dob": "1982-02-11", "ssn_last4": "1120",
        "employer": "Harborview Retail",
        "kyc": {"match": True, "confidence": 0.97},
        "income": {"payroll_reported_income": 5200, "consistent": True, "delta_pct": 0.5},
    },
    {
        "name": "Samuel Osei", "dob": "1975-09-08", "ssn_last4": "3345",
        "employer": "Northgate Manufacturing",
        # KYC mismatch — identity check fails regardless of income.
        "kyc": {"match": False, "confidence": 0.15},
        "income": {"payroll_reported_income": 4800, "consistent": True, "delta_pct": 1.0},
    },
    {
        "name": "Fatima Al-Sayed", "dob": "1993-12-01", "ssn_last4": "7729",
        "employer": "Crestline Health",
        "kyc": {"match": True, "confidence": 0.94},
        # Income inconsistency on its own — clean KYC, broken payroll match.
        "income": {"payroll_reported_income": 2100, "consistent": False, "delta_pct": -65.0},
    },
    {
        "name": "Tomás Rivera", "dob": "1988-04-27", "ssn_last4": "9902",
        "employer": "BluePeak Software",
        "kyc": {"match": True, "confidence": 0.96},
        "income": {"payroll_reported_income": 8800, "consistent": True, "delta_pct": 0.3},
    },
    {
        "name": "Grace Nakamura", "dob": "1979-06-19", "ssn_last4": "4456",
        "employer": "Riverstone Freight",
        # Clean KYC/income but modest income — pair with a large stated loan
        # amount to trigger fraud_score's live loan-to-income ratio check.
        "kyc": {"match": True, "confidence": 0.9},
        "income": {"payroll_reported_income": 3000, "consistent": True, "delta_pct": -1.0},
    },
    {
        "name": "Owen Fitzgerald", "dob": "1966-10-30", "ssn_last4": "6631",
        "employer": "Sable & Co.",
        # Low-confidence KYC match — an "inconclusive" finding, should trigger
        # manual_review via the compliance-lead's rule #2, not a hard fail.
        "kyc": {"match": True, "confidence": 0.55},
        "income": {"payroll_reported_income": 6100, "consistent": True, "delta_pct": 0.8},
    },
    {
        "name": "Ines Kovac", "dob": "1997-01-15", "ssn_last4": "2287",
        "employer": "Aurora Design Studio",
        "kyc": {"match": True, "confidence": 0.93},
        "income": {"payroll_reported_income": 4100, "consistent": True, "delta_pct": -0.2},
    },
    {
        "name": "Benjamin Okoye", "dob": "1984-08-05", "ssn_last4": "5510",
        "employer": "Meridian Logistics",
        "kyc": {"match": True, "confidence": 0.95},
        "income": {"payroll_reported_income": 7300, "consistent": True, "delta_pct": 0.4},
    },
]


def _generate_bulk_customers(reserved_ssns: set[str]) -> list[dict]:
    """Faker-generated customers for scale/realism beyond the hand-tuned
    presets/extras above. Distribution is deliberately mostly-clean (most
    people aren't fraud risks) with a realistic minority of KYC mismatches
    and income inconsistencies, so bulk data reads as a real customer base
    rather than a uniform stress-test fixture."""
    fake = Faker()
    Faker.seed(BULK_SEED)
    rng = random.Random(BULK_SEED)

    available_ssns = [f"{i:04d}" for i in range(10000) if f"{i:04d}" not in reserved_ssns]
    rng.shuffle(available_ssns)
    ssns = available_ssns[:BULK_CUSTOMER_COUNT]

    customers = []
    for ssn in ssns:
        kyc_match = rng.random() < 0.93
        kyc_confidence = rng.uniform(0.85, 0.99) if kyc_match else rng.uniform(0.05, 0.35)

        income_consistent = rng.random() < 0.82
        delta = (
            rng.uniform(-3.0, 3.0)
            if income_consistent
            else rng.choice([1, -1]) * rng.uniform(15.0, 90.0)
        )

        customers.append(
            {
                "name": fake.name(),
                "dob": fake.date_of_birth(minimum_age=21, maximum_age=70).isoformat(),
                "ssn_last4": ssn,
                "employer": fake.company(),
                "existing_customer": rng.random() < 0.75,
                "balance": round(rng.uniform(100, 25_000), 2),
                "kyc": {"match": kyc_match, "confidence": round(kyc_confidence, 2)},
                "income": {
                    "payroll_reported_income": round(rng.uniform(2000, 12_000), 2),
                    "consistent": income_consistent,
                    "delta_pct": round(delta, 1),
                },
            }
        )
    return customers


async def _insert_customer_bundle(session, c: dict) -> None:
    customer = Customer(
        name=c["name"],
        dob=c["dob"],
        ssn_last4=c["ssn_last4"],
        employer=c.get("employer"),
        existing_customer=bool(c.get("existing_customer", True)),
    )
    session.add(customer)
    await session.flush()
    if c.get("existing_customer", True):
        session.add(
            Account(
                customer_id=customer.id,
                account_type="checking",
                balance=c.get("balance", 2500.0),
            )
        )
    session.add(
        MockKYCRecord(
            name=c["name"],
            ssn_last4=c["ssn_last4"],
            true_dob=c["dob"],
            match=c["kyc"]["match"],
            confidence=c["kyc"]["confidence"],
        )
    )
    session.add(
        MockPayrollRecord(
            ssn_last4=c["ssn_last4"],
            payroll_reported_income=c["income"]["payroll_reported_income"],
            consistent=c["income"]["consistent"],
            delta_pct=c["income"]["delta_pct"],
        )
    )


async def seed_db() -> None:
    # Everything below is mock banking/scenario fixture data, rebuilt fresh
    # every startup for a clean demo state — except `users`, which holds
    # real login accounts and must survive a restart, so it's excluded from
    # the drop and only ever created (not recreated) if missing.
    reset_tables = [t for t in Base.metadata.sorted_tables if t.name != User.__tablename__]
    async with engine.begin() as conn:
        await conn.run_sync(lambda sync_conn: Base.metadata.drop_all(sync_conn, tables=reset_tables))
        await conn.run_sync(Base.metadata.create_all)

    reserved_ssns = {c["ssn_last4"] for c in EXTRA_CUSTOMERS}
    reserved_ssns |= {(p.customer_seed["ssn_last4"] or "0000") for p in list_presets()}

    async with async_session_factory() as session:
        for c in EXTRA_CUSTOMERS:
            await _insert_customer_bundle(session, c)

        for preset in list_presets():
            cs = preset.customer_seed
            await _insert_customer_bundle(
                session,
                {
                    "name": cs["name"],
                    "dob": cs["dob"],
                    "ssn_last4": cs["ssn_last4"] or "0000",
                    "employer": cs.get("employer"),
                    "existing_customer": bool(cs.get("existing_customer")),
                    "balance": 8200.0,
                    "kyc": preset.kyc_seed,
                    "income": preset.income_seed,
                },
            )

        for c in _generate_bulk_customers(reserved_ssns):
            await _insert_customer_bundle(session, c)

        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed_db())
    print("Seed complete.")
