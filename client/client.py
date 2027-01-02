from __future__ import annotations
 
import argparse
import asyncio
import csv
import json
from pathlib import Path
from typing import Any, Optional
 
import httpx
 
from node.clock import timeutil
 
CSV_COLUMNS: list[str] = [
    "wall_ts",
    "client_id",
    "request_id",
    "op",
    "target_node",
    "attempt",
    "status",
    "latency_ms",
    "result",
    "value_read",
]
 
DEFAULT_NODE_MAP: dict[str, str] = {
    "hub": "http://localhost:8001",
    "zone-a": "http://localhost:8002",
    "zone-b": "http://localhost:8003",
    "zone-c": "http://localhost:8004",
    "zone-d": "http://localhost:8005",
}
 
 
class CsvLogger:
    """Thread/task-safe async CSV writer for client observations."""
 
    def __init__(self, out_path: Path) -> None:
        self.out_path = Path(out_path)
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        self._file = self.out_path.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=CSV_COLUMNS)
        self._writer.writeheader()
        self._file.flush()
        self.rows: list[dict[str, Any]] = []
 
    def log(self, row: dict[str, Any]) -> None:
        clean = {col: row.get(col, "") for col in CSV_COLUMNS}
        self.rows.append(clean)
        self._writer.writerow(clean)
        self._file.flush()
 
    def close(self) -> None:
        self._file.close()
 
 
