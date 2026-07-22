"use client";

import { Background, Controls, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import type { GraphNodeId, NodeStatus } from "@/lib/types";

const NODE_POSITIONS: Record<GraphNodeId, { x: number; y: number; label: string }> = {
  intake: { x: 300, y: 0, label: "Intake" },
  extract_data: { x: 300, y: 100, label: "Extract Data" },
  missing_documents: { x: 0, y: 240, label: "Missing Documents" },
  route_application: { x: 300, y: 240, label: "Route Application" },
  compliance_check: { x: 300, y: 360, label: "Compliance Check" },
  reject: { x: 0, y: 500, label: "Reject" },
  manual_review_queue: { x: 300, y: 500, label: "Manual Review Queue" },
  update_core_banking: { x: 600, y: 500, label: "Update Core Banking" },
  track_status: { x: 300, y: 640, label: "Track Status" },
  finalize: { x: 300, y: 760, label: "Finalize" },
};

const EDGES: [GraphNodeId, GraphNodeId][] = [
  ["intake", "extract_data"],
  ["extract_data", "missing_documents"],
  ["extract_data", "route_application"],
  ["route_application", "compliance_check"],
  ["compliance_check", "reject"],
  ["compliance_check", "manual_review_queue"],
  ["compliance_check", "update_core_banking"],
  ["missing_documents", "track_status"],
  ["reject", "track_status"],
  ["manual_review_queue", "track_status"],
  ["update_core_banking", "track_status"],
  ["track_status", "finalize"],
];

const STATUS_STYLE: Record<NodeStatus, React.CSSProperties> = {
  pending: { background: "#1a1d27", border: "1px solid #2a2f3d", color: "#8b92a5" },
  active: {
    background: "linear-gradient(135deg, #1d2b4d, #182444)",
    border: "1px solid #5b8cff",
    color: "#dbe4ff",
  },
  done: {
    background: "linear-gradient(135deg, #0f2a20, #0c2419)",
    border: "1px solid #34d399",
    color: "#a7f3d0",
  },
  error: { background: "#331313", border: "1px solid #f87171", color: "#fecaca" },
};

const STATUS_CLASS: Record<NodeStatus, string> = {
  pending: "",
  active: "animate-soft-pulse",
  done: "",
  error: "",
};

// Status is never color-alone on the graph either — each label is prefixed
// with the same icon vocabulary as StatusBadge.
const STATUS_ICON: Record<NodeStatus, string> = {
  pending: "○",
  active: "●",
  done: "✓",
  error: "✕",
};

export default function AgentFlowGraph({
  nodeStatuses,
}: {
  nodeStatuses: Record<string, NodeStatus>;
}) {
  const nodes: Node[] = (Object.keys(NODE_POSITIONS) as GraphNodeId[]).map((id) => {
    const status = nodeStatuses[id] ?? "pending";
    const { x, y, label } = NODE_POSITIONS[id];
    return {
      id,
      position: { x, y },
      data: { label: `${STATUS_ICON[status]}  ${label}` },
      className: STATUS_CLASS[status],
      // Explicit width/height (not just style.width) marks the node as
      // pre-measured, so ReactFlow skips its ResizeObserver-based initial
      // "visibility: hidden until measured" step — that step can otherwise
      // never resolve when this graph mounts via client-side navigation
      // (router.push) instead of a full page load.
      width: 210,
      height: 46,
      style: {
        ...STATUS_STYLE[status],
        borderRadius: 8,
        padding: "12px 16px",
        fontSize: 14,
        fontWeight: 600,
        width: 210,
        transition: "background 0.4s ease, border-color 0.4s ease, color 0.4s ease",
      },
    };
  });

  const edges: Edge[] = EDGES.map(([source, target]) => {
    const traveled =
      (nodeStatuses[source] === "done" || nodeStatuses[source] === "active") &&
      nodeStatuses[target] !== "pending";
    return {
      id: `${source}-${target}`,
      source,
      target,
      animated: nodeStatuses[source] === "active" || nodeStatuses[target] === "active",
      style: {
        stroke: traveled ? "#34d399" : "#2a2f3d",
        strokeWidth: traveled ? 2 : 1,
        opacity: traveled ? 0.7 : 1,
        transition: "stroke 0.4s ease",
      },
    };
  });

  return (
    <div style={{ height: 760, width: "100%" }} className="rounded-lg border border-[var(--border)]">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        // A static viewport (not `fitView`) avoids a ResizeObserver feedback
        // loop that occurs when ReactFlow sits in a CSS-grid track sized by
        // `fr` units — fitView re-measures on every resize, and the resize
        // it triggers re-measures again, which can hang the render thread.
        defaultViewport={{ x: 40, y: 20, zoom: 0.62 }}
        minZoom={0.3}
        maxZoom={1.5}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        proOptions={{ hideAttribution: true }}
      >
        <Background color="#232733" gap={20} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
