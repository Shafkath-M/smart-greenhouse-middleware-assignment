from __future__ import annotations
 
from fastapi import HTTPException, Request
 
from node.models import Envelope
 
 
async def verify_and_merge_envelope(env: Envelope, request: Request) -> Envelope:
    """FastAPI Depends() hook for incoming peer envelopes.
 
    Replaces BaseHTTPMiddleware so FastAPI parses the JSON body exactly once.
    Once Transport and Clock are wired in main.py (Sprint 4), this hook:
      1. Blocks incoming envelopes from senders blocked by /admin/fault.
      2. Merges incoming Lamport/Vector clock metadata.
      3. Counts any received message as a sign of life for failure detection.
    """
    ctx = request.app.state.ctx
 
    transport = getattr(ctx, "transport", None)
    if transport is not None and transport.is_blocked_incoming(env.sender):
        raise HTTPException(
            status_code=503,
            detail={"error": "PEER_BLOCKED", "sender": env.sender},
        )
 
    clock_hook = getattr(ctx, "merge_incoming_clock", None)
    if clock_hook is not None:
        clock_hook(env)
 
    detector = getattr(ctx, "detector", None)
    if detector is not None:
        detector.heard_from(env.sender)
 
    return env
