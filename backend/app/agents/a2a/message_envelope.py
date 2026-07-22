"""Protocol-shaped A2A message envelope — documented fallback, see
docs/PLAN.md Section B "What A2A communication concretely is" callout.

The installed `a2a-sdk` (1.1.1) turned out to expose a protobuf/gRPC-first
surface with no Starlette/JSON-RPC convenience wrapper, and its `AgentCard`
is a protobuf message rather than the Pydantic model the plan assumed —
a materially higher-effort integration than budgeted for a beta, fast-moving
library. Per the plan's pre-approved fallback: this module builds the same
message envelope shape a real A2A hop would produce (sender, receiver,
task_id, message_type, payload, timestamp), but the "send" is a plain
in-process async call instead of a JSON-RPC/HTTP round trip to a separate
a2a-sdk server process. The trace UI and landing-page story are unaffected;
swapping in the real transport later only touches this file and the two
call sites that build extraction_service/banking_ops_service requests.
"""

import time
import uuid


def build_message(sender: str, receiver: str, message_type: str, payload: dict) -> dict:
    return {
        "task_id": uuid.uuid4().hex,
        "sender": sender,
        "receiver": receiver,
        "message_type": message_type,
        "payload": payload,
        "timestamp": time.time(),
    }
