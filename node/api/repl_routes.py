from __future__ import annotations
 
from typing import Any
 
from fastapi import APIRouter, Depends, HTTPException, Request
 
from node.api.deps import verify_and_merge_envelope
from node.models import Envelope
 
router = APIRouter(tags=["replication"])
 
 
@router.post("/telemetry/batch")
async def telemetry_batch(
    request: Request,
    env: Envelope = Depends(verify_and_merge_envelope),
) -> dict[str, Any]:
    ctx = request.app.state.ctx
    history = getattr(ctx, "history", None)
    if history is None:
        raise HTTPException(status_code=501, detail={"error": "HISTORY_NOT_WIRED"})
    readings = env.payload.get("readings", [])
    ack_seq = history.insert_batch(zone=env.sender, readings=readings)
    return {"ok": True, "ack_seq": ack_seq}
 
 
@router.post("/repl/gossip")
async def repl_gossip(
    request: Request,
    env: Envelope = Depends(verify_and_merge_envelope),
) -> dict[str, Any]:
    ctx = request.app.state.ctx
    gossip = getattr(ctx, "gossip", None)
    if gossip is None:
        return {"ok": True, "status": "gossip_not_wired"}
    return gossip.handle_gossip(env.payload.get("summaries", {}))
 
 
@router.post("/repl/digest")
async def repl_digest(
    request: Request,
    env: Envelope = Depends(verify_and_merge_envelope),
) -> dict[str, Any]:
    ctx = request.app.state.ctx
    gossip = getattr(ctx, "gossip", None)
    if gossip is None:
        return {"missing": []}
    return gossip.handle_digest(env.payload.get("high_water_marks", {}))
