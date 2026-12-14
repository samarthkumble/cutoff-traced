"""Trace assertions: checks that run over the recorded spans, not over the code.

Exit 1 when a run broke a rule, so the weekly run (or CI on the recorded demo runs) goes red
when Cutoff is "green but wrong" or quietly wasteful.

  python -m cutoff.traceassert runs [--release cutoff@v3] [--max-retry-share 0.2]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .tracereport import emails, load

RULES = {
    "context-headroom": "a model call used >=95% of its context window (Ollama cuts the rest silently)",
    "no-length-stop": "a model call stopped because it ran out of output tokens (cut-off JSON)",
    "no-silent-extra-call": "Ollama refused the think switch and Cutoff silently asked a second time",
    "no-model-errors": "a model call failed",
    "retry-budget": "more emails needed a retry than the budget allows",
}


def check(rows: list[dict], release: str | None = None, max_retry_share: float = 0.2) -> list[tuple[str, str]]:
    bad = []
    for s in rows:
        a = s["attributes"]
        if release and a.get("sentry.release") != release:
            continue
        if a.get("sentry.op") != "gen_ai.chat":
            continue
        where = f"trace={s['trace_id']} span={s['span_id']}"
        if (a.get("cutoff.context_fill") or 0) >= 0.95:
            bad.append(("context-headroom", where))
        if "length" in json.loads(a.get("gen_ai.response.finish_reasons") or "[]"):
            bad.append(("no-length-stop", where))
        if a.get("cutoff.think_fallback"):
            bad.append(("no-silent-extra-call", where))
        if s.get("status") == "error":
            bad.append(("no-model-errors", where))
    es = [e for e in emails(rows) if not e["cache_hit"] and (not release or e["release"] == release)]
    if es:
        share = sum(1 for e in es if e["attempts"] > 1) / len(es)
        if share > max_retry_share:
            bad.append(("retry-budget", f"{share:.0%} of {len(es)} emails retried (budget {max_retry_share:.0%})"))
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*", type=Path, default=[Path("runs")])
    ap.add_argument("--release")
    ap.add_argument("--max-retry-share", type=float, default=0.2)
    a = ap.parse_args(argv)
    bad = check(load(a.paths), a.release, a.max_retry_share)
    if not bad:
        print("all trace assertions passed")
        return 0
    seen: dict[str, int] = {}
    for rule, _ in bad:
        seen[rule] = seen.get(rule, 0) + 1
    for rule, n in seen.items():
        print(f"FAIL {rule} ({n}): {RULES[rule]}")
    for rule, where in bad[:10]:
        print(f"  {rule:22} {where}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
