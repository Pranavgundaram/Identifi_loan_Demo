// Shared human-readable labels, kept in one place so the hero banner, the
// pipeline steps, and the flow graph describe the same decision the same way.

export const FINAL_STATUS_LABEL: Record<string, string> = {
  approved: "Approved",
  rejected: "Rejected",
  pending_manual_review: "Manual Review Required",
  missing_documents: "Missing Documents",
};

export const ROUTING_LABEL: Record<string, string> = {
  consumer_lending: "Consumer Lending",
  mortgage_underwriting: "Mortgage Underwriting",
  fraud_review: "Fraud Review",
  high_risk_review: "High-Risk Review",
};

export const COMPLIANCE_LABEL: Record<string, string> = {
  pass: "Passed",
  fail: "Failed",
  manual_review: "Manual Review",
};

export const NODE_LABEL: Record<string, string> = {
  intake: "Intake",
  extract_data: "Extract Data",
  route_application: "Route Application",
  compliance_check: "Compliance Check",
  update_core_banking: "Update Core Banking",
  missing_documents: "Missing Documents",
  reject: "Reject",
  manual_review_queue: "Manual Review Queue",
  track_status: "Track Status",
  finalize: "Finalize",
  manual_override: "Reviewer Decision",
};
