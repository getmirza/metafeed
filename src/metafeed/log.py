"""Structured JSON log lines. Never pass article text or secrets as fields."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from typing import Any


def log_event(trace_id: str | None, stage: str, event: str, **fields: Any) -> None:
    record = {
        "ts": datetime.now(UTC).isoformat(timespec="seconds"),
        "trace_id": trace_id,
        "stage": stage,
        "event": event,
        **fields,
    }
    sys.stdout.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    sys.stdout.flush()
