from __future__ import annotations
 
from typing import Any
 
from fastapi import APIRouter, Depends, Request
 
from node.api.deps import verify_and_merge_envelope
from node.models import Envelope
 
router = APIRouter(prefix="/liveness", tags=["liveness"])
 
 
@router.post("/heartbeat")
async def heartbeat(
    request: Request,
    env: Envelope = Depends(verify_and_merge_envelope),
) -> dict[str, Any]:
    ctx = request.app.state.ctx
    detector = getattr(ctx, "detector", None)
    if detector is not None:
        detector.heard_from(env.sender)
        peers = detector.get_peer_states()
    else:
        peers = {}
    return {
        "ok": True,
        "node_id": ctx.config.node_id,
        "lifecycle": ctx.lifecycle.value,
        "peers": peers,
    }
