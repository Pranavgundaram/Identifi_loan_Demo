export type FinalStatus =
  | "approved"
  | "rejected"
  | "pending_manual_review"
  | "missing_documents";

export type ComplianceStatus = "pass" | "fail" | "manual_review";

export interface ScenarioSummary {
  scenario_id: string;
  title: string;
  expected_final_status: FinalStatus;
  raw_input_text: string;
}

export interface PrepareResponse {
  run_id: string;
}

export type SSEEventType =
  | "run_started"
  | "node_start"
  | "node_end"
  | "mcp_tool_call"
  | "mcp_tool_result"
  | "a2a_message_sent"
  | "a2a_message_received"
  | "status_update"
  | "error"
  | "done";

export interface RunEvent {
  type: SSEEventType;
  run_id: string;
  node: string | null;
  timestamp: number;
  payload: unknown;
}

// The 10 LangGraph nodes, in the order the demo pipeline runs them.
// See backend/app/agents/graph.py build_graph().
export const GRAPH_NODES = [
  "intake",
  "extract_data",
  "route_application",
  "compliance_check",
  "update_core_banking",
  "missing_documents",
  "reject",
  "manual_review_queue",
  "track_status",
  "finalize",
] as const;

export type GraphNodeId = (typeof GRAPH_NODES)[number];

export type NodeStatus = "pending" | "active" | "done" | "error";

export interface ExtractedData {
  applicant_name?: string | null;
  married?: boolean | null;
  dependents?: number | null;
  education?: string | null;
  self_employed?: boolean | null;
  employer?: string | null;
  applicant_income?: number | null;
  coapplicant_income?: number | null;
  loan_amount?: number | null;
  loan_term_months?: number | null;
  property_area?: string | null;
  dob?: string | null;
  ssn_last4?: string | null;
}

export interface CustomerProfile {
  found: boolean;
  customer_id?: number;
  name?: string;
  existing_customer?: boolean;
  employer?: string | null;
  accounts?: { account_id: number; account_type: string; balance: number }[];
}

export interface McpToolCall {
  tool: string;
  args: Record<string, unknown>;
  result: unknown;
}

export interface A2AMessage {
  task_id: string;
  sender: string;
  receiver: string;
  message_type: string;
  payload: unknown;
  timestamp: number;
}

export interface CoreBankingResult {
  account_id: number;
  reference_number: string;
  status: string;
}

export interface DocumentStatusEvent {
  event_id?: number;
  status: string;
  note?: string | null;
  ts?: string;
}

// Folded from every node_end/done event's payload — the same accumulation
// backend/scripts/run_pipeline_cli.py does over LoanWorkflowState updates.
export interface RunState {
  extracted_data?: ExtractedData | null;
  extraction_confidence?: number | null;
  missing_fields?: string[];
  routing_decision?: string | null;
  customer_profile?: CustomerProfile | null;
  compliance_status?: ComplianceStatus | null;
  compliance_flags?: { flag: string }[];
  compliance_rationale?: string | null;
  core_banking_result?: CoreBankingResult | null;
  document_status_history?: DocumentStatusEvent[];
  mcp_tool_calls?: McpToolCall[];
  a2a_messages?: A2AMessage[];
  final_status?: FinalStatus | null;
}
