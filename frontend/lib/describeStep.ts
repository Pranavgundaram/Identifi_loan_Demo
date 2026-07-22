import { COMPLIANCE_LABEL, FINAL_STATUS_LABEL, ROUTING_LABEL } from "./labels";
import type {
  ComplianceStatus,
  CoreBankingResult,
  CustomerProfile,
  ExtractedData,
  FinalStatus,
} from "./types";

function pct(n: number | null | undefined): string {
  return n == null ? "—" : `${Math.round(n * 100)}%`;
}

// Turns a node's raw state-update payload into one plain-English sentence,
// so the demo reads as a decision narrative instead of a JSON dump.
export function describeStep(node: string, payload: Record<string, unknown> | null): string {
  const p = payload ?? {};
  switch (node) {
    case "intake":
      return "Application received and logged in the document status history.";

    case "extract_data": {
      const extracted = p.extracted_data as ExtractedData | undefined;
      const confidence = p.extraction_confidence as number | undefined;
      const name = extracted?.applicant_name;
      return `Extracted structured fields from the raw application text${
        name ? ` for ${name}` : ""
      } — extraction confidence ${pct(confidence)}.`;
    }

    case "route_application": {
      const decision = p.routing_decision as string | undefined;
      const profile = p.customer_profile as CustomerProfile | undefined;
      const team = (decision && ROUTING_LABEL[decision]) ?? decision ?? "an internal";
      const customerNote =
        profile?.found == null ? "" : profile.found ? " — existing customer" : " — new customer";
      return `Routed to the ${team} team${customerNote}.`;
    }

    case "compliance_check": {
      const status = p.compliance_status as ComplianceStatus | undefined;
      const flags = (p.compliance_flags as { flag: string }[] | undefined) ?? [];
      const label = (status && COMPLIANCE_LABEL[status]) ?? status ?? "reviewed";
      const flagNote = flags.length
        ? ` (${flags.map((f) => f.flag.replace(/_/g, " ")).join(", ")})`
        : "";
      return `KYC identity and income checks ran — compliance ${label.toLowerCase()}${flagNote}.`;
    }

    case "update_core_banking": {
      const result = p.core_banking_result as CoreBankingResult | undefined;
      return `Loan account created in the core banking system — reference ${
        result?.reference_number ?? "—"
      }.`;
    }

    case "missing_documents": {
      const missing = (p.missing_fields as string[] | undefined) ?? [];
      return missing.length
        ? `Application flagged as incomplete — missing ${missing.map((f) => f.replace(/_/g, " ")).join(", ")}.`
        : "Application flagged as incomplete — one or more required fields are missing.";
    }

    case "reject":
      return "Application rejected based on the compliance review outcome.";

    case "manual_review_queue":
      return "Application queued for manual underwriting review.";

    case "track_status":
      return "Document status history updated for this application.";

    case "finalize": {
      const status = p.final_status as FinalStatus | undefined;
      return `Final decision recorded: ${(status && FINAL_STATUS_LABEL[status]) ?? status ?? "—"}.`;
    }

    case "manual_override": {
      const result = p.core_banking_result as CoreBankingResult | undefined;
      return `Manually approved by a reviewer — loan account created, reference ${
        result?.reference_number ?? "—"
      }.`;
    }

    default:
      return "";
  }
}