class GreenhouseClient:
    """Async client supporting 421 leader redirects and idempotent request_id retries."""
 
    def __init__(
        self,
        nodes: dict[str, str],
        client_id: str,
        csv_logger: Optional[CsvLogger] = None,
        timeout_s: float = 2.0,
        max_attempts: int = 8,
        http_transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.nodes = {k: v.rstrip("/") for k, v in nodes.items()}
        self.node_ids = list(self.nodes.keys())
        self.client_id = client_id
        self.csv_logger = csv_logger
        self.timeout_s = float(timeout_s)
        self.max_attempts = max(1, int(max_attempts))
        self._preferred_leader: Optional[str] = None
        self._seq = 0
        self._client = httpx.AsyncClient(transport=http_transport)
 
    def next_request_id(self) -> str:
        self._seq += 1
        return f"{self.client_id}-{self._seq:06d}"
 
    def _pick_target(self, attempt: int) -> str:
        if attempt == 1 and self._preferred_leader in self.nodes:
            return self._preferred_leader
        return self.node_ids[(attempt - 1) % len(self.node_ids)]
 
    def _record(self, row: dict[str, Any]) -> None:
        if self.csv_logger is not None:
            self.csv_logger.log(row)
 
    async def send_command(
        self,
        payload: dict[str, Any],
        request_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Send a Tier-2 command, retrying with the SAME request_id until decided."""
        req_id = request_id or payload.get("request_id") or self.next_request_id()
        body = dict(payload)
        body["client_id"] = self.client_id
        body["request_id"] = req_id
        op = str(body.get("type", "UNKNOWN"))
 
        target = self._pick_target(1)
        last_outcome: dict[str, Any] = {"status": "error", "request_id": req_id, "error": "NO_ATTEMPTS"}
 
        for attempt in range(1, self.max_attempts + 1):
            url = f"{self.nodes[target]}/client/command"
            t0 = timeutil.mono()
            wall_ts = round(timeutil.now(), 3)
            try:
                resp = await self._client.post(url, json=body, timeout=self.timeout_s)
                latency_ms = round((timeutil.mono() - t0) * 1000.0, 2)
                data = resp.json() if resp.content else {}
 
                if resp.status_code == 421:
                    hint = data.get("leader") or data.get("detail", {}).get("leader")
                    self._preferred_leader = hint if hint in self.nodes else None
                    self._record({
                        "wall_ts": wall_ts, "client_id": self.client_id, "request_id": req_id,
                        "op": op, "target_node": target, "attempt": attempt,
                        "status": "not_leader", "latency_ms": latency_ms,
                        "result": json.dumps(data), "value_read": "",
                    })
                    if self._preferred_leader and self._preferred_leader != target:
                        target = self._preferred_leader
                    else:
                        target = self.node_ids[attempt % len(self.node_ids)]
                    last_outcome = {"status": "not_leader", "request_id": req_id, "result": data}
                    continue
 
                if resp.status_code == 503:
                    self._record({
                        "wall_ts": wall_ts, "client_id": self.client_id, "request_id": req_id,
                        "op": op, "target_node": target, "attempt": attempt,
                        "status": "error", "latency_ms": latency_ms,
                        "result": json.dumps(data), "value_read": "",
                    })
                    target = self.node_ids[attempt % len(self.node_ids)]
                    last_outcome = {"status": "error", "request_id": req_id, "result": data}
                    await asyncio.sleep(0.15)
                    continue
 
                if resp.status_code == 200:
                    ok = bool(data.get("ok", True))
                    status = "ok" if ok else "rejected"
                    self._preferred_leader = target
                    self._record({
                        "wall_ts": wall_ts, "client_id": self.client_id, "request_id": req_id,
                        "op": op, "target_node": target, "attempt": attempt,
                        "status": status, "latency_ms": latency_ms,
                        "result": json.dumps(data), "value_read": "",
                    })
                    return {"status": status, "request_id": req_id, "result": data, "target": target}
 
                self._record({
                    "wall_ts": wall_ts, "client_id": self.client_id, "request_id": req_id,
                    "op": op, "target_node": target, "attempt": attempt,
                    "status": "error", "latency_ms": latency_ms,
                    "result": json.dumps(data), "value_read": "",
                })
                target = self.node_ids[attempt % len(self.node_ids)]
                last_outcome = {"status": "error", "request_id": req_id, "result": data}
            except httpx.TimeoutException:
                latency_ms = round((timeutil.mono() - t0) * 1000.0, 2)
                self._record({
                    "wall_ts": wall_ts, "client_id": self.client_id, "request_id": req_id,
                    "op": op, "target_node": target, "attempt": attempt,
                    "status": "timeout", "latency_ms": latency_ms, "result": "", "value_read": "",
                })
                target = self.node_ids[attempt % len(self.node_ids)]
                last_outcome = {"status": "timeout", "request_id": req_id}
            except httpx.HTTPError as exc:
                latency_ms = round((timeutil.mono() - t0) * 1000.0, 2)
                self._record({
                    "wall_ts": wall_ts, "client_id": self.client_id, "request_id": req_id,
                    "op": op, "target_node": target, "attempt": attempt,
                    "status": "error", "latency_ms": latency_ms,
                    "result": str(exc), "value_read": "",
                })
                target = self.node_ids[attempt % len(self.node_ids)]
                last_outcome = {"status": "error", "request_id": req_id, "error": str(exc)}
 
        return last_outcome
 
    async def read(self, key: str = "reservoir", level: str = "STRONG", target: Optional[str] = None) -> dict[str, Any]:
        node = target or self._preferred_leader or self.node_ids[0]
        req_id = self.next_request_id()
        t0 = timeutil.mono()
        wall_ts = round(timeutil.now(), 3)
        try:
            resp = await self._client.get(
                f"{self.nodes[node]}/client/read",
                params={"key": key, "level": level},
                timeout=self.timeout_s,
            )
            latency_ms = round((timeutil.mono() - t0) * 1000.0, 2)
            data = resp.json() if resp.content else {}
            status = "ok" if resp.status_code == 200 else ("not_leader" if resp.status_code == 421 else "error")
            self._record({
                "wall_ts": wall_ts, "client_id": self.client_id, "request_id": req_id,
                "op": f"READ_{level}", "target_node": node, "attempt": 1,
                "status": status, "latency_ms": latency_ms,
                "result": "", "value_read": json.dumps(data),
            })
            return {"status": status, "status_code": resp.status_code, "data": data}
        except httpx.HTTPError as exc:
            latency_ms = round((timeutil.mono() - t0) * 1000.0, 2)
            self._record({
                "wall_ts": wall_ts, "client_id": self.client_id, "request_id": req_id,
                "op": f"READ_{level}", "target_node": node, "attempt": 1,
                "status": "error", "latency_ms": latency_ms,
                "result": str(exc), "value_read": "",
            })
            return {"status": "error", "error": str(exc)}
 
    async def close(self) -> None:
        await self._client.aclose()
 
 
def parse_node_urls(raw: str) -> dict[str, str]:
    items = [x.strip().rstrip("/") for x in raw.split(",") if x.strip()]
    known_names = list(DEFAULT_NODE_MAP.keys())
    nodes: dict[str, str] = {}
    for idx, item in enumerate(items):
        if "=" in item:
            nid, url = item.split("=", 1)
            nodes[nid.strip()] = url.strip().rstrip("/")
        else:
            name = known_names[idx] if idx < len(known_names) else f"node-{idx}"
            nodes[name] = item
    return nodes
 
 
async def _run_worker(
    nodes: dict[str, str],
    client_id: str,
    ops: int,
    scenario: str,
    csv_logger: CsvLogger,
) -> None:
    cli = GreenhouseClient(nodes=nodes, client_id=client_id, csv_logger=csv_logger)
    try:
        for i in range(ops):
            if scenario == "mixed" and i % 3 == 0:
                await cli.read(key="reservoir", level="STALE_OK" if i % 6 == 0 else "STRONG")
            elif scenario == "conflict":
                await cli.send_command({"type": "ALLOCATE", "zone": "zone-a", "liters": 60})
            else:
                if i % 5 == 4:
                    await cli.send_command({"type": "REFILL", "liters": 40})
                else:
                    await cli.send_command({"type": "ALLOCATE", "zone": "zone-a", "liters": 5})
    finally:
        await cli.close()
 
 
async def run_workload(args: argparse.Namespace) -> None:
    nodes = parse_node_urls(args.nodes) if args.nodes else dict(DEFAULT_NODE_MAP)
    csv_logger = CsvLogger(Path(args.out))
    try:
        await asyncio.gather(
            *(
                _run_worker(nodes, f"c{idx + 1}", args.ops, args.scenario, csv_logger)
                for idx in range(args.clients)
            )
        )
    finally:
        csv_logger.close()
 
 
def main() -> None:
    parser = argparse.ArgumentParser(description="Concurrent Smart Greenhouse Client")
    parser.add_argument("--nodes", default="", help="Comma-separated node URLs or id=url pairs")
    parser.add_argument("--clients", type=int, default=3)
    parser.add_argument("--ops", type=int, default=10)
    parser.add_argument("--scenario", choices=["allocate", "mixed", "conflict"], default="allocate")
    parser.add_argument("--out", default="results/client_run.csv")
    args = parser.parse_args()
    asyncio.run(run_workload(args))
 
 
if __name__ == "__main__":
    main()
