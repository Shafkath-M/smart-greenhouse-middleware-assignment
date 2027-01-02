from __future__ import annotations
 
import csv
import json
from pathlib import Path
 
import httpx
 
from client.client import CsvLogger, GreenhouseClient
 
 
async def test_client_follows_421_and_reuses_same_request_id(tmp_path: Path) -> None:
    seen: list[tuple[str, str]] = []
 
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        seen.append((str(request.url.host), body["request_id"]))
        if request.url.host == "hub":
            return httpx.Response(421, json={"error": "NOT_LEADER", "leader": "zone-b"})
        if request.url.host == "zone-b":
            return httpx.Response(200, json={"ok": True, "grant_id": "g1"})
        return httpx.Response(503, json={"error": "NO_QUORUM"})
 
    csv_path = tmp_path / "run.csv"
    logger = CsvLogger(csv_path)
    cli = GreenhouseClient(
        nodes={"hub": "http://hub:8000", "zone-a": "http://zone-a:8000", "zone-b": "http://zone-b:8000"},
        client_id="c1",
        csv_logger=logger,
        http_transport=httpx.MockTransport(handler),
    )
 
    out = await cli.send_command({"type": "ALLOCATE", "zone": "zone-a", "liters": 20})
    logger.close()
    await cli.close()
 
    assert out["status"] == "ok"
    assert out["target"] == "zone-b"
    assert len(seen) == 2
    assert seen[0][1] == seen[1][1]  # SAME request_id on redirect!
 
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8")))
    assert len(rows) == 2
    assert rows[0]["status"] == "not_leader"
    assert rows[1]["status"] == "ok"
 
 
async def test_client_stops_on_committed_rejection_and_handles_timeout() -> None:
    calls = {"n": 0}
 
    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ReadTimeout("simulated timeout")
        return httpx.Response(200, json={"ok": False, "error": "INSUFFICIENT_WATER"})
 
    cli = GreenhouseClient(
        nodes={"hub": "http://hub:8000", "zone-a": "http://zone-a:8000"},
        client_id="c2",
        http_transport=httpx.MockTransport(handler),
    )
    out = await cli.send_command({"type": "ALLOCATE", "zone": "zone-a", "liters": 60})
    await cli.close()
 
    assert out["status"] == "rejected"
    assert out["result"]["error"] == "INSUFFICIENT_WATER"
    assert calls["n"] == 2  # retried once after timeout, then stopped cleanly
