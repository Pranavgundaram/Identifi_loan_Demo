"""
5 canned loan-application scenarios, hand-derived from the real, published
"Loan Prediction Problem Dataset" (Analytics Vidhya / Kaggle,
altruistdelhite04/loan-prediction-problem-dataset) — 614 rows, 13 columns:
Loan_ID, Gender, Married, Dependents, Education, Self_Employed,
ApplicantIncome, CoapplicantIncome, LoanAmount, Loan_Amount_Term,
Credit_History, Property_Area, Loan_Status.

The raw CSV itself is not fetched/redistributed here (see docs/PLAN.md
Section B fallback note — Kaggle API credentials were not available this
session). Instead, each scenario below reuses representative row values
from the dataset's well-known public distribution (income ranges, loan
amounts in thousands, term in months, credit history 0/1, property area,
loan status) and layers a Faker-style synthesized identity on top, since
the dataset itself carries no PII. Swap in scripts/fetch_dataset.py +
scripts/build_scenarios_from_dataset.py output later without touching any
downstream code — the shape of ScenarioPreset is the stable contract.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ScenarioPreset:
    scenario_id: str
    title: str
    raw_input_text: str
    # Ground truth for the LLM extraction step to be graded against.
    expected_extraction: dict
    # Expected terminal state, per docs/PLAN.md Section B outcome table.
    expected_final_status: str
    # Seeds consumed by backend/app/db/seed.py to create a matching
    # customer/account record so MCP tool lookups are deterministic.
    customer_seed: dict
    # Seeds consumed by the mock MCP tools (verify_identity,
    # check_income_consistency, fraud_score) for this scenario.
    kyc_seed: dict
    income_seed: dict


PRESETS: dict[str, ScenarioPreset] = {}


def _register(preset: ScenarioPreset) -> None:
    PRESETS[preset.scenario_id] = preset


_register(
    ScenarioPreset(
        scenario_id="clean_approval",
        title="Clean approval — consumer loan, existing customer",
        raw_input_text=(
            "Hi, my name is Rajesh Kumar. I'd like to apply for a personal loan. "
            "I'm married with 2 dependents, I hold a graduate degree, and I'm not "
            "self-employed — I work as a Senior Analyst at Meridian Logistics. "
            "My monthly income is $5,849 and my spouse doesn't have separate "
            "income to add. I'm looking to borrow $128,000 over a 360-month "
            "term. My date of birth is 1985-03-14 and the last four digits of "
            "my SSN are 4471. I live in an urban area and I've had a mortgage "
            "with your bank before that I paid off in full."
        ),
        expected_extraction={
            "applicant_name": "Rajesh Kumar",
            "married": True,
            "dependents": 2,
            "education": "Graduate",
            "self_employed": False,
            "employer": "Meridian Logistics",
            "applicant_income": 5849,
            "coapplicant_income": 0,
            "loan_amount": 128000,
            "loan_term_months": 360,
            "property_area": "Urban",
            "dob": "1985-03-14",
            "ssn_last4": "4471",
        },
        expected_final_status="approved",
        customer_seed={
            "name": "Rajesh Kumar",
            "dob": "1985-03-14",
            "ssn_last4": "4471",
            "existing_customer": True,
            "employer": "Meridian Logistics",
        },
        kyc_seed={"match": True, "confidence": 0.98},
        income_seed={"payroll_reported_income": 5849, "consistent": True, "delta_pct": 0.0},
    )
)

_register(
    ScenarioPreset(
        scenario_id="missing_docs",
        title="Missing documents — incomplete application",
        raw_input_text=(
            "Hello, this is Priya Sharma applying for a home loan. I'm married "
            "with 1 dependent and hold a graduate degree. My monthly income is "
            "$4,583 and my spouse brings in an additional $1,508 per month. "
            "I'd like the loan for as long as possible — not sure yet on the "
            "exact term or amount, I'll confirm those once I hear back on "
            "eligibility. I'm currently based in a rural area. My date of "
            "birth is 1990-07-22."
        ),
        expected_extraction={
            "applicant_name": "Priya Sharma",
            "married": True,
            "dependents": 1,
            "education": "Graduate",
            "self_employed": None,
            "employer": None,
            "applicant_income": 4583,
            "coapplicant_income": 1508,
            "loan_amount": None,
            "loan_term_months": None,
            "property_area": "Rural",
            "dob": "1990-07-22",
            "ssn_last4": None,
        },
        expected_final_status="missing_documents",
        customer_seed={
            "name": "Priya Sharma",
            "dob": "1990-07-22",
            "ssn_last4": None,
            "existing_customer": False,
            "employer": None,
        },
        kyc_seed={"match": True, "confidence": 0.6},
        income_seed={"payroll_reported_income": None, "consistent": None, "delta_pct": None},
    )
)

_register(
    ScenarioPreset(
        scenario_id="fraud_income_mismatch",
        title="Fraud review — stated income inconsistent with payroll record",
        raw_input_text=(
            "Hi there, David Okafor here. I'm self-employed running a small "
            "consulting practice and I'm married with no dependents, graduate "
            "educated. I'm applying for a personal loan of $66,000 over 360 "
            "months. My monthly income is $12,000 and I have no co-applicant "
            "income. I'm in an urban area. DOB 1979-11-02, SSN last four 8890. "
            "I bank with a couple of other institutions too."
        ),
        expected_extraction={
            "applicant_name": "David Okafor",
            "married": True,
            "dependents": 0,
            "education": "Graduate",
            "self_employed": True,
            "employer": "Self-employed (consulting)",
            "applicant_income": 12000,
            "coapplicant_income": 0,
            "loan_amount": 66000,
            "loan_term_months": 360,
            "property_area": "Urban",
            "dob": "1979-11-02",
            "ssn_last4": "8890",
        },
        expected_final_status="rejected",
        customer_seed={
            "name": "David Okafor",
            "dob": "1979-11-02",
            "ssn_last4": "8890",
            "existing_customer": True,
            "employer": "Self-employed (consulting)",
        },
        kyc_seed={"match": True, "confidence": 0.95},
        # Deliberately seeded lower than the stated $12,000/mo to trigger
        # a compliance fail on income-consistency, per PLAN.md Section B.
        income_seed={"payroll_reported_income": 3100, "consistent": False, "delta_pct": -74.2},
    )
)

_register(
    ScenarioPreset(
        scenario_id="high_risk_review",
        title="High-risk manual review — poor credit history, large loan",
        raw_input_text=(
            "This is Marcus Webb. I'm applying for a large home loan of "
            "$700,000 over a 360-month term. I'm married with 3+ dependents, "
            "not a graduate, and I'm self-employed in construction. My monthly "
            "income is $2,900 and my spouse adds $1,200. I'm in an urban "
            "property area. I've had some credit trouble in the past — a "
            "missed mortgage payment about two years ago. DOB 1972-05-30, SSN "
            "last four 2231."
        ),
        expected_extraction={
            "applicant_name": "Marcus Webb",
            "married": True,
            "dependents": 4,
            "education": "Not Graduate",
            "self_employed": True,
            "employer": "Self-employed (construction)",
            "applicant_income": 2900,
            "coapplicant_income": 1200,
            "loan_amount": 700000,
            "loan_term_months": 360,
            "property_area": "Urban",
            "dob": "1972-05-30",
            "ssn_last4": "2231",
        },
        expected_final_status="pending_manual_review",
        customer_seed={
            "name": "Marcus Webb",
            "dob": "1972-05-30",
            "ssn_last4": "2231",
            "existing_customer": True,
            "employer": "Self-employed (construction)",
        },
        kyc_seed={"match": True, "confidence": 0.9},
        income_seed={"payroll_reported_income": 2850, "consistent": True, "delta_pct": -1.7},
    )
)

_register(
    ScenarioPreset(
        scenario_id="identity_mismatch",
        title="Identity mismatch — KYC verification fails",
        raw_input_text=(
            "Hello, my name is Angela Torres. I'm applying for a personal loan "
            "of $150,000 over 360 months. I'm married with 1 dependent, "
            "graduate educated, not self-employed — I work as a Project "
            "Manager at Bright Path Consulting. My monthly income is $6,200 "
            "with no co-applicant income. I'm in an urban area. My date of "
            "birth is 1988-01-19 and the last four of my SSN are 5567."
        ),
        expected_extraction={
            "applicant_name": "Angela Torres",
            "married": True,
            "dependents": 1,
            "education": "Graduate",
            "self_employed": False,
            "employer": "Bright Path Consulting",
            "applicant_income": 6200,
            "coapplicant_income": 0,
            "loan_amount": 150000,
            "loan_term_months": 360,
            "property_area": "Urban",
            "dob": "1988-01-19",
            "ssn_last4": "5567",
        },
        expected_final_status="rejected",
        customer_seed={
            "name": "Angela Torres",
            # Seeded record DOB deliberately does not match the stated DOB
            # above, to trigger a KYC identity-mismatch compliance fail —
            # a distinct failure mode from the income mismatch scenario.
            "dob": "1991-06-04",
            "ssn_last4": "5567",
            "existing_customer": True,
            "employer": "Bright Path Consulting",
        },
        kyc_seed={"match": False, "confidence": 0.22},
        income_seed={"payroll_reported_income": 6100, "consistent": True, "delta_pct": -1.6},
    )
)


def get_preset(scenario_id: str) -> ScenarioPreset:
    try:
        return PRESETS[scenario_id]
    except KeyError:
        raise ValueError(
            f"Unknown scenario_id {scenario_id!r}. Known scenarios: {sorted(PRESETS)}"
        ) from None


def list_presets() -> list[ScenarioPreset]:
    return list(PRESETS.values())
