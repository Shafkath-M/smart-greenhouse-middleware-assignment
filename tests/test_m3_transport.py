from __future__ import annotations
 
import httpx
import pytest
 
from node.models import Envelope
from node.transport import PeerUnreachableError, Transport
 
 
def _make_env() -> Envelope:
    return Envelope(msg_id="m1", sender="zone-a", type="HEARTBEAT", payload={})
 
 
async def test_send_success_and_clock_stamper_hook() -> None:
    captured: dict = {}
 
    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = request.content.decode("utf-8")
        return httpx.Response(200, json={"ok": True})
 
    def stamp(env: Envelope) -> Envelope:
        return env.model_copy(update={"lamport": 7})
 
    t = Transport(
        node_id="zone-a",
        peers={"hub": "http://hub:8000", "zone-b": "http://zone-b:8000"},
        clock_stamper=stamp,
        http_transport=httpx.MockTransport(handler),
    )
    res = await t.send("hub", "/liveness/heartbeat", _make_env(), timeout=0.5)
    assert res == {"ok": True}
    assert captured["url"] == "http://hub:8000/liveness/heartbeat"
    assert '"lamport":7' in captured["body"] or '"lamport": 7' in captured["body"]
    await t.close()
 
 
async def test_bidirectional_block_drop_and_clear() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})
 
    t = Transport(
        node_id="zone-a",
        peers={"hub": "http://hub:8000", "zone-b": "http://zone-b:8000"},
        http_transport=httpx.MockTransport(handler),
    )
 
    t.set_fault("zone-b", "block")
    assert t.is_blocked_incoming("zone-b") is True
    assert t.is_blocked_incoming("hub") is False
    with pytest.raises(PeerUnreachableError):
        await t.send("zone-b", "/liveness/heartbeat", _make_env(), timeout=0.5)
 
    # 100% drop rule fails outgoing message
    t.set_fault("hub", "drop", prob=1.0)
    with pytest.raises(PeerUnreachableError):
        await t.send("hub", "/liveness/heartbeat", _make_env(), timeout=0.5)
        # Clear all restores communication
    t.set_fault("*", "clear")
    assert t.is_blocked_incoming("zone-b") is False
    res = await t.send("zone-b", "/liveness/heartbeat", _make_env(), timeout=0.5)
    assert res == {"ok": True}
    await t.close()
 
 
async def test_invalid_fault_action_raises() -> None:
    t = Transport(node_id="zone-a", peers={"hub": "http://hub:8000"})
    with pytest.raises(ValueError):
        t.set_fault("hub", "explode")
    await t.close()
