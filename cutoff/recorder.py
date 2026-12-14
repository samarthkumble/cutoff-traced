"""Flight recorder: a local copy of every span Cutoff sends to Sentry.

Sentry SDK 3.x streams spans as "span" envelope items. These transports write each span,
exactly as sent, to runs/spans-<date>.jsonl. RecordingTransport then forwards to Sentry;
OfflineRecordingTransport sends nothing (no DSN, tests, judge demo).
The report and the trace assertions read these files, so the post's numbers come from the
same spans Sentry received.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import threading
from pathlib import Path

from sentry_sdk.transport import HttpTransport, Transport

_lock = threading.Lock()


def runs_dir() -> Path:
    return Path(os.environ.get("CUTOFF_RUNS_DIR", "runs"))


def _flatten(attrs: dict) -> dict:
    return {k: (v.get("value") if isinstance(v, dict) and "value" in v else v) for k, v in (attrs or {}).items()}


def write_spans(items: list[dict]) -> None:
    d = runs_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"spans-{_dt.date.today().isoformat()}.jsonl"
    with _lock, path.open("a", encoding="utf-8") as fh:
        for it in items:
            row = {k: it.get(k) for k in ("trace_id", "span_id", "parent_span_id", "name", "status",
                                          "start_timestamp", "end_timestamp", "is_segment")}
            row["attributes"] = _flatten(it.get("attributes", {}))
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _record(envelope) -> None:
    for item in envelope.items:
        if item.headers.get("type") == "span" and item.payload.json:
            write_spans(item.payload.json.get("items", []))


class RecordingTransport(HttpTransport):
    def capture_envelope(self, envelope) -> None:
        _record(envelope)
        super().capture_envelope(envelope)


class OfflineRecordingTransport(Transport):
    def capture_envelope(self, envelope) -> None:
        _record(envelope)

    def flush(self, *args, **kwargs) -> None:
        pass

    def kill(self) -> None:
        pass
