# This file supports four operations:

# 1. Block
# Completely prevent communication with a particular node.
# Example: Node A cannot communicate with Node B.


# 2. Delay
# Make messages arrive later than normal.
# Example: Every message to Node B waits 2 seconds.


# 3. Drop
# Randomly discard messages.
# Example: With a 50% drop probability, approximately half the messages are discarded over many attempts.


# 4. Clear
# Remove fault rules and restore normal communication.
# Example: Clear the block on Node B.

from __future__ import annotations
 
import asyncio
import random
from dataclasses import dataclass
from typing import Any, Callable, Optional
 
import httpx
 
from node.models import Envelope
 
 
class PeerUnreachableError(Exception):
    """Raised when a peer is blocked, dropped, timed out, or unreachable."""
 
 
@dataclass
class FaultRule:
    blocked: bool = False
    delay_ms: int = 0
    drop_prob: float = 0.0
 
 
class Transport:
    """Shared async HTTP transport with bidirectional fault-injection shim.
 
    Reuses a single httpx.AsyncClient for all outgoing node-to-node RPCs.
    """
 
    def __init__(
        self,
        node_id: str,
        peers: dict[str, str],
        clock_stamper: Optional[Callable[[Envelope], Envelope]] = None,
        rng: Optional[random.Random] = None,
        http_transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.node_id = node_id
        self.peers = {k: v.rstrip("/") for k, v in peers.items()}
        self._clock_stamper = clock_stamper
        self._rng = rng or random.Random()
        self._rules: dict[str, FaultRule] = {}
        self._client = httpx.AsyncClient(transport=http_transport)
 
    def _rule_for(self, peer: str) -> FaultRule:
        if peer not in self._rules:
            self._rules[peer] = FaultRule()
        return self._rules[peer]

    #Applies a fault such as block, delay or drop.------------------------------------
    def set_fault(
            self,
            peer: str,
            action: str,
            ms: Optional[int] = None,
            prob: Optional[float] = None,
        ) -> None:
            action = action.lower().strip()
            if action == "clear":
                if peer == "*":
                    self._rules.clear()
                else:
                    self._rules.pop(peer, None)
                return
    
            rule = self._rule_for(peer)
            if action == "block":
                rule.blocked = True
            elif action == "delay":
                rule.delay_ms = max(0, int(ms or 0))
            elif action == "drop":
                rule.drop_prob = max(0.0, min(1.0, float(prob if prob is not None else 0.0)))
            else:
                raise ValueError(f"Unsupported fault action: {action!r}")


    #Shows currently configured faults.-----------------------------------------------
    def get_faults(self) -> dict[str, dict[str, Any]]:
        return {
            peer: {
                "blocked": rule.blocked,
                "delay_ms": rule.delay_ms,
                "drop_prob": rule.drop_prob,
            }
            for peer, rule in self._rules.items()
        }

    #Checks whether an incoming sender is blocked.-----------------------------------
    def is_blocked_incoming(self, sender: str) -> bool:
        """Used by FastAPI Depends() hook so partitions are cleanly bidirectional."""
        rule = self._rules.get(sender)
        wildcard = self._rules.get("*")
        return bool((rule and rule.blocked) or (wildcard and wildcard.blocked))

    #Sends a message to another node.------------------------------------------------
    async def send(
        self,
        peer: str,
        path: str,
        envelope: Envelope,
        timeout: float = 0.5,
    ) -> dict[str, Any]:
        if peer not in self.peers:
            raise PeerUnreachableError(f"Unknown peer: {peer}")
        if timeout <= 0:
            raise ValueError("Explicit positive timeout is required for every RPC")

        if self._clock_stamper is not None:
            envelope = self._clock_stamper(envelope)

        rule = self._rules.get(peer)
        wildcard = self._rules.get("*")
        if (rule and rule.blocked) or (wildcard and wildcard.blocked):
            raise PeerUnreachableError(f"Peer {peer} is blocked by fault rule")

        delay_ms = max(rule.delay_ms if rule else 0, wildcard.delay_ms if wildcard else 0)
        if delay_ms > 0:
            await asyncio.sleep(delay_ms / 1000.0)

        drop_prob = max(rule.drop_prob if rule else 0.0, wildcard.drop_prob if wildcard else 0.0)
        if drop_prob > 0.0 and self._rng.random() < drop_prob:
            raise PeerUnreachableError(f"Message to {peer} dropped by fault rule (p={drop_prob})")

        url = f"{self.peers[peer]}/{path.lstrip('/')}"
        try:
            response = await self._client.post(
                url,
                json=envelope.model_dump(mode="json"),
                timeout=timeout,
            )
            response.raise_for_status()
            return response.json()
        except (httpx.TimeoutException, httpx.HTTPError) as exc:
            raise PeerUnreachableError(f"RPC to {peer} {path} failed: {exc}") from exc

    #Closes the HTTP client when finished.-----------------------------------------------
    async def close(self) -> None:
        await self._client.aclose()
