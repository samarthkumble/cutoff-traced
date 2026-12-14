"""Sentry Agent Tracing: the spans Cutoff emits, the report and the trace assertions.

Uses a fake Ollama (same response shape as /api/chat) and the offline recorder, so nothing
is sent anywhere.
"""
import json

import pytest

from cutoff import gemma, trace, traceassert, tracereport
from tests.test_core import BANYAN, _resp, mail


def ollama_like(resp, prompt=900, out=280, load_ms=0, prefill_ms=20000, decode_ms=14000, reason="stop"):
    resp = dict(resp)
    resp.update(model="gemma4:e4b", done_reason=reason, prompt_eval_count=prompt, eval_count=out,
                load_duration=load_ms * 1e6, prompt_eval_duration=prefill_ms * 1e6,
                eval_duration=decode_ms * 1e6, total_duration=(load_ms + prefill_ms + decode_ms) * 1e6)
    return resp


@pytest.fixture
def traced(tmp_path, monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.setenv("CUTOFF_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.chdir(tmp_path)  # no .env picked up from the project
    trace.init("test-run", "cutoff@test")
    yield tmp_path / "runs"
    trace._STATE["on"] = False


def spans(runs):
    trace.flush()
    return tracereport.load([runs])


def retry_case(monkeypatch, second_reason="stop", fallback=False):
    first = _resp(min_cgpa=(6.0, "Candidates must have 60% throughout in 10th, 12th and B.E."),
                  branches=(["All branches"], "All branches are eligible."))
    second = _resp(min_percentage=(60, "Candidates must have 60% throughout in 10th, 12th and B.E."),
                   branches=(["All branches"], "All branches are eligible."))
    seq = iter([ollama_like(first, load_ms=9000), ollama_like(second, prompt=1700, reason=second_reason)])

    def fake(m, model, think):
        r = next(seq)
        if fallback:
            r["_cutoff_think_fallback"] = True
        return r
    monkeypatch.setattr(gemma, "_chat", fake)


def test_one_email_is_one_agent_run_with_model_and_tool_spans(traced, monkeypatch, tmp_path):
    retry_case(monkeypatch)
    gemma.extract(mail(BANYAN), model="gemma4:e4b", cache_dir=tmp_path / "c")
    rows = spans(traced)
    by_op = {}
    for r in rows:
        by_op.setdefault(r["attributes"].get("sentry.op"), []).append(r)
    assert len(by_op["gen_ai.invoke_agent"]) == 1
    chats = sorted(by_op["gen_ai.chat"], key=lambda r: r["attributes"]["cutoff.attempt"])
    assert [c["attributes"]["cutoff.attempt"] for c in chats] == [1, 2]
    a = chats[0]["attributes"]
    assert a["gen_ai.provider.name"] == "ollama" and a["gen_ai.request.model"] == "gemma4:e4b"
    assert a["gen_ai.usage.input_tokens"] == 900 and a["gen_ai.usage.output_tokens"] == 280
    assert a["ollama.load_duration_ms"] == 9000 and a["ollama.num_ctx"] == 8192
    assert a["gen_ai.conversation.id"] == f"test-run:{mail(BANYAN).id}"
    assert "gen_ai.input.messages" not in a                    # content off by default
    tools = by_op["gen_ai.execute_tool"]
    assert len(tools) == 16                                    # 8 fields x 2 attempts
    failed = [t for t in tools if t["status"] == "error"]
    assert [t["attributes"]["cutoff.field"] for t in failed] == ["min_cgpa"]
    assert failed[0]["attributes"]["cutoff.attempt"] == 1


def test_cache_hit_makes_no_chat_span(traced, monkeypatch, tmp_path):
    retry_case(monkeypatch)
    gemma.extract(mail(BANYAN), model="gemma4:e4b", cache_dir=tmp_path / "c")
    monkeypatch.setattr(gemma, "_chat", lambda *a: pytest.fail("cache should answer"))
    gemma.extract(mail(BANYAN), model="gemma4:e4b", cache_dir=tmp_path / "c")
    es = tracereport.emails(spans(traced))
    assert sorted(e["cache_hit"] for e in es) == [False, True]
    assert [e["model_calls"] for e in es if e["cache_hit"]] == [0]


def test_report_splits_time_and_counts_retry_tokens(traced, monkeypatch, tmp_path):
    retry_case(monkeypatch)
    gemma.extract(mail(BANYAN), model="gemma4:e4b", cache_dir=tmp_path / "c")
    s = tracereport.summarise(tracereport.emails(spans(traced)))
    assert s["model_calls"] == 2 and s["retries"] == 1 and s["retry_tok_out"] == 280
    assert s["tok_in_per_email"] == 2600 and s["fields_rejected_first"] == 1


def test_assertions_pass_on_a_clean_run(traced, monkeypatch, tmp_path):
    retry_case(monkeypatch)
    gemma.extract(mail(BANYAN), model="gemma4:e4b", cache_dir=tmp_path / "c")
    assert traceassert.check(spans(traced), max_retry_share=1.0) == []


def test_assertions_catch_length_stop_extra_call_and_retry_budget(traced, monkeypatch, tmp_path):
    retry_case(monkeypatch, second_reason="length", fallback=True)
    gemma.extract(mail(BANYAN), model="gemma4:e4b", cache_dir=tmp_path / "c")
    rules = {r for r, _ in traceassert.check(spans(traced), max_retry_share=0.2)}
    assert rules == {"no-length-stop", "no-silent-extra-call", "retry-budget"}


def test_content_is_recorded_only_when_asked(tmp_path, monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.setenv("CUTOFF_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("CUTOFF_RECORD_CONTENT", "1")
    monkeypatch.chdir(tmp_path)
    trace.init("t", "cutoff@test")
    try:
        retry_case(monkeypatch)
        gemma.extract(mail(BANYAN), model="gemma4:e4b", cache_dir=tmp_path / "c")
        chats = [r for r in spans(tmp_path / "runs") if r["attributes"].get("sentry.op") == "gen_ai.chat"]
        msgs = json.loads(chats[-1]["attributes"]["gen_ai.input.messages"])
        assert msgs[-1]["role"] == "user" and "percentage" in msgs[-1]["parts"][0]["content"]
    finally:
        trace._STATE["on"] = False


def test_eval_labels_grade_the_checker(traced, monkeypatch, tmp_path):
    # The label says: no CGPA cutoff, 60% throughout. Attempt 1 says CGPA 6.0 (wrong), grounding
    # rejects it (caught). Attempt 2 moves it to min_percentage 60 (right), grounding accepts.
    e = mail(BANYAN)
    trace.set_labels({e.id: {"is_drive": True, "company": None, "role": None, "min_cgpa": None,
                             "min_percentage": 60.0, "branches": ["All branches"], "batch_years": None,
                             "max_active_backlogs": None, "deadline": None, "eligible": "Y"}})
    try:
        retry_case(monkeypatch)
        gemma.extract(e, model="gemma4:e4b", cache_dir=tmp_path / "c")
        rows = spans(traced)
    finally:
        trace.set_labels({})
    by = {(r["attributes"]["cutoff.attempt"], r["attributes"]["cutoff.field"]): r["attributes"]["cutoff.check_outcome"]
          for r in rows if r["attributes"].get("gen_ai.tool.name") == "verify_field"}
    assert by[(1, "min_cgpa")] == "rejected_wrong"         # code caught the model
    assert by[(1, "min_percentage")] == "accepted_wrong"   # model missed it, nothing to check yet
    assert by[(2, "min_percentage")] == "accepted_right"
    s = tracereport.summarise(tracereport.emails(rows))
    assert s["rejected_wrong"] == 1 and s["rejected_right"] == 0
