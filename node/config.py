from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ALL_NODES: tuple[str, ...] = ("hub", "zone-a", "zone-b", "zone-c", "zone-d")
QUORUM_SIZE: int = 3


def parse_peers(raw: str) -> dict[str, str]:
    peers: dict[str, str] = {}
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        node_id, url = item.split("=", 1)
        peers[node_id.strip()] = url.strip().rstrip("/")
    return peers


@dataclass(frozen=True)
class Config:
    node_id: str
    node_role: str
    port: int
    peers: dict[str, str]
    data_dir: Path
    heartbeat_ms: int
    suspect_ms: int
    dead_ms: int
    election_min_ms: int
    election_max_ms: int
    gossip_ms: int
    sensor_ms: int
    log_level: str

    @property
    def other_peers(self) -> dict[str, str]:
        return {k: v for k, v in self.peers.items() if k != self.node_id}

    @property
    def db_path(self) -> Path:
        return self.data_dir / f"{self.node_id}.db"

    @classmethod
    def from_env(cls) -> Config:
        default_peers = ",".join(f"{n}=http://{n}:8000" for n in ALL_NODES)
        return cls(
            node_id=os.getenv("NODE_ID", "hub"),
            node_role=os.getenv("NODE_ROLE", "hub"),
            port=int(os.getenv("PORT", "8000")),
            peers=parse_peers(os.getenv("PEERS", default_peers)),
            data_dir=Path(os.getenv("DATA_DIR", "/data")),
            heartbeat_ms=int(os.getenv("HEARTBEAT_MS", "500")),
            suspect_ms=int(os.getenv("SUSPECT_MS", "2000")),
            dead_ms=int(os.getenv("DEAD_MS", "10000")),
            election_min_ms=int(os.getenv("ELECTION_MIN_MS", "1500")),
            election_max_ms=int(os.getenv("ELECTION_MAX_MS", "3000")),
            gossip_ms=int(os.getenv("GOSSIP_MS", "2000")),
            sensor_ms=int(os.getenv("SENSOR_MS", "1000")),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        )