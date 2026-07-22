"use client";

import { StatusBadge, complianceStatusKind, finalStatusKind } from "./StatusBadge";
import { COMPLIANCE_LABEL, FINAL_STATUS_LABEL, ROUTING_LABEL } from "@/lib/labels";
import type { RunState } from "@/lib/types";

function money(n: number | null | undefined): string {
  if (n == null) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(n);
}

const ACCENT_BORDER: Record<string, string> = {
  approved: "#34d399",
  rejected: "#f87171",
  pending_manual_review: "#fbbf24",
  missing_documents: "#fbbf24",
};

const CALLOUT_STYLE: Record<string, string> = {
  approved: "border-emerald-500/30 bg-emerald-500/5",
  rejected: "border-red-500/30 bg-red-500/5",
  pending_manual_review: "border-amber-500/30 bg-amber-500/5",
  missing_documents: "border-amber-500/30 bg-amber-500/5",
};

export default function ResultHero({
  state,
  running,
  errored,
}: {
  state: RunState;
  running: boolean;
  errored: boolean;
}) {
  const applicant = state.extracted_data;
  const finalStatus = state.final_status;
  const accentColor = errored
    ? "#f87171"
    : finalStatus
      ? (ACCENT_BORDER[finalStatus] ?? "var(--border)")
      : "var(--border)";

  const whyContent =
    finalStatus === "missing_documents" ? (
      state.missing_fields && state.missing_fields.length > 0 ? (
        <>
          Missing required field{state.missing_fields.length > 1 ? "s" : ""}:{" "}
          {state.missing_fields.map((f) => f.replace(/_/g, " ")).join(", ")}
          {state.extraction_confidence != null &&
            ` — extraction confidence was ${Math.round(state.extraction_confidence * 100)}%, below the 65% threshold required to proceed automatically.`}
        </>
      ) : (
        "Extraction confidence was below the 65% threshold required to proceed automatically."
      )
    ) : state.compliance_rationale && finalStatus ? (
      state.compliance_rationale
    ) : null;

  return (
    <div
      className="rounded-xl border border-[var(--border)] bg-[var(--panel)] p-6 transition-[border-left-color] duration-500"
      style={{ borderLeft: `3px solid ${accentColor}` }}
    >
      <div className="flex flex-wrap items-start justify-between gap-6">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-[var(--muted)]">
            {applicant?.applicant_name
              ? `Loan application — ${applicant.applicant_name}`
              : "Loan application"}
          </p>
          <div className="mt-2">
            {errored ? (
              <StatusBadge kind="critical" label="Run failed" size="lg" />
            ) : finalStatus ? (
              <StatusBadge
                kind={finalStatusKind(finalStatus)}
                label={FINAL_STATUS_LABEL[finalStatus] ?? finalStatus}
                size="lg"
              />
            ) : running ? (
              <StatusBadge kind="info" label="Processing…" size="lg" />
            ) : (
              <StatusBadge kind="neutral" label="Waiting to start" size="lg" />
            )}
          </div>
        </div>

        {applicant && (
          <div className="grid grid-cols-2 gap-x-10 gap-y-3 text-sm sm:grid-cols-4">
            <Stat label="Loan amount" value={money(applicant.loan_amount)} />
            <Stat label="Monthly income" value={money(applicant.applicant_income)} />
            <Stat
              label="Term"
              value={applicant.loan_term_months ? `${applicant.loan_term_months} mo` : "—"}
            />
            <Stat label="Property area" value={applicant.property_area ?? "—"} />
          </div>
        )}
      </div>

      {(state.routing_decision || state.compliance_status || state.core_banking_result) && (
        <div className="mt-5 flex flex-wrap gap-2 border-t border-[var(--border)] pt-5">
          {state.routing_decision && (
            <StatusBadge
              kind="info"
              label={`Routed: ${ROUTING_LABEL[state.routing_decision] ?? state.routing_decision}`}
              size="sm"
            />
          )}
          {state.compliance_status && (
            <StatusBadge
              kind={complianceStatusKind(state.compliance_status)}
              label={`Compliance: ${COMPLIANCE_LABEL[state.compliance_status] ?? state.compliance_status}`}
              size="sm"
            />
          )}
          {state.compliance_flags?.map((f, i) => (
            <StatusBadge key={i} kind="warning" label={f.flag.replace(/_/g, " ")} size="sm" />
          ))}
          {state.core_banking_result && (
            <StatusBadge
              kind="good"
              label={`Account ${state.core_banking_result.reference_number}`}
              size="sm"
            />
          )}
        </div>
      )}

      {whyContent && finalStatus && (
        <div
          className={`animate-fade-in-up mt-4 flex gap-2.5 rounded-lg border p-3.5 text-sm text-[var(--muted)] ${CALLOUT_STYLE[finalStatus] ?? "border-[var(--border)] bg-white/[0.02]"}`}
        >
          <span aria-hidden className="mt-0.5 shrink-0" style={{ color: accentColor }}>
            ⓘ
          </span>
          <p>
            <span className="font-medium text-[var(--text)]">Why: </span>
            {whyContent}
          </p>
        </div>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-[11px] uppercase tracking-wide text-[var(--muted)]">{label}</p>
      <p className="mt-0.5 text-base font-medium">{value}</p>
    </div>
  );
}
