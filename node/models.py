from __future__ import annotations

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class NodeRole(str, Enum):
    HUB = "hub"
    ZONE = "zone"


class RaftRole(str, Enum):
    FOLLOWER = "follower"
    CANDIDATE = "candidate"
    LEADER = "leader"


class PeerState(str, Enum):
    ALIVE = "ALIVE"
    SUSPECT = "SUSPECT"
    DEAD = "DEAD"


class LifecycleState(str, Enum):
    STARTING = "STARTING"
    REJOINING = "REJOINING"
    CATCHING_UP = "CATCHING_UP"
    ACTIVE = "ACTIVE"


class ZoneConnectivity(str, Enum):
    CONNECTED = "CONNECTED"
    DEGRADED = "DEGRADED"
    ISOLATED = "ISOLATED"


class ReadLevel(str, Enum):
    STRONG = "STRONG"
    STALE_OK = "STALE_OK"


class CommandType(str, Enum):
    ALLOCATE = "ALLOCATE"
    REFILL = "REFILL"
    SET_VENT_MODE = "SET_VENT_MODE"
    SET_THRESHOLD = "SET_THRESHOLD"
    NOOP = "NOOP"


class Envelope(BaseModel):
    """Single shared envelope used by all node-to-node HTTP calls."""

    msg_id: str
    sender: str
    type: str
    lamport: int = 0
    vector: Optional[dict[str, int]] = None
    term: Optional[int] = None
    seq: Optional[int] = None
    client_id: Optional[str] = None
    request_id: Optional[str] = None
    wall_ts: float = 0.0
    payload: dict[str, Any] = Field(default_factory=dict)


class RequestVotePayload(BaseModel):
    term: int
    candidate_id: str
    last_log_index: int
    last_log_term: int


class RequestVoteResponse(BaseModel):
    term: int
    vote_granted: bool


class LogEntryModel(BaseModel):
    index: int
    term: int
    command: dict[str, Any]
    lamport: int = 0


class AppendEntriesPayload(BaseModel):
    term: int
    leader_id: str
    prev_log_index: int
    prev_log_term: int
    entries: list[LogEntryModel] = Field(default_factory=list)
    leader_commit: int


class AppendEntriesResponse(BaseModel):
    term: int
    success: bool
    match_index: int = 0
    conflict_index: Optional[int] = None
    conflict_term: Optional[int] = None


class ClientCommandRequest(BaseModel):
    client_id: str
    request_id: str
    type: CommandType
    zone: Optional[str] = None
    liters: Optional[float] = None
    mode: Optional[str] = None
    reason: Optional[str] = None
    key: Optional[str] = None
    value: Optional[Any] = None
    expected_version: Optional[int] = None


class FaultRuleRequest(BaseModel):
    peer: str
    action: str  # "block", "delay", "drop", "clear"
    ms: Optional[int] = None
    prob: Optional[float] = None


class ClockOffsetRequest(BaseModel):
    offset_s: float