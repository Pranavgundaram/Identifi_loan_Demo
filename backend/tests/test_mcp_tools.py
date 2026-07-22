"""Unit tests for the mock-banking MCP tool implementations, run directly
against the seeded SQLite DB (no MCP transport, no LLM calls).
"""

import pytest

from app.mcp_server import tools


pytestmark = pytest.mark.usefixtures("seeded_db")


class TestLookupCustomerProfile:
    async def test_finds_seeded_scenario_customer(self):
        result = await tools.lookup_customer_profile("Rajesh")
        assert result["found"] is True
        assert result["name"] == "Rajesh Kumar"
        assert result["existing_customer"] is True
        assert len(result["accounts"]) == 1

    async def test_unknown_customer_not_found(self):
        result = await tools.lookup_customer_profile("Nobody McNoexist")
        assert result == {"found": False}


class TestVerifyIdentity:
    async def test_matching_identity(self):
        result = await tools.verify_identity("Rajesh Kumar", "1985-03-14", "4471")
        assert result["match"] is True
        assert result["confidence"] == pytest.approx(0.98)
        assert result["dob_matches"] is True
        assert result["source"] == "MockKYCProvider"

    async def test_identity_mismatch_scenario(self):
        # Seeded true_dob (1991-06-04) deliberately differs from the stated
        # DOB in the scenario's raw application text (1988-01-19).
        result = await tools.verify_identity("Angela Torres", "1988-01-19", "5567")
        assert result["match"] is False
        assert result["dob_matches"] is False

    async def test_unknown_ssn_is_inconclusive_not_a_mismatch(self):
        # "0000" is reserved by db/seed.py as the placeholder ssn_last4 for
        # presets with no stated SSN (e.g. missing_docs), so it's not a safe
        # "unknown" probe — use an SSN no seed fixture registers instead.
        # An unknown identity is inconclusive (routes to manual_review), not
        # a confirmed mismatch (which would auto-fail) — see tools.py.
        result = await tools.verify_identity("Nobody", "2000-01-01", "9999")
        assert result == {
            "match": None,
            "confidence": 0.0,
            "source": "MockKYCProvider",
            "note": "no identity record on file",
        }


class TestCheckIncomeConsistency:
    async def test_inconsistent_income_scenario(self):
        result = await tools.check_income_consistency(12000, "Self-employed", "8890")
        assert result["consistent"] is False
        assert result["payroll_reported_income"] == 3100
        assert result["delta_pct"] == pytest.approx(-74.2)

    async def test_consistent_income_scenario(self):
        result = await tools.check_income_consistency(5849, "Meridian Logistics", "4471")
        assert result["consistent"] is True

    async def test_unknown_applicant_is_inconclusive(self):
        result = await tools.check_income_consistency(1000, None, "9999")
        assert result == {"consistent": None, "payroll_reported_income": None, "delta_pct": None}


class TestFraudScore:
    async def test_clean_payload_scores_zero(self):
        result = await tools.fraud_score(
            identity_match=True,
            income_consistent=True,
            loan_amount=128000,
            applicant_income=5849,
        )
        assert result == {"fraud_score": 0.0, "flags": []}

    async def test_identity_mismatch_flagged(self):
        result = await tools.fraud_score(
            identity_match=False, income_consistent=None, loan_amount=0, applicant_income=0
        )
        assert "identity_mismatch" in result["flags"]
        assert result["fraud_score"] >= 0.6

    async def test_income_inconsistency_flagged(self):
        result = await tools.fraud_score(
            identity_match=None, income_consistent=False, loan_amount=0, applicant_income=0
        )
        assert "income_inconsistent" in result["flags"]

    async def test_high_loan_to_income_ratio_flagged(self):
        result = await tools.fraud_score(
            identity_match=None, income_consistent=None, loan_amount=700000, applicant_income=2900
        )
        assert "high_loan_to_income_ratio" in result["flags"]

    async def test_score_caps_at_one(self):
        result = await tools.fraud_score(
            identity_match=False,
            income_consistent=False,
            loan_amount=700000,
            applicant_income=2900,
        )
        assert result["fraud_score"] <= 1.0


class TestCoreBankingWrite:
    async def test_creates_new_loan_account(self):
        result = await tools.core_banking_create_or_update_loan_account(
            customer_id=None,
            application_id="test-app-001",
            loan_type="consumer_lending",
            loan_amount=50000,
            term_months=120,
        )
        assert result["status"] == "active"
        assert result["reference_number"] == "LN-TEST-APP"

    async def test_updates_existing_loan_by_application_id(self):
        first = await tools.core_banking_create_or_update_loan_account(
            customer_id=None,
            application_id="test-app-002",
            loan_type="consumer_lending",
            loan_amount=50000,
            term_months=120,
        )
        second = await tools.core_banking_create_or_update_loan_account(
            customer_id=None,
            application_id="test-app-002",
            loan_type="consumer_lending",
            loan_amount=75000,
            term_months=180,
        )
        assert second["account_id"] == first["account_id"]


class TestDocumentStatus:
    async def test_write_then_read_history_in_order(self):
        await tools.update_document_status("doc-app-001", "received", "Intake started")
        await tools.update_document_status("doc-app-001", "approved", "Loan approved")

        history = await tools.get_document_status("doc-app-001")
        statuses = [e["status"] for e in history["history"]]
        assert statuses == ["received", "approved"]
