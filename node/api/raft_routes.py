from __future__ import annotations
 
from typing import Any
 
from fastapi import APIRouter, Depends, HTTPException, Request
 
from node.api.deps import verify_and_merge_envelope
from node.models import Envelope
 
router = APIRouter(prefix="/raft", tags=["raft"])
 
 
@router.post("/request_vote")
async def request_vote(
    request: Request,
    env: Envelope = Depends(verify_and_merge_envelope),
) -> dict[str, Any]:
    ctx = request.app.state.ctx
    raft = getattr(ctx, "raft", None)
    if raft is None or not hasattr(raft, "handle_request_vote"):
        raise HTTPException(status_code=501, detail={"error": "RAFT_NOT_WIRED"})
    return raft.handle_request_vote(env.payload)
 
 
@router.post("/append_entries")
async def append_entries(
    request: Request,
    env: Envelope = Depends(verify_and_merge_envelope),
) -> dict[str, Any]:
    ctx = request.app.state.ctx
    raft = getattr(ctx, "raft", None)
    if raft is None or not hasattr(raft, "handle_append_entries"):
        raise HTTPException(status_code=501, detail={"error": "RAFT_NOT_WIRED"})
    return raft.handle_append_entries(env.payload)
