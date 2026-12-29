from __future__ import annotations
 
from typing import Any
 
from fastapi import APIRouter, HTTPException, Query, Request
 
from node.models import ClientCommandRequest, ReadLevel
 
router = APIRouter(prefix="/client", tags=["client"])
 
 
@router.post("/command")
async def client_command(req: ClientCommandRequest, request: Request) -> dict[str, Any]:
    ctx = request.app.state.ctx
    submit_fn = getattr(ctx, "submit_command", None)
    if submit_fn is None:
        raise HTTPException(status_code=501, detail={"error": "COMMAND_NOT_WIRED"})
    return await submit_fn(req.model_dump(mode="json"))
 
 
@router.get("/read")
async def client_read(
    request: Request,
    key: str = Query(default="reservoir"),
    level: ReadLevel = Query(default=ReadLevel.STRONG),
) -> dict[str, Any]:
    ctx = request.app.state.ctx
    read_service = getattr(ctx, "read_service", None)
    if read_service is None:
        raise HTTPException(status_code=501, detail={"error": "READ_SERVICE_NOT_WIRED"})
    return await read_service.read(key=key, level=level)
