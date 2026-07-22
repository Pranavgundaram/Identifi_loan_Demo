"use client";

import type { McpToolCall } from "@/lib/types";

export default function McpToolCallsPanel({ calls }: { calls: McpToolCall[] }) {
  return (
    <div className="max-h-[420px] space-y-3 overflow-y-auto p-4">
      {calls.length === 0 && (
        <p className="text-sm text-[var(--muted)]">No MCP tool calls yet.</p>
      )}
      {calls.map((call, i) => (
        <div key={i} className="rounded-md border border-[var(--border)] p-3">
          <div className="flex items-center gap-2">
            <span className="rounded bg-sky-500/10 px-2 py-0.5 text-[11px] font-medium text-sky-300">
              MCP
            </span>
            <span className="font-mono text-sm">{call.tool}</span>
          </div>
          <div className="mt-2 grid gap-3 text-xs sm:grid-cols-2">
            <div>
              <p className="text-[var(--muted)]">args</p>
              <pre className="mt-1 whitespace-pre-wrap break-words">
                {JSON.stringify(call.args, null, 2)}
              </pre>
            </div>
            <div>
              <p className="text-[var(--muted)]">result</p>
              <pre className="mt-1 whitespace-pre-wrap break-words">
                {JSON.stringify(call.result, null, 2)}
              </pre>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
