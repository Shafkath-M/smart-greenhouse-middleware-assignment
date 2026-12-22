from __future__ import annotations

import sqlite3
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Request

from node.config import Config
from node.db import init_db
from node.logging_util import log_event, setup_logging
from node.models import LifecycleState, RaftRole


@dataclass
class AppContext:
    config: Config
    db: sqlite3.Connection
    logger: Any
    lifecycle: LifecycleState = LifecycleState.STARTING


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = Config.from_env()
    logger = setup_logging(node_id=config.node_id, level=config.log_level)
    db = init_db(config.db_path)

    ctx = AppContext(config=config, db=db, logger=logger)
    app.state.ctx = ctx

    log_event(
        logger,
        "NODE_STARTED",
        node_role=config.node_role,
        db_path=str(config.db_path),
        peers=list(config.peers.keys()),
    )

    yield

    log_event(logger, "NODE_STOPPING")
    db.close()


app = FastAPI(title="Collaborative Smart Greenhouse Node", lifespan=lifespan)


@app.get("/health")
async def health(request: Request) -> dict[str, Any]:
    ctx: AppContext = request.app.state.ctx
    return {
        "ok": True,
        "node_id": ctx.config.node_id,
        "node_role": ctx.config.node_role,
        "lifecycle": ctx.lifecycle.value,
    }


@app.get("/admin/state")
async def admin_state(request: Request) -> dict[str, Any]:
    ctx: AppContext = request.app.state.ctx
    return {
        "node_id": ctx.config.node_id,
        "node_role": ctx.config.node_role,
        "raft_role": RaftRole.FOLLOWER.value,
        "term": 0,
        "leader": None,
        "commit_index": 0,
        "applied_index": 0,
        "lifecycle": ctx.lifecycle.value,
        "peers": list(ctx.config.other_peers.keys()),
        "lamport": 0,
        "clock_offset_s": 0.0,
    }