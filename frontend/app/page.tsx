import Link from "next/link";

import ArchitectureDiagram from "@/components/ArchitectureDiagram";

const STACK_ITEMS = [
  {
    name: "LangGraph",
    role: "Top-level state machine",
    detail:
      "Orchestrates the 10-node loan-application workflow: intake, extraction, routing, compliance, core-banking update, and 3 terminal review branches.",
    accent: "#5b8cff",
  },
  {
    name: "CrewAI",
    role: "Role-based agent crews",
    detail:
      "Specialist crews live inside individual LangGraph nodes — a 3-agent compliance crew (KYC, income verification, compliance lead), plus routing and core-banking crews.",
    accent: "#34d399",
  },
  {
    name: "MCP",
    role: "Real tool server",
    detail:
      "A FastMCP server exposes 7 mocked banking tools over stdio — customer lookup, KYC/AML verification, income consistency checks, core-banking writes, and document status tracking.",
    accent: "#fbbf24",
  },
  {
    name: "A2A-shaped messaging",
    role: "Structured agent-to-agent trace",
    detail:
      "Every crew hop is logged as a protocol-shaped message envelope (sender, receiver, task_id, payload) — visible live in the trace view.",
    accent: "#c084fc",
  },
];

export default function LandingPage() {
  return (
    <main className="mx-auto max-w-4xl px-6 py-16">
      <div className="inline-flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--panel)] px-3 py-1 text-xs font-medium uppercase tracking-widest text-[var(--muted)]">
        <span className="relative flex h-2 w-2">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
        </span>
        Live demo
      </div>
      <h1 className="mt-4 bg-gradient-to-br from-[var(--text)] to-[var(--muted)] bg-clip-text text-4xl font-semibold tracking-tight text-transparent">
        Identifi Document Agent Demo
      </h1>
      <p className="mt-4 max-w-2xl text-lg text-[var(--muted)]">
        A multi-agent loan-origination workflow, built to demonstrate a real
        LangGraph + CrewAI + MCP stack end to end — with every tool call and
        agent hop streamed live to the browser.
      </p>

      <div className="mt-6 flex gap-3">
        <Link
          href="/demo"
          className="group inline-flex items-center gap-2 rounded-md bg-[var(--accent)] px-5 py-2.5 font-medium text-white shadow-lg shadow-[var(--accent)]/20 transition-all hover:-translate-y-0.5 hover:opacity-90 hover:shadow-xl hover:shadow-[var(--accent)]/25"
        >
          Run the demo
          <span aria-hidden className="transition-transform group-hover:translate-x-0.5">
            →
          </span>
        </Link>
      </div>

      <section className="mt-16">
        <h2 className="text-xl font-semibold">The stack</h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          {STACK_ITEMS.map((item) => (
            <div
              key={item.name}
              className="group relative overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--panel)] p-5 transition-all duration-200 hover:-translate-y-0.5 hover:border-[var(--border-strong)] hover:bg-[var(--panel-hover)] hover:shadow-lg hover:shadow-black/20"
            >
              <span
                className="absolute left-0 top-0 h-full w-0.5 opacity-70 transition-opacity group-hover:opacity-100"
                style={{ background: item.accent }}
              />
              <div className="flex items-baseline justify-between gap-2">
                <h3 className="font-medium" style={{ color: item.accent }}>
                  {item.name}
                </h3>
                <span className="text-xs text-[var(--muted)]">{item.role}</span>
              </div>
              <p className="mt-2 text-sm text-[var(--muted)]">{item.detail}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="mt-16">
        <h2 className="text-xl font-semibold">How it fits together</h2>
        <p className="mt-2 text-sm text-[var(--muted)]">
          Click any node in the diagram to see what it does.
        </p>
        <div className="mt-4">
          <ArchitectureDiagram />
        </div>
      </section>

      <section className="mt-16">
        <h2 className="text-xl font-semibold">The scenario</h2>
        <ol className="mt-4 space-y-3">
          {[
            "A loan application comes in — a preset sample, or free-form text.",
            "An LLM extracts structured applicant/loan data from raw text.",
            "A routing agent decides the target team (consumer lending, mortgage underwriting, fraud review, or high-risk review).",
            "A 3-agent compliance crew runs KYC/AML verification, income consistency checks, and fraud scoring — synthesized into a single verdict.",
            "An approved loan is written into the mock core banking system.",
          ].map((step, i) => (
            <li key={i} className="flex gap-3 text-[var(--muted)]">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[var(--panel)] text-xs font-semibold text-[var(--accent)] ring-1 ring-[var(--border)]">
                {i + 1}
              </span>
              <span className="pt-0.5">{step}</span>
            </li>
          ))}
        </ol>
        <p className="mt-4 text-sm text-[var(--muted)]">
          Every step streams live: which node is active, every MCP tool call
          and result, and every inter-agent message.
        </p>
      </section>

      <section className="mt-16 border-t border-[var(--border)] pt-8 text-sm text-[var(--muted)]">
        <p>
          Mock banking data only — nothing here is a real customer, account, or
          loan. Demo state resets on backend restart.
        </p>
      </section>
    </main>
  );
}
