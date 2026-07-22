"use client";

import { use, useEffect, useMemo, useState } from "react";
import Link from "next/link";

import AgentFlowGraph from "@/components/AgentFlowGraph";
import DecisionSteps from "@/components/DecisionSteps";
import ResultHero from "@/components/ResultHero";
import TechnicalTrace from "@/components/TechnicalTrace";
import { approveManualReview, streamRun } from "@/lib/api";
import { foldRunState } from "@/lib/runState";
import { GRAPH_NODES, type NodeStatus, type RunEvent } from "@/lib/types";

export default function RunTracePage({
  params,
}: {
  params: Promise<{ runId: string }>;
}) {
  const { runId } = use(params);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [connectionError, setConnectionError] = useState(false);
  const [approving, setApproving] = useState(false);
  const [approveError, setApproveError] = useState<string | null>(null);

  useEffect(() => {
    const close = streamRun(
      runId,
      (event) => setEvents((prev) => [...prev, event]),
      () => setConnectionError(true),
    );
    return close;
  }, [runId]);

  const nodeStatuses = useMemo(() => {
    const statuses: Record<string, NodeStatus> = Object.fromEntries(
      GRAPH_NODES.map((n) => [n, "pending" as NodeStatus]),
    );
    for (const event of events) {
      if (event.type === "node_start" && event.node) {
        statuses[event.node] = "active";
      } else if (event.type === "node_end" && event.node) {
        statuses[event.node] = "done";
      } else if (event.type === "done") {
        statuses["finalize"] = "done";
      } else if (event.type === "error") {
        const target =
          event.node ??
          Object.keys(statuses).find((n) => statuses[n] === "active");
        if (target) statuses[target] = "error";
      }
    }
    return statuses;
  }, [events]);

  const state = useMemo(() => foldRunState(events), [events]);
  const doneEvent = events.find((e) => e.type === "done");
  const errorEvent = events.find((e) => e.type === "error");
  const running = !doneEvent && !errorEvent && events.length > 0;
  const canApprove = !!doneEvent && state.final_status === "pending_manual_review";

  async function handleApprove() {
    setApproving(true);
    setApproveError(null);
    try {
      const result = await approveManualReview(runId);
      setEvents((prev) => [
        ...prev,
        {
          type: "node_end",
          run_id: runId,
          node: "manual_override",
          timestamp: Date.now() / 1000,
          payload: result,
        },
      ]);
    } catch (err) {
      setApproveError(err instanceof Error ? err.message : "Failed to approve.");
    } finally {
      setApproving(false);
    }
  }

  return (
    <main className="mx-auto max-w-6xl px-6 py-10">
      <div className="flex items-baseline justify-between">
        <Link
          href="/demo"
          className="group inline-flex items-center gap-1 text-sm text-[var(--muted)] hover:text-white"
        >
          <span aria-hidden className="transition-transform group-hover:-translate-x-0.5">
            ←
          </span>
          Back to scenarios
        </Link>
        <span className="rounded-md bg-[var(--panel)] px-2 py-1 font-mono text-xs text-[var(--muted)]">
          Run {runId}
        </span>
      </div>

      <div className="mt-4">
        <ResultHero state={state} running={running} errored={!!errorEvent} />
      </div>

      {canApprove && (
        <div className="animate-fade-in-up mt-4 flex items-center gap-3 rounded-md border border-amber-500/30 bg-amber-500/5 p-4">
          <span aria-hidden className="shrink-0 text-amber-400">
            ◐
          </span>
          <p className="flex-1 text-sm text-[var(--muted)]">
            This application is pending manual review. A reviewer can approve it directly.
          </p>
          <button
            onClick={handleApprove}
            disabled={approving}
            className="inline-flex items-center gap-2 rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium text-white shadow-sm transition-all hover:bg-emerald-500 hover:shadow-md disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none"
          >
            {approving && (
              <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white/30 border-t-white" />
            )}
            {approving ? "Approving…" : "Approve loan"}
          </button>
        </div>
      )}
      {approveError && (
        <p className="animate-fade-in-up mt-2 text-sm text-red-300">{approveError}</p>
      )}

      {connectionError && !doneEvent && !errorEvent && (
        <div className="animate-fade-in-up mt-4 rounded-md border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-300">
          Lost connection to the event stream. Is the backend still running?
        </div>
      )}

      {errorEvent && (
        <div className="animate-fade-in-up mt-4 rounded-md border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-300">
          {String(
            (errorEvent.payload as { message?: string } | undefined)?.message ??
              "The run failed.",
          )}
        </div>
      )}

      <div className="mt-6 grid gap-4 lg:grid-cols-[1.3fr_1fr]">
        <AgentFlowGraph nodeStatuses={nodeStatuses} />
        <DecisionSteps events={events} />
      </div>

      <TechnicalTrace
        events={events}
        mcpToolCalls={state.mcp_tool_calls ?? []}
        a2aMessages={state.a2a_messages ?? []}
      />
    </main>
  );
}
