"""FastMCP server exposing the mock-banking toolset over stdio."""

from mcp.server.fastmcp import FastMCP

from app.mcp_server import tools as impl

mcp = FastMCP("mock-banking")

mcp.tool(
    name="lookup_customer_profile",
    description="Look up an existing customer + account summary by name or id. Returns {found: false} if unknown.",
)(impl.lookup_customer_profile)

mcp.tool(
    name="verify_identity",
    description="Mock external KYC/AML identity verification for a given name, date of birth, and last-4 SSN.",
)(impl.verify_identity)

mcp.tool(
    name="check_income_consistency",
    description="Mock payroll/bureau check of stated income against a payroll record, keyed by SSN last-4.",
)(impl.check_income_consistency)

mcp.tool(
    name="fraud_score",
    description=(
        "Compute a mock heuristic fraud score and flags from the KYC identity-match "
        "result, income-consistency result, and loan amount vs. applicant income."
    ),
)(impl.fraud_score)

mcp.tool(
    name="core_banking_create_or_update_loan_account",
    description="Write (create or update) a loan account record in the core banking system.",
)(impl.core_banking_create_or_update_loan_account)

mcp.tool(
    name="update_document_status",
    description="Append a document-status-history event for a loan application.",
)(impl.update_document_status)

mcp.tool(
    name="get_document_status",
    description="Read the document-status history for a loan application.",
)(impl.get_document_status)


if __name__ == "__main__":
    mcp.run(transport="stdio")
