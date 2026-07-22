"use client";

import { useMemo } from "react";

import { describeStep } from "@/lib/describeStep";
import { NODE_LABEL } from "@/lib/labels";
import type { RunEvent } from "@/lib/types";

type StepStatus = "active" | "done" | "error";

interface StepInfo {
  node: string;
  status: StepStatus;
  payload: Record<string, unknown> | null;
  timestamp: number;
}

function foldSteps(events: RunEvent[]): StepInfo[] {
  const order: string[] = [];
  const byNode = new Map<string, StepInfo>();

  for (const e of events) {
    if (e.type === "node_start" && e.node) {
      if (!byNode.has(e.node)) order.push(e.node);
      byNode.set(e.node, { node: e.node, status: "active", payload: null, timestamp: e.timestamp });
    } else if ((e.type === "node_end" || e.type === "done") && e.node) {
      if (!byNode.has(e.node)) order.push(e.node);
      byNode.set(e.node, {
        node: e.node,
        status: "done",
        payload: (e.payload as Record<string, unknown>) ?? null,
        timestamp: e.timestamp,
      });
    } else if (e.type === "error") {
      const target = e.node ?? order[order.length - 1];
      if (target) {
        const prev = byNode.get(target);
        byNode.set(target, {
          node: target,
          status: "error",
          payload: prev?.payload ?? null,
          timestamp: e.timestamp,
        });
      }
    }
  }

  return order.map((n) => byNode.get(n)).filter((s): s is StepInfo => Boolean(s));
}

function StepDot({ status }: { status: StepStatus }) {
  if (status === "done") {
    return (
      <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 text-[11px] text-emerald-300 transition-all duration-300">
        ✓
      </span>
    );
  }
  if (status === "error") {
    return (
      <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-red-500/15 text-[11px] text-red-300">
        ✕
      </span>
    );
  }
  return (
    <span className="relative flex h-5 w-5 shrink-0 items-center justify-center">
      <span className="absolute h-5 w-5 animate-spin rounded-full border-2 border-[var(--accent)]/25 border-t-[var(--accent)]" />
      <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)]" />
    </span>
  );
}

export default function DecisionSteps({ events }: { events: RunEvent[] }) {
  const steps = useMemo(() => foldSteps(events), [events]);
  const isRunning = steps.some((s) => s.status === "active");

  return (
    <div className="flex h-[760px] flex-col rounded-lg border border-[var(--border)] bg-[var(--panel)]">
      <div className="flex items-center gap-2 border-b border-[var(--border)] px-4 py-3 text-sm font-medium">
        Pipeline steps
        {isRunning && (
          <span className="relative flex h-1.5 w-1.5">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[var(--accent)] opacity-75" />
            <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-[var(--accent)]" />
          </span>
        )}
      </div>
      <ol className="flex-1 overflow-y-auto">
        {steps.length === 0 && (
          <li className="p-4 text-sm text-[var(--muted)]">Waiting for the run to start…</li>
        )}
        {steps.map((step, i) => (
          <li
            key={step.node}
            className="animate-fade-in-up flex gap-3 border-b border-[var(--border)]/50 p-4 transition-colors last:border-0 hover:bg-white/[0.02]"
          >
            <div className="flex flex-col items-center">
              <StepDot status={step.status} />
              {i < steps.length - 1 && (
                <div
                  className={`mt-1 w-px flex-1 transition-colors duration-500 ${
                    step.status === "done" ? "bg-emerald-500/40" : "bg-[var(--border)]"
                  }`}
                  style={{ minHeight: 12 }}
                />
              )}
            </div>
            <div className="pb-1">
              <div className="flex flex-wrap items-baseline gap-2">
                <p className="text-sm font-semibold">{NODE_LABEL[step.node] ?? step.node}</p>
                <span className="text-xs text-[var(--muted)]">
                  {new Date(step.timestamp * 1000).toLocaleTimeString()}
                </span>
              </div>
              <p className="mt-1 text-sm leading-relaxed text-[var(--muted)]">
                {step.status === "active"
                  ? "Running…"
                  : step.status === "error"
                    ? "This step failed — see the error above for details."
                    : describeStep(step.node, step.payload)}
              </p>
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
