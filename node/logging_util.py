from __future__ import annotations

import json
import logging
import sys
from typing import Any, Callable, Optional


class JsonLogFormatter(logging.Formatter):
    """Emits one JSON object per log line without calling time.time() directly."""

    def __init__(
        self,
        node_id: str,
        now_fn: Optional[Callable[[], float]] = None,
        context_fn: Optional[Callable[[], dict[str, Any]]] = None,
    ) -> None:
        super().__init__()
        self.node_id = node_id
        self.now_fn = now_fn
        self.context_fn = context_fn

    def format(self, record: logging.LogRecord) -> str:
        ts = self.now_fn() if self.now_fn is not None else record.created
        ctx = self.context_fn() if self.context_fn is not None else {}

        entry: dict[str, Any] = {
            "ts": round(ts, 3),
            "node": self.node_id,
            "role": ctx.get("role", "follower"),
            "term": ctx.get("term", 0),
            "lamport": ctx.get("lamport", 0),
            "level": record.levelname,
            "event": getattr(record, "event", record.getMessage()),
        }

        extra_fields = getattr(record, "fields", None)
        if isinstance(extra_fields, dict):
            entry.update(extra_fields)

        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(entry, default=str)


def setup_logging(
    node_id: str,
    level: str = "INFO",
    now_fn: Optional[Callable[[], float]] = None,
    context_fn: Optional[Callable[[], dict[str, Any]]] = None,
) -> logging.Logger:
    logger = logging.getLogger(f"greenhouse.{node_id}")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.handlers.clear()
    logger.propagate = False

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter(node_id=node_id, now_fn=now_fn, context_fn=context_fn))
    logger.addHandler(handler)
    return logger


def log_event(logger: logging.Logger, event: str, level: int = logging.INFO, **fields: Any) -> None:
    logger.log(level, event, extra={"event": event, "fields": fields})