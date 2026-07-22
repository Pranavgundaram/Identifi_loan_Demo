"use client";

import { useState } from "react";
import { Background, ReactFlow, type Edge, type Node, type NodeMouseHandler } from "@xyflow/react";
import "@xyflow/react/dist/style.css";

type ArchNodeId =
  | "browser"
  | "frontend"
  | "backend"
  | "orchestrator"
  | "crews"
  | "mcp"
  | "db";

const NODES: Record<ArchNodeId, { x: number; y: number; label: string; description: string }> = {
  browser: {
    x: 300,
    y: 0,
    label: "Browser",
    description:
      "You. Loads the Next.js UI, opens an EventSource connection to watch a run's agent trace stream in live, in order.",
  },
  frontend: {
    x: 300,
    y: 90,
    label: "Next.js Frontend",
    description:
      "The scenario picker, the free-form upload form, and the live trace view (this page's sibling routes: /demo and /demo/[runId]). Renders the running LangGraph as an interactive node graph, colored by live status.",
  },
  backend: {
    x: 300,
    y: 190,
    label: "FastAPI Backend",
    description:
      "POST /api/demo/prepare kicks off a run as a background task and returns a run_id immediately. GET /api/demo/run/{run_id}/stream drains that run's event queue as Server-Sent Events — buffered, so a client that connects a few hundred ms late still sees everything from the start.",
  },
  orchestrator: {
    x: 300,
    y: 290,
    label: "LangGraph Orchestrator",
    description:
      "A 10-node state machine: intake → extract_data → route_application → compliance_check → update_core_banking, with 3 terminal review branches (missing_documents / reject / manual_review_queue) all funneling through track_status → finalize. Structured extraction runs as a single direct LLM call; every other decision node delegates to a CrewAI crew.",
  },
  crews: {
    x: 60,
    y: 410,
    label: "CrewAI Crews",
    description:
      "Role-based agent crews living inside specific graph nodes: a Routing Agent, a 3-agent Compliance crew (KYC/AML, income verification, compliance lead), and Core-Banking-Update / Status-Tracking agents. Every crew hop is logged to the trace as an A2A-shaped message envelope (sender, receiver, task_id, payload) — the real a2a-sdk's protobuf/gRPC surface turned out to be a much bigger integration than budgeted, so this demo uses the SDK's own documented fallback: identical message shape, in-process transport.",
  },
  mcp: {
    x: 300,
    y: 410,
    label: "MCP Server",
    description:
      "A real FastMCP server exposing 7 tools over stdio — lookup_customer_profile, verify_identity, check_income_consistency, fraud_score, core_banking_create_or_update_loan_account, update_document_status, get_document_status. Crew agents call these tools autonomously via langchain-mcp-adapters, wrapped for CrewAI.",
  },
  db: {
    x: 300,
    y: 510,
    label: "Mock Banking DB",
    description:
      "SQLite, re-seeded idempotently on every backend start — real persisted rows (customers, accounts, loan accounts, document status events), not stubbed returns. KYC and payroll lookups are deterministic per scenario, seeded to produce the intended pass/fail/review outcome.",
  },
};

const EDGES: [ArchNodeId, ArchNodeId, string][] = [
  ["browser", "frontend", "HTTP"],
  ["frontend", "backend", "REST + SSE"],
  ["backend", "orchestrator", "invokes graph"],
  ["orchestrator", "crews", "A2A-shaped envelope"],
  ["crews", "mcp", "tool calls"],
  ["mcp", "db", "SQL read/write"],
];

export default function ArchitectureDiagram() {
  const [selected, setSelected] = useState<ArchNodeId>("orchestrator");

  const nodes: Node[] = (Object.keys(NODES) as ArchNodeId[]).map((id) => {
    const isSelected = id === selected;
    return {
      id,
      position: { x: NODES[id].x, y: NODES[id].y },
      data: { label: NODES[id].label },
      style: {
        borderRadius: 8,
        padding: "10px 14px",
        fontSize: 12,
        fontWeight: 500,
        width: 190,
        cursor: "pointer",
        background: isSelected ? "#1d2b4d" : "#1a1d27",
        border: isSelected ? "1px solid #5b8cff" : "1px solid #2a2f3d",
        color: isSelected ? "#dbe4ff" : "#c7cbd6",
        boxShadow: isSelected ? "0 0 0 3px rgba(91,140,255,0.25)" : "none",
      },
    };
  });

  const edges: Edge[] = EDGES.map(([source, target, label]) => ({
    id: `${source}-${target}`,
    source,
    target,
    label,
    labelStyle: { fill: "#8b92a5", fontSize: 10 },
    style: { stroke: "#2a2f3d" },
  }));

  const onNodeClick: NodeMouseHandler = (_event, node) => {
    setSelected(node.id as ArchNodeId);
  };

  return (
    <div className="grid gap-4 md:grid-cols-[1.1fr_1fr]">
      <div
        style={{ height: 620, width: "100%" }}
        className="rounded-lg border border-[var(--border)]"
      >
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodeClick={onNodeClick}
          defaultViewport={{ x: 100, y: 20, zoom: 0.8 }}
          minZoom={0.4}
          maxZoom={1.5}
          nodesDraggable={false}
          nodesConnectable={false}
          proOptions={{ hideAttribution: true }}
        >
          <Background color="#232733" gap={20} />
        </ReactFlow>
      </div>

      <div className="rounded-lg border border-[var(--border)] bg-[var(--panel)] p-5">
        <p className="text-xs uppercase tracking-wide text-[var(--muted)]">
          Click a node
        </p>
        <h3 className="mt-1 text-lg font-medium">{NODES[selected].label}</h3>
        <p className="mt-3 text-sm leading-relaxed text-[var(--muted)]">
          {NODES[selected].description}
        </p>
      </div>
    </div>
  );
}
