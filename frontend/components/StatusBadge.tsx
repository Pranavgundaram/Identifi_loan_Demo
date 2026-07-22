"use client";

export type StatusKind = "good" | "warning" | "critical" | "info" | "neutral";

const STYLE: Record<StatusKind, string> = {
  good: "bg-emerald-500/10 border-emerald-500/40 text-emerald-300 shadow-[0_0_16px_-8px_rgba(52,211,153,0.8)]",
  warning: "bg-amber-500/10 border-amber-500/40 text-amber-300 shadow-[0_0_16px_-8px_rgba(251,191,36,0.8)]",
  critical: "bg-red-500/10 border-red-500/40 text-red-300 shadow-[0_0_16px_-8px_rgba(248,113,113,0.8)]",
  info: "bg-sky-500/10 border-sky-500/40 text-sky-300",
  neutral: "bg-white/5 border-[var(--border)] text-[var(--muted)]",
};

// Status is never color-alone: every badge pairs an icon with a text label.
const ICON: Record<StatusKind, string> = {
  good: "✓",
  warning: "◐",
  critical: "✕",
  info: "•",
  neutral: "•",
};

const SIZE: Record<"sm" | "md" | "lg", string> = {
  sm: "px-2 py-0.5 text-xs gap-1",
  md: "px-3 py-1.5 text-sm gap-1.5",
  lg: "px-4 py-2 text-base gap-2",
};

export function StatusBadge({
  kind,
  label,
  size = "md",
}: {
  kind: StatusKind;
  label: string;
  size?: "sm" | "md" | "lg";
}) {
  return (
    <span
      className={`inline-flex items-center rounded-full border font-medium transition-all duration-300 ${STYLE[kind]} ${SIZE[size]}`}
    >
      <span aria-hidden>{ICON[kind]}</span>
      {label}
    </span>
  );
}

export function finalStatusKind(status: string | null | undefined): StatusKind {
  switch (status) {
    case "approved":
      return "good";
    case "rejected":
      return "critical";
    case "pending_manual_review":
    case "missing_documents":
      return "warning";
    default:
      return "neutral";
  }
}

export function complianceStatusKind(status: string | null | undefined): StatusKind {
  switch (status) {
    case "pass":
      return "good";
    case "fail":
      return "critical";
    case "manual_review":
      return "warning";
    default:
      return "neutral";
  }
}
