# Shared Interfaces & Message Contract
 
**Project:** Collaborative Smart Greenhouse (SCS2314 Middleware Architecture)  
This document freezes all inter-role interfaces, message formats, HTTP routes, and error codes. Any change here requires agreement from all team members.
 
---
 
## 1. Static Cluster Membership (5 Voters, Majority = 3)
 
| Node ID | Role | Docker URL | Host Port |
| :--- | :--- | :--- | :--- |
| `hub` | `hub` | `http://hub:8000` | `8001` |
| `zone-a` | `zone` | `http://zone-a:8000` | `8002` |
| `zone-b` | `zone` | `http://zone-b:8000` | `8003` |
| `zone-c` | `zone` | `http://zone-c:8000` | `8004` |
| `zone-d` | `zone` | `http://zone-d:8000` | `8005` |
 
---
 
## 2. Shared Message Envelope (`node/models.py`)
 
Every node-to-node POST request carries this JSON envelope. No module hand-writes clock fields; the Time and Ordering hook stamps outgoing envelopes and merges incoming ones.
 
```json
{
  "msg_id": "a1b2c3d4e5f6...",
  "sender": "zone-a",
  "type": "HEARTBEAT",
  "lamport": 14,
  "vector": {"hub": 3, "zone-a": 6, "zone-b": 2, "zone-c": 2, "zone-d": 1},
  "term": 2,
  "seq": null,
  "client_id": null,
  "request_id": null,
  "wall_ts": 1790000123.45,
  "payload": {}
}
```
 
- `wall_ts` is **never** used for ordering, timeouts, or conflict resolution.
- All timers, timeouts, backoff, and staleness use `node.clock.timeutil.mono()` (`time.monotonic()`).
 
---
 
## 3. Inter-Role Python Interfaces
 
| From | To | Interface | Purpose |
| :--- | :--- | :--- | :--- |
| **Time and Ordering (Shafkath)** | **All** | `timeutil.now()`, `timeutil.mono()`, `LamportClock`, `VectorClock.compare(a, b)`, `EventJournal.record(...)` | Clock stamping/merging, skewable display time, causal timeline |
| **Fault Tolerance (Sachala)** | **All** | `Transport.send(peer, path, envelope, timeout)`, `Transport.set_fault(...)`, `Transport.is_blocked_incoming(sender)` | Outgoing HTTP RPCs + bidirectional `/admin/fault` shim |
| **Fault Tolerance (Sachala)** | **Consensus (Tishan)** | `FailureDetector.subscribe(cb)`, `reachable_set()` | Speeds up elections (with random jitter) and tracks quorum health |
| **Consensus (Tishan)** | **Replication (Bimsara)** | `RaftNode.propose(cmd, timeout)`, `is_leader()`, `leader_id()`, `current_term()`, `apply_callback(entry)` | Shared commands enter Raft log and apply deterministically in order |
| **Consensus (Tishan)** | **Fault Tolerance (Sachala)** | `RaftNode.catch_up(leader_id)` | Raft log catch-up during `CATCHING_UP` rejoin phase |
| **Replication (Bimsara)** | **Fault Tolerance (Sachala)** | `StateMachine.snapshot()`, `GossipService.handle_digest(...)` | State inspection and telemetry gap repair during rejoin |
| **Fault Tolerance (Sachala)** | **Replication (Bimsara)** | `FailureDetector.reachable_set()`, `LifecycleManager.is_active()` | Pick reachable gossip peers; reject `STRONG` reads if not `ACTIVE` |
| **Consensus (Tishan)** | **Time and Ordering (Shafkath)** | `RaftNode.commit_index` | Places committed shared decisions authoritatively on the timeline |
 
---
 
## 4. HTTP Routes & Error Conventions
 
| Route | Method | Purpose |
| :--- | :--- | :--- |
| `/health` | GET | Container liveness probe |
| `/raft/request_vote` | POST | Raft election RPC |
| `/raft/append_entries` | POST | Raft replication & leader heartbeat RPC |
| `/liveness/heartbeat` | POST | Peer heartbeat ping |
| `/telemetry/batch` | POST | Zone outbox batch push to Hub (`INSERT OR IGNORE` on `(zone, seq)`) |
| `/repl/gossip` | POST | Periodic peer telemetry summary gossip |
| `/repl/digest` | POST | Anti-entropy high-water-mark exchange |
| `/client/command` | POST | Shared decision (`ALLOCATE`, `REFILL`, `SET_VENT_MODE`, `SET_THRESHOLD`) |
| `/client/read` | GET | Read state (`?key=...&level=STRONG|STALE_OK`) |
| `/admin/state` | GET | Node status summary (dashboard & scripts) |
| `/admin/dump` | GET | Persisted log + applied state (invariant checker) |
| `/admin/timeline` | GET | Merged causal timeline (hub) |
| `/admin/fault` | POST | Inject/clear peer block, delay, or drop rules |
| `/admin/clock` | POST | Inject wall-clock offset (`{"offset_s": 5.0}`) |
| `/dashboard` | GET | Plain 1-page monitoring dashboard (hub) |
 
### HTTP Error Codes
- **Not leader:** HTTP `421` -> `{"error": "NOT_LEADER", "leader": "<node_id_or_null>"}`
- **No quorum / not active / commit timeout:** HTTP `503` -> `{"error": "NO_QUORUM"}`
- **Committed business rejection (insufficient water):** HTTP `200` -> `{"ok": false, "error": "INSUFFICIENT_WATER"}`
- **Committed CAS conflict (config version mismatch):** HTTP `200` -> `{"ok": false, "error": "VERSION_MISMATCH"}`
