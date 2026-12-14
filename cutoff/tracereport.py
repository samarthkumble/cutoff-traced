"""Numbers for the write-up, computed only from recorded spans (the copy of what Sentry got).

  python -m cutoff.tracereport runs            table by release
  python -m cutoff.tracereport runs --md       same, as Markdown
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path


def load(paths: list[Path]) -> list[dict]:
    rows = []
    for p in paths:
        for f in (sorted(p.glob("spans-*.jsonl")) if p.is_dir() else [p]):
            rows += [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    return rows


def pct(xs: list[float], q: float):
    if not xs:
        return None
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo), 2)


def emails(rows: list[dict]) -> list[dict]:
    """One record per invoke_agent span (one email), children rolled up by segment."""
    seg = defaultdict(list)
    for r in rows:
        seg[(r["trace_id"], r["attributes"].get("sentry.segment.id"))].append(r)
    out = []
    for spans in seg.values():
        for agent in [s for s in spans if s["attributes"].get("sentry.op") == "gen_ai.invoke_agent"]:
            a = agent["attributes"]
            chats = [s["attributes"] for s in spans if s["attributes"].get("sentry.op") == "gen_ai.chat"]
            ver = [s["attributes"] for s in spans if s["attributes"].get("gen_ai.tool.name") == "verify_field"]
            g = lambda k: sum(c.get(k, 0) or 0 for c in chats)  # noqa: E731
            out.append({
                "release": a.get("sentry.release", "?"), "run_id": a.get("cutoff.run_id"),
                "env": a.get("sentry.environment", "?"),
                "release_env": f'{a.get("sentry.release", "?")} [{a.get("sentry.environment", "?")}]',
                "email_id": a.get("cutoff.email_id"), "cache_hit": bool(a.get("cutoff.cache_hit")),
                "latency_s": agent["end_timestamp"] - agent["start_timestamp"],
                "model_calls": len(chats), "attempts": a.get("cutoff.attempts", 1),
                "tok_in": g("gen_ai.usage.input_tokens"), "tok_out": g("gen_ai.usage.output_tokens"),
                "load_s": g("ollama.load_duration_ms") / 1000, "prefill_s": g("ollama.prompt_eval_duration_ms") / 1000,
                "decode_s": g("ollama.eval_duration_ms") / 1000,
                "retry_tok_out": sum(c.get("gen_ai.usage.output_tokens", 0) for c in chats if c.get("cutoff.attempt") == 2),
                "max_fill": max([c.get("cutoff.context_fill", 0) for c in chats] or [0]),
                "rejected_first": a.get("cutoff.rejected_first", 0), "unknown_final": a.get("cutoff.unknown_final", 0),
                "verify_checks": len(ver),
                "outcomes": [v.get("cutoff.check_outcome") for v in ver if v.get("cutoff.check_outcome")], "model_errors": sum(1 for s in spans if s["attributes"].get("sentry.op") == "gen_ai.chat" and s.get("status") == "error"),
            })
    return out


PAUSED_S = 600  # no email takes 10 minutes; a run this long spans a closed lid or a sleeping laptop


def summarise(es: list[dict]) -> dict:
    live = [e for e in es if not e["cache_hit"]]
    paused = [e for e in live if e["latency_s"] > PAUSED_S]
    timed = [e for e in live if e["latency_s"] <= PAUSED_S]  # latency only; tokens use every email
    lat = [e["latency_s"] for e in timed]
    tot = lambda k: round(sum(e[k] for e in timed), 1)  # noqa: E731
    wall = sum(lat) or 1
    return {
        "emails": len(es), "cache_hits": len(es) - len(live), "paused_excluded_from_latency": len(paused),
        "p50_s": pct(lat, .5), "p95_s": pct(lat, .95),
        "model_calls": sum(e["model_calls"] for e in live),
        "retries": sum(1 for e in live if e["attempts"] > 1),
        "tok_in_per_email": round(statistics.mean([e["tok_in"] for e in live]), 1) if live else None,
        "tok_out_per_email": round(statistics.mean([e["tok_out"] for e in live]), 1) if live else None,
        "retry_tok_out": sum(e["retry_tok_out"] for e in live),
        "load_share": f"{100 * tot('load_s') / wall:.0f}%", "prefill_share": f"{100 * tot('prefill_s') / wall:.0f}%",
        "decode_share": f"{100 * tot('decode_s') / wall:.0f}%",
        "max_context_fill": max([e["max_fill"] for e in live] or [0]),
        "fields_rejected_first": sum(e["rejected_first"] for e in es), "fields_unknown_final": sum(e["unknown_final"] for e in es),
        "model_errors": sum(e["model_errors"] for e in es),
        # Grounding vs hand labels (eval runs only): accepted_wrong is the dangerous one,
        # rejected_right is a retry the model didn't need.
        **{k: sum(e["outcomes"].count(k) for e in es)
           for k in ("accepted_right", "accepted_wrong", "rejected_wrong", "rejected_right")},
        "cost_usd": 0.0,  # local Ollama: no per-token bill
    }


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*", type=Path, default=[Path("runs")])
    ap.add_argument("--by", default="release_env", choices=["release_env", "release", "run_id"])
    ap.add_argument("--md", action="store_true")
    a = ap.parse_args(argv)
    groups = defaultdict(list)
    for e in emails(load(a.paths)):
        groups[e[a.by]].append(e)
    table = {k: summarise(v) for k, v in sorted(groups.items())}
    if not a.md:
        print(json.dumps(table, indent=2))
        return
    if not table:
        print("no runs recorded")
        return
    cols = list(next(iter(table.values())))
    print(f"| {a.by} | " + " | ".join(cols) + " |")
    print("|" + "---|" * (len(cols) + 1))
    for k, v in table.items():
        print(f"| {k} | " + " | ".join(str(v[c]) for c in cols) + " |")


if __name__ == "__main__":
    main()
