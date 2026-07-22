"use client";

import { useState } from "react";

import A2AMessagesPanel from "./A2AMessagesPanel";
import EventLogPanel from "./EventLogPanel";
import McpToolCallsPanel from "./McpToolCallsPanel";
import type { A2AMessage, McpToolCall, RunEvent } from "@/lib/types";

type Tab = "mcp" | "a2a" | "log";

export default function TechnicalTrace({
  events,
  mcpToolCalls,
  a2aMessages,
}: {
  events: RunEvent[];
  mcpToolCalls: McpToolCall[];
  a2aMessages: A2AMessage[];
}) {
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<Tab>("mcp");

  return (
    <div className="mt-6 rounded-lg border border-[var(--border)] bg-[var(--panel)]">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-medium"
      >
        <span>Technical trace — MCP tool calls, A2A messages, raw event log</span>
        <span className="text-[var(--muted)]">{open ? "Hide ▲" : "Show ▼"}</span>
      </button>
      {open && (
        <div className="border-t border-[var(--border)]">
          <div className="flex gap-1 border-b border-[var(--border)] px-4 pt-3">
            <TabButton active={tab === "mcp"} onClick={() => setTab("mcp")}>
              MCP tool calls ({mcpToolCalls.length})
            </TabButton>
            <TabButton active={tab === "a2a"} onClick={() => setTab("a2a")}>
              A2A messages ({a2aMessages.length})
            </TabButton>
            <TabButton active={tab === "log"} onClick={() => setTab("log")}>
              Raw event log ({events.length})
            </TabButton>
          </div>
          {tab === "mcp" && <McpToolCallsPanel calls={mcpToolCalls} />}
          {tab === "a2a" && <A2AMessagesPanel messages={a2aMessages} />}
          {tab === "log" && <EventLogPanel events={events} />}
        </div>
      )}
    </div>
  );
}

function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      className={`rounded-t-md px-3 py-2 text-xs font-medium transition ${
        active
          ? "border-b-2 border-[var(--accent)] text-white"
          : "text-[var(--muted)] hover:text-white"
      }`}
    >
      {children}
    </button>
  );
}
