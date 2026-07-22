"use client";

import type { ScenarioSummary } from "@/lib/types";

const STATUS_LABEL: Record<string, string> = {
  approved: "Approved",
  rejected: "Rejected",
  pending_manual_review: "Manual review",
  missing_documents: "Missing documents",
};

const STATUS_ICON: Record<string, string> = {
  approved: "✓",
  rejected: "✕",
  pending_manual_review: "◐",
  missing_documents: "◐",
};

const STATUS_STYLE: Record<string, { text: string; bar: string; ring: string }> = {
  approved: { text: "text-emerald-400", bar: "bg-emerald-500", ring: "hover:border-emerald-500/50" },
  rejected: { text: "text-red-400", bar: "bg-red-500", ring: "hover:border-red-500/50" },
  pending_manual_review: { text: "text-amber-400", bar: "bg-amber-500", ring: "hover:border-amber-500/50" },
  missing_documents: { text: "text-amber-400", bar: "bg-amber-500", ring: "hover:border-amber-500/50" },
};

export default function ScenarioPicker({
  scenarios,
  onPick,
  disabled,
}: {
  scenarios: ScenarioSummary[];
  onPick: (scenario: ScenarioSummary) => void;
  disabled: boolean;
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {scenarios.map((s, i) => {
        const style = STATUS_STYLE[s.expected_final_status] ?? {
          text: "text-[var(--muted)]",
          bar: "bg-[var(--border-strong)]",
          ring: "hover:border-[var(--accent)]",
        };
        return (
          <button
            key={s.scenario_id}
            disabled={disabled}
            onClick={() => onPick(s)}
            style={{ animationDelay: `${i * 40}ms` }}
            className={`animate-fade-in-up group relative overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--panel)] p-4 pl-5 text-left transition-all duration-200 hover:-translate-y-0.5 hover:bg-[var(--panel-hover)] hover:shadow-lg hover:shadow-black/20 disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:translate-y-0 ${style.ring}`}
          >
            <span className={`absolute left-0 top-0 h-full w-1 ${style.bar} opacity-70 transition-opacity group-hover:opacity-100`} />
            <p className="font-medium">{s.title}</p>
            <p className="mt-1 font-mono text-xs text-[var(--muted)]">{s.scenario_id}</p>
            <p className={`mt-2 inline-flex items-center gap-1 text-xs font-medium ${style.text}`}>
              <span aria-hidden>{STATUS_ICON[s.expected_final_status] ?? "•"}</span>
              expected: {STATUS_LABEL[s.expected_final_status] ?? s.expected_final_status}
            </p>
          </button>
        );
      })}
    </div>
  );
}
