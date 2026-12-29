from __future__ import annotations
 
from typing import Any
 
from fastapi import APIRouter, HTTPException, Request
 
from node.models import ClockOffsetRequest, FaultRuleRequest
 
router = APIRouter(prefix="/admin", tags=["admin"])
 
 
@router.post("/fault")
async def set_fault(req: FaultRuleRequest, request: Request) -> dict[str, Any]:
    ctx = request.app.state.ctx
    transport = getattr(ctx, "transport", None)
    if transport is None:
        raise HTTPException(status_code=501, detail={"error": "TRANSPORT_NOT_WIRED"})
    transport.set_fault(peer=req.peer, action=req.action, ms=req.ms, prob=req.prob)
    return {"ok": True, "rule": req.model_dump(mode="json")}
 
 
@router.post("/clock")
async def set_clock_offset(req: ClockOffsetRequest, request: Request) -> dict[str, Any]:
    ctx = request.app.state.ctx
    set_offset_fn = getattr(ctx, "set_clock_offset", None)
    if set_offset_fn is None:
        raise HTTPException(status_code=501, detail={"error": "CLOCK_NOT_WIRED"})
    set_offset_fn(req.offset_s)
    return {"ok": True, "offset_s": req.offset_s}
 
 
@router.get("/dump")
async def dump_state(request: Request) -> dict[str, Any]:
    ctx = request.app.state.ctx
    dump_fn = getattr(ctx, "dump_state", None)
    if dump_fn is None:
        return {"node_id": ctx.config.node_id, "log": [], "state": {}, "dedupe": []}
    return dump_fn()
