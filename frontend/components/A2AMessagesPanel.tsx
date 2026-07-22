"use client";

import type { A2AMessage } from "@/lib/types";

export default function A2AMessagesPanel({ messages }: { messages: A2AMessage[] }) {
  return (
    <div className="max-h-[420px] space-y-3 overflow-y-auto p-4">
      {messages.length === 0 && (
        <p className="text-sm text-[var(--muted)]">No A2A messages yet.</p>
      )}
      {messages.map((m, i) => (
        <div key={i} className="rounded-md border border-[var(--border)] p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm">
              <span className="rounded bg-fuchsia-500/10 px-2 py-0.5 text-[11px] font-medium text-fuchsia-300">
                A2A
              </span>
              <span className="font-mono">{m.sender}</span>
              <span className="text-[var(--muted)]">→</span>
              <span className="font-mono">{m.receiver}</span>
            </div>
            <span className="text-xs text-[var(--muted)]">
              {new Date(m.timestamp * 1000).toLocaleTimeString()}
            </span>
          </div>
          <p className="mt-1 text-xs text-[var(--muted)]">{m.message_type}</p>
          <pre className="mt-2 whitespace-pre-wrap break-words text-xs">
            {JSON.stringify(m.payload, null, 2)}
          </pre>
        </div>
      ))}
    </div>
  );
}
