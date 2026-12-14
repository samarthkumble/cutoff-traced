"""v4: Gemma lists only the fields an email states. Same grounding, same retry, same rules."""
import json

from cutoff import gemma
from cutoff.rules import CHECK, decide
from tests.test_core import BANYAN, ME, mail


def sparse(found, drive=True):
    return {"message": {"content": json.dumps({"is_placement_drive": drive, "roles_with_different_criteria": False,
                                               "found": [{"field": f, "value": v, "evidence": e} for f, v, e in found]})},
            "eval_count": 60, "prompt_eval_count": 900}


def v4(monkeypatch):
    monkeypatch.setattr(gemma, "SPARSE", True)
    monkeypatch.setattr(gemma, "PROMPT_VERSION", "v4")


def test_densify_fills_unstated_fields_with_nothing():
    d = gemma._densify({"is_placement_drive": True, "roles_with_different_criteria": False,
                        "found": [{"field": "min_cgpa", "value": 7, "evidence": "CGPA 7"},
                                  {"field": "min_cgpa", "value": 9, "evidence": "later, ignored"},
                                  {"field": "salary", "value": 1, "evidence": "not a field"}]})
    assert d["min_cgpa"] == {"value": 7, "evidence": "CGPA 7"} and "salary" not in d and "role" not in d


def test_v4_retry_fixes_percentage_trap_and_asks_only_for_rejected_fields(tmp_path, monkeypatch):
    v4(monkeypatch)
    pct = "Candidates must have 60% throughout in 10th, 12th and B.E."
    first = sparse([("min_cgpa", 6.0, pct), ("branches", ["All branches"], "All branches are eligible."),
                    ("batch_years", [2027], "Open to the 2027 batch.")])
    second = sparse([("min_percentage", 60, pct)])  # the retry names only what it fixes
    calls = []

    def fake_chat(messages, model, think):
        calls.append(messages)
        return [first, second][len(calls) - 1]

    monkeypatch.setattr(gemma, "_chat", fake_chat)
    x = gemma.extract(mail(BANYAN), model="fake", cache_dir=tmp_path)
    assert calls[0][0]["content"] == gemma.SYSTEM_PROMPT_V4
    assert "ONLY the fields listed above" in calls[1][-1]["content"]
    assert x.meta["rejected_first"] == ["min_cgpa"] and x.meta["attempts"] == 2
    assert x.get("min_cgpa").value is None and not x.get("min_cgpa").unknown
    assert x.get("min_percentage").value == 60.0
    assert x.get("branches").value == ["All branches"] and x.get("batch_years").value == [2027]  # kept from attempt 1
    assert decide(x, ME).verdict == CHECK


def test_v4_non_drive_costs_almost_nothing(tmp_path, monkeypatch):
    v4(monkeypatch)
    monkeypatch.setattr(gemma, "_chat", lambda m, model, think: sparse([], drive=False))
    x = gemma.extract(mail("Results of the TCS drive are out."), model="fake", cache_dir=tmp_path)
    assert x.is_placement_drive is False and all(f.value is None for f in x.fields.values())


def test_v3_and_v4_never_share_a_cache_entry(tmp_path, monkeypatch):
    e = mail(BANYAN)
    a = gemma._cache_path(tmp_path, "m", e)
    v4(monkeypatch)
    assert gemma._cache_path(tmp_path, "m", e) != a


def test_v4_word_null_is_not_a_value():
    d = gemma._densify({"is_placement_drive": True, "roles_with_different_criteria": False,
                        "found": [{"field": "role", "value": "null", "evidence": "null"},
                                  {"field": "branches", "value": ["N/A"], "evidence": "null"},
                                  {"field": "min_cgpa", "value": 7.5, "evidence": "CGPA 7.5"}]})
    assert "role" not in d and "branches" not in d and d["min_cgpa"]["value"] == 7.5


def test_forwarding_header_is_never_a_deadline():
    from cutoff.grounding import ground
    from cutoff.schema import Extraction, Field
    body = ("---------- Forwarded message ---------\n"
            "On Thu, Oct 22, 2026 at 10:30 AM BMS PLO <plo@example.edu> wrote:\n"
            "ARIS is hiring winter interns. Apply on Superset.")
    x = Extraction(email_id="t")
    x.fields["deadline"] = Field("2026-10-22T10:30", "On Thu, Oct 22, 2026 at 10:30 AM BMS PLO <plo@example.edu> wrote:")
    assert ground(x, mail(body)) == ["deadline"]
    assert "sent or forwarded" in x.get("deadline").reason


def test_v5_differs_from_v4_only_for_non_drives(tmp_path, monkeypatch):
    monkeypatch.setattr(gemma, "SPARSE", True)
    monkeypatch.setattr(gemma, "PROMPT_VERSION", "v5")
    seen = []
    monkeypatch.setattr(gemma, "_chat", lambda m, model, think: seen.append(m) or sparse([], drive=False))
    gemma.extract(mail("EY: please confirm a schedule."), model="fake", cache_dir=tmp_path)
    sys5 = seen[0][0]["content"]
    assert sys5 == gemma.SYSTEM_PROMPT_V5 and "list only company and role" in sys5
    assert sys5.replace("list only company and role, if the email states them", "") == \
        gemma.SYSTEM_PROMPT_V4.replace('"found" is an empty list', "")


R09 = ("Please find below the details of the opportunity:\n"
       "- Qualification: B.Tech in Production, Industrial, or Mechanical Engineering (Batch 2027)\n"
       "- Role: Graduate Engineering Trainee")


def test_v5_coverage_catches_a_dropped_branch_list(tmp_path, monkeypatch):
    monkeypatch.setattr(gemma, "SPARSE", True)
    monkeypatch.setattr(gemma, "PROMPT_VERSION", "v5")
    monkeypatch.setattr(gemma, "COVERAGE_CHECK", True)
    calls = []
    first = sparse([("role", "Graduate Engineering Trainee", "- Role: Graduate Engineering Trainee")])  # no branches
    second = sparse([])  # the retry still gives nothing
    monkeypatch.setattr(gemma, "_chat", lambda m, model, think: calls.append(m) or [first, second][len(calls) - 1])
    x = gemma.extract(mail(R09), model="fake", cache_dir=tmp_path)
    assert "branches" in x.meta["rejected_first"]
    assert "talks about it" in calls[1][-1]["content"]
    assert x.get("branches").unknown                      # UNKNOWN, not "no restriction"
    assert decide(x, ME).verdict == CHECK                # was ELIGIBLE (a false alarm) in v4


def test_v4_has_no_coverage_check(tmp_path, monkeypatch):
    v4(monkeypatch)
    monkeypatch.setattr(gemma, "COVERAGE_CHECK", False)
    monkeypatch.setattr(gemma, "_chat", lambda m, model, think: sparse(
        [("role", "Graduate Engineering Trainee", "- Role: Graduate Engineering Trainee")]))
    x = gemma.extract(mail(R09), model="fake", cache_dir=tmp_path)
    assert x.meta["attempts"] == 1 and x.get("branches").value is None and not x.get("branches").unknown
