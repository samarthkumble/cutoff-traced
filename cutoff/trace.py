"""Sentry Agent Tracing for Cutoff (Sentry Python SDK 3.x, hand-built gen_ai spans).

Ollama isn't auto-instrumented by Sentry, so Cutoff builds the spans itself:

  invoke_agent Cutoff                   one email (its own trace; conversation = this email in this run)
    chat gemma4:e4b                     attempt 1 (tokens, load / prefill / decode time)
    execute_tool verify_field  x N      the grounding check, one span per field
    chat gemma4:e4b                     attempt 2, only if grounding rejected something
    execute_tool verify_field  x N
  rules Cutoff                          the deterministic eligibility rules over the whole inbox

Nothing is sent unless SENTRY_DSN is set; tracing is off entirely unless init() is called.
Prompts and emails stay out of Sentry unless CUTOFF_RECORD_CONTENT=1 (use that only on the
synthetic fixtures, never on a real inbox).
"""
from __future__ import annotations

import json
import os
from contextlib import contextmanager, nullcontext
from typing import Any

AGENT = "Cutoff"
_STATE: dict[str, Any] = {"on": False, "content": False, "run_id": "run", "labels": {}}


def set_labels(labels: dict) -> None:
    """eval only: hand labels let every verify span say whether the model was actually right."""
    _STATE["labels"] = labels or {}


def _model_correct(name: str, value, truth) -> bool:
    from . import branches as br
    from .evaluate import same
    pred = None if value in (None, [], "") else value
    if name == "branches" and pred is not None and not br.canonical_set(pred):
        pred = None
    if truth is None or pred is None:
        return truth is None and pred is None
    try:
        return same(name, truth, pred)
    except (TypeError, ValueError):
        return False


# Who checks the checker: grounding's verdict x the hand label.
QUADRANT = {(True, True): "accepted_right", (True, False): "accepted_wrong",
            (False, False): "rejected_wrong", (False, True): "rejected_right"}


def enabled() -> bool:
    return _STATE["on"]


def load_dotenv(path: str = ".env") -> None:
    """Read KEY=VALUE lines from .env into the environment (never printed, never overriding)."""
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def init(run_id: str, release: str) -> str:
    """Turn tracing on. Returns a one-line status for the console."""
    load_dotenv()
    import sentry_sdk
    from .recorder import OfflineRecordingTransport, RecordingTransport

    dsn = os.environ.get("SENTRY_DSN", "").strip()
    _STATE.update(on=True, run_id=run_id, content=os.environ.get("CUTOFF_RECORD_CONTENT", "0") == "1")
    sentry_sdk.init(
        dsn=dsn or "https://public@o0.ingest.sentry.io/0",
        transport=RecordingTransport if dsn else OfflineRecordingTransport,
        traces_sample_rate=1.0,
        release=release,
        environment=os.environ.get("CUTOFF_ENV", "laptop"),
        data_collection={"gen_ai": {"inputs": _STATE["content"], "outputs": _STATE["content"]}},
        _experiments={"agent_setup_complete": True},
    )
    where = "Sentry + runs/" if dsn else "runs/ only (no SENTRY_DSN)"
    return f"tracing on: run {run_id}, release {release}, spans -> {where}, content {'ON' if _STATE['content'] else 'off'}"


def flush() -> None:
    if _STATE["on"]:
        import sentry_sdk
        sentry_sdk.flush(timeout=30)


def _j(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)


def _parts(messages: list[dict]) -> str:
    return _j([{"role": m["role"], "parts": [{"type": "text", "content": m["content"]}]}
               for m in messages if m.get("role") != "system"])


@contextmanager
def email_run(email, model: str):
    """One invoke_agent span per email, in its own trace."""
    if not _STATE["on"]:
        yield None
        return
    import sentry_sdk
    with sentry_sdk.isolation_scope():
        sentry_sdk.new_trace()
        sentry_sdk.ai.set_conversation_id(f"{_STATE['run_id']}:{email.id}")
        attrs = {
            "sentry.op": "gen_ai.invoke_agent",
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": AGENT,
            "gen_ai.request.model": model,
            "cutoff.run_id": _STATE["run_id"],
            "cutoff.email_id": email.id,
            "cutoff.email_chars": len(email.full_text),
        }
        with sentry_sdk.start_span(name=f"invoke_agent {AGENT}", attributes=attrs) as span:
            yield span


def chat_span(model: str, messages: list[dict], attempt: int, think):
    if not _STATE["on"]:
        return nullcontext(None)
    import sentry_sdk
    attrs = {
        "sentry.op": "gen_ai.chat",
        "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": "ollama",
        "gen_ai.request.model": model,
        "gen_ai.agent.name": AGENT,
        "gen_ai.request.temperature": 0.0,
        "gen_ai.request.seed": 7,
        "cutoff.attempt": attempt,
        "cutoff.think": str(think),
        "cutoff.prompt_chars": sum(len(m.get("content", "")) for m in messages),
    }
    if _STATE["content"]:
        sys_msg = next((m["content"] for m in messages if m.get("role") == "system"), None)
        if sys_msg:
            attrs["gen_ai.system_instructions"] = sys_msg
        attrs["gen_ai.input.messages"] = _parts(messages)
    return sentry_sdk.start_span(name=f"chat {model}", attributes=attrs)


