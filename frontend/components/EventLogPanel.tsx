"use client";

import type { RunEvent } from "@/lib/types";

const TYPE_COLOR: Record<string, string> = {
  run_started: "text-[var(--accent)]",
  node_start: "text-amber-400",
  node_end: "text-emerald-400",
  mcp_tool_call: "text-sky-400",
  mcp_tool_result: "text-sky-300",
  a2a_message_sent: "text-fuchsia-400",
  a2a_message_received: "text-fuchsia-300",
  status_update: "text-[var(--muted)]",
  error: "text-red-400",
  done: "text-emerald-400",
};

function truncate(value: unknown, max = 400): string {
  const str = JSON.stringify(value);
  if (!str) return "";
  return str.length > max ? `${str.slice(0, max)}…` : str;
}

export default function EventLogPanel({ events }: { events: RunEvent[] }) {
  return (
    <div className="max-h-[420px] space-y-2 overflow-y-auto p-4 font-mono text-xs">
      {events.length === 0 && <p className="text-[var(--muted)]">Waiting for events…</p>}
      {events.map((event, i) => (
        <div key={i} className="border-b border-[var(--border)]/50 pb-2">
          <div className="flex items-center gap-2">
            <span className="text-[var(--muted)]">
              {new Date(event.timestamp * 1000).toLocaleTimeString()}
            </span>
            <span className={`font-semibold ${TYPE_COLOR[event.type] ?? ""}`}>{event.type}</span>
            {event.node && <span className="text-[var(--muted)]">{event.node}</span>}
          </div>
          {event.payload != null && (
            <pre className="mt-1 whitespace-pre-wrap break-words text-[var(--muted)]">
              {truncate(event.payload)}
            </pre>
          )}
        </div>
      ))}
    </div>
  );
}
