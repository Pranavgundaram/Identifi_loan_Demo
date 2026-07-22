import type { RunEvent, RunState } from "./types";

// node_end/done payloads are already-cumulative state updates (each node
// reads the prior state and appends), so later assignments naturally
// supersede earlier ones — see backend/app/agents/graph.py.
export function foldRunState(events: RunEvent[]): RunState {
  const state: RunState = {};
  for (const event of events) {
    if (
      (event.type === "node_end" || event.type === "done") &&
      event.payload &&
      typeof event.payload === "object"
    ) {
      Object.assign(state, event.payload as Partial<RunState>);
    }
  }
  return state;
}