def record_chat(span, resp: dict, num_ctx: int) -> None:
    """Copy Ollama's own counters onto the chat span."""
    if span is None:
        return
    pin = int(resp.get("prompt_eval_count") or 0)
    pout = int(resp.get("eval_count") or 0)
    span.set_attribute("gen_ai.response.model", resp.get("model") or "unknown")
    span.set_attribute("gen_ai.response.finish_reasons", _j([resp.get("done_reason", "stop")]))
    span.set_attribute("gen_ai.usage.input_tokens", pin)
    span.set_attribute("gen_ai.usage.output_tokens", pout)
    span.set_attribute("gen_ai.usage.total_tokens", pin + pout)
    span.set_attribute("ollama.num_ctx", num_ctx)
    span.set_attribute("cutoff.context_fill", round(pin / num_ctx, 3) if num_ctx else 0)
    for k in ("load_duration", "prompt_eval_duration", "eval_duration", "total_duration"):
        if resp.get(k) is not None:
            span.set_attribute(f"ollama.{k}_ms", round(resp[k] / 1e6, 1))
    if pin and resp.get("prompt_eval_duration"):
        span.set_attribute("ollama.prefill_tokens_per_s", round(pin / (resp["prompt_eval_duration"] / 1e9), 1))
    if pout and resp.get("eval_duration"):
        span.set_attribute("gen_ai.response.tokens_per_second", round(pout / (resp["eval_duration"] / 1e9), 2))
    if resp.get("_cutoff_think_fallback"):
        span.set_attribute("cutoff.think_fallback", True)
    if _STATE["content"]:
        span.set_attribute("gen_ai.output.messages", _j([{"role": "assistant", "parts": [
            {"type": "text", "content": resp.get("message", {}).get("content", "")}]}]))


def chat_error(span, exc: BaseException) -> None:
    if span is not None:
        span.status = "error"
        span.set_attribute("error.type", type(exc).__name__)
        span.set_attribute("sentry.status.message", str(exc)[:300])


def verify_spans(extraction, attempt: int, rejected: list[str]) -> None:
    """One execute_tool span per field: the deterministic grounding check's verdict."""
    if not _STATE["on"]:
        return
    import sentry_sdk
    label = _STATE["labels"].get(extraction.email_id)
    if label is not None and not label.get("is_drive", True):
        label = None  # non-drives have no field labels
    for name, f in extraction.fields.items():
        attrs = {
            "sentry.op": "gen_ai.execute_tool",
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.agent.name": AGENT,
            "gen_ai.tool.name": "verify_field",
            "gen_ai.tool.description": "Grounding: is the evidence in the email, and is the value in the evidence?",
            "gen_ai.tool.call.arguments": _j({"field": name, "attempt": attempt}),
            "cutoff.field": name,
            "cutoff.attempt": attempt,
            "cutoff.stated": f.value not in (None, [], ""),
            "cutoff.verified": name not in rejected,
        }
        if label is not None:
            right = _model_correct(name, f.value, label.get(name))
            attrs["cutoff.model_correct"] = right
            attrs["cutoff.check_outcome"] = QUADRANT[(name not in rejected, right)]
        with sentry_sdk.start_span(name="execute_tool verify_field", attributes=attrs) as span:
            if name in rejected:
                span.status = "error"
                span.set_attribute("error.type", "Omitted" if (f.reason or "").startswith("the email talks about")
                                   else "Ungrounded")
                span.set_attribute("cutoff.reject_reason", (f.reason or "")[:200])
            span.set_attribute("gen_ai.tool.call.result", _j({"verified": name not in rejected}))


def mark_cache_hit(span, hit: bool) -> None:
    if span is not None:
        span.set_attribute("cutoff.cache_hit", hit)


def finish_email(span, extraction) -> None:
    if span is None:
        return
    m = extraction.meta
    span.set_attribute("cutoff.attempts", m.get("attempts", 1))
    span.set_attribute("cutoff.is_drive", extraction.is_placement_drive)
    span.set_attribute("cutoff.rejected_first", len(m.get("rejected_first", [])))
    span.set_attribute("cutoff.unknown_final", len(m.get("rejected_final", [])))
    if _STATE["content"]:
        span.set_attribute("gen_ai.output.messages", _j([{"role": "assistant", "parts": [
            {"type": "text", "content": _j(extraction.to_dict()["fields"])}]}]))


@contextmanager
def rules_run(n_emails: int):
    if not _STATE["on"]:
        yield None
        return
    import sentry_sdk
    with sentry_sdk.isolation_scope():
        sentry_sdk.new_trace()
        with sentry_sdk.start_span(name=f"rules {AGENT}", attributes={
                "sentry.op": "cutoff.rules", "cutoff.run_id": _STATE["run_id"], "cutoff.emails": n_emails}) as span:
            yield span


def finish_rules(span, verdicts) -> None:
    if span is None:
        return
    from collections import Counter
    for verdict, n in Counter(v.verdict for v in verdicts).items():
        span.set_attribute(f"cutoff.verdict.{verdict.lower()}", n)
