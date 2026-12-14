---
title: My agent checks every answer its model gives. Sentry showed me who should check the checker.
published: false
tags: devchallenge, sentrychallenge, ai, python
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).*

My placement agent told me an internship drive was **closed: "deadline passed (22 Oct 10:30)"**. The email had arrived on 23 October. In October, my older prompt had read the same email and put that drive on my "you can apply" list.

10:30 AM on 22 October wasn't a deadline. It was the moment my placement office pressed **Forward**. Gemma had quoted the email's own header as evidence (*"On Thu, Oct 22, 2026 at 10:30 AM BMS PLO wrote:"*), and my agent's rule, that code checks every value the model proposes, let it through. The date really was in the email.

I only saw it because every check is now a span in Sentry, and each span says whether the check was *right*, not just whether it *passed*.

![The 8th check in this trace is the deadline. My code accepted it, and the hand label says it was wrong.](https://raw.githubusercontent.com/samarthkumble/cutoff-traced/main/docs/screenshots/annotated/06-arisinfra-deadline-v4.png)

## What I Built

**Cutoff** reads the placement emails my college sends final-year students (about 50 a week in season) and tells me which drives I can actually apply to. It runs **Gemma 4 E4B through Ollama on my laptop** (Ryzen 5 5500U, 16 GB, no GPU). My inbox never leaves the machine.

Its one rule: **AI proposes, code verifies.** Gemma fills a form (company, role, CGPA cutoff, percentage, branches, batch, backlogs, deadline) and quotes the exact sentence each value came from. Plain Python then checks that the sentence is in the email and the value is in the sentence. A value that fails gets one retry, then becomes UNKNOWN. UNKNOWN can send a drive to "check it yourself", never to "not eligible".

> **Credit:** Cutoff is my earlier project. It won Best Use of Gemma in DEV's Hacktoberfest challenge in October ([post](https://dev.to/samarth_kumble_a91ad88634/i-get-50-placement-emails-a-week-a-local-gemma-now-tells-me-which-4-i-can-apply-to-4l88)). Everything in this entry is new from 14 Dec 2026: the Sentry Agent Tracing layer, the checker-grading attribute, the trace assertions, the v4/v5 prompts, the omission check and the mail-header fix. It lives in a separate repo ([cutoff-traced](https://github.com/samarthkumble/cutoff-traced)), and the October code is untouched.

## Demo

▶ **[91-second demo video](https://github.com/samarthkumble/cutoff-traced/blob/main/docs/cutoff-traced-demo.mp4)**: the forwarding-header trace, the AI Agents dashboards, the checker's report card in Explore, a v5 retry and the final numbers. The narration is a synthetic voice (Piper TTS), reading my script.

To run it yourself you need Ollama and a free Sentry project: `setup.bat`, put your DSN in `.env`, then `demo-trace.bat` traces Cutoff reading 10 synthetic emails. Without either, `python -m cutoff.traceassert recorded/` still checks the recorded synthetic spans.

## Code

[github.com/samarthkumble/cutoff-traced](https://github.com/samarthkumble/cutoff-traced) (MIT). Tracing lives in `cutoff/trace.py` (about 250 lines). `cutoff/tracereport.py` and `cutoff/traceassert.py` read the spans back. `run-all.bat` reproduces every number in this post.

## How I Traced My Agent with Sentry

Sentry auto-instruments OpenAI, Anthropic, LangChain and others, but not Ollama. So every span here is built by hand to Sentry's `gen_ai` conventions with the Python SDK 3.x:

```text
invoke_agent Cutoff                 one email = one agent run = one trace
├─ chat gemma4:e4b                  attempt 1: tokens + Ollama's load / prefill / decode times
├─ execute_tool verify_field  ×8    the deterministic check, one span per field
├─ chat gemma4:e4b                  attempt 2, only if a check failed
└─ execute_tool verify_field  ×8
```

```python
with sentry_sdk.start_span(name=f"chat {model}", attributes={
        "sentry.op": "gen_ai.chat", "gen_ai.provider.name": "ollama",
        "gen_ai.request.model": model, "cutoff.attempt": attempt}) as span:
    resp = ollama_chat(messages)
    span.set_attribute("gen_ai.usage.input_tokens", resp["prompt_eval_count"])
    span.set_attribute("gen_ai.usage.output_tokens", resp["eval_count"])
    span.set_attribute("ollama.eval_duration_ms", resp["eval_duration"] / 1e6)
```

- **Model calls** appear under *Dashboards → AI Agents → Models*, and in each trace's **AI Spans** view.
- **Tool calls:** every `verify_field` span lands in *AI Agents → Tools*. A rejected value is a failed tool call (`error.type` is `Ungrounded` or, from v5, `Omitted`), so the **Tool Errors** widget counts my checker's rejections.
- **Token usage** comes from Ollama's own counters (`prompt_eval_count`, `eval_count`).
- **Cost:** $0, because the model runs on my laptop, so tokens per email are my cost measure.
- **Privacy:** prompts from my real inbox are **never** sent to Sentry (`CUTOFF_RECORD_CONTENT=0`). Only synthetic emails are sent with their text.

### The one attribute that matters: `cutoff.check_outcome`

My 50 test emails are hand-labelled, so on eval runs every `verify_field` span also gets the label's verdict. That gives four outcomes:

| | model was right | model was wrong |
|---|---|---|
| **check accepted** | `accepted_right` | `accepted_wrong` ← the dangerous one |
| **check rejected** | `rejected_right` ← a wasted retry | `rejected_wrong` ← the check earned its keep |

"Every value verified" is a claim. Grouping `verify_field` by `cutoff.check_outcome` and `release` in Sentry Explore turns it into a number.

## What the Traces Showed

All numbers below come from the spans of three traced runs over the same 50 real emails on 14 December. `cutoff/tracereport.py` rebuilds the table from a local copy of every span sent to Sentry. One honest gap: Sentry holds 48 of the 50 v3 runs, because the two that were in flight when I closed my laptop lid never arrived. The local copy has all 50, and those two are also left out of the latency figures. Tokens don't depend on how busy my laptop was; seconds do (Gemma decoded at 8.0–8.9 tokens/s across the runs), so read latency as ±10%.

### Act 1: where 48 seconds go (v3, the October prompt)

- **71% of the time is Gemma writing the answer** (decode at ~8 tokens/s on CPU). Prefill is 24%, model load 1%.
- **A suspect cleared.** I assumed my 800-token system prompt was re-read for every email. It isn't: the first email's prefill took **29.3 s**, later ones a median **8.1 s**, so Ollama's prefix cache works.
- **The real waste: writing nothing.** v3 makes Gemma fill all 8 fields every time, so a result notice that isn't a hiring drive still costs a median **185 output tokens** of `{"value": null, "evidence": null}`. That's about 20 seconds per email, for 17 of my 50 emails.
- **The checker's report card** (first attempt, 256 field checks on the 32 real drives): it **caught 4** wrong values, all batch years ("January 2027 start" is not a graduation year), **let 2 wrong values through**, and **never rejected a right one**.

### Act 2: the fix that broke something (v4, "list only what the email states")

The v4 schema lets Gemma return only the fields it finds. Non-drives fell from **185 to 26** output tokens, every email from **308 to 192 (−38%)**, and the median email from **48 s to 24 s**.

Missed drives and the "check it yourself" count didn't move. But the checker's report card got worse: **wrong values let through went from 2 to 9.** Grouping `verify_field` by `cutoff.check_outcome` showed exactly which ones:

![verify_field spans grouped by release and check outcome in Sentry Explore](https://raw.githubusercontent.com/samarthkumble/cutoff-traced/main/docs/screenshots/annotated/05-check-outcome.png)
*Sentry counts every attempt and is missing the two runs lost when I closed the lid, so its numbers are a little different from the first-attempt counts in my table.*

1. **The forwarding-header deadline** from the top of this post. The evidence was real, the date was in it, so the check passed (`accepted_wrong`).
2. **Omissions.** "Only list what you find" made it easy to *not* list. Gemba Concepts' branch list (Production, Industrial, Mechanical) vanished, so a drive I can't apply to became **ELIGIBLE**: v4's one false alarm. My checker verifies what the model *says*. It had never been asked to notice what the model *doesn't* say.
3. **The word "null".** The v4 schema has no null type, so once Gemma wrote the *string* `"null"` as a value. The check rejected it (a failed `verify_field` span: `"null" does not appear in the email`), and that bought a retry for nothing.

### Act 3: v5, checking the checker

- **Mail headers are never deadlines.** Grounding now rejects evidence like `On … wrote:`, `Sent:` or `Forwarded message`.
- **An omission check.** If an email clearly mentions branches, CGPA, batch, backlogs or a percentage and Gemma left that field out, the code flags it (`error.type = Omitted`), names it in the retry, and if the retry still gives nothing, the field is UNKNOWN, so the drive goes to "check it yourself" instead of "eligible". I checked the patterns against my 32 labelled drives before running it: they cover every stated branch list and wrongly flag 2 emails.
- **`"null"` means not stated**, in code, before the check runs.
- Non-drives may still name their company and role (v4 had dropped EY's).

![A v5 trace: the omission check flags branches, the grounding check rejects a start date as a batch, and Gemma retries](https://raw.githubusercontent.com/samarthkumble/cutoff-traced/main/docs/screenshots/annotated/04-trace-retry-v5.png)

| 50 real emails, Gemma 4 E4B on CPU | v3 (October) | v4 (sparse) | v5 (sparse + checks) |
|---|---|---|---|
| Output tokens per email | 308 | 192 | **216** (−30% vs v3) |
| Median / p95 seconds per email | 48 / 104 | 24 / 93 | **27 / 86** |
| Retries (output tokens spent on them) | 5 (1,471) | 4 (1,184) | 9 (2,237) |
| Missed drives / false alarms | 1 / 0 | 1 / **1** | **1 / 0** |
| Drives sent to "check it yourself" | 10 | 10 | **14** |
| Checker, attempt 1: caught / let through / wrongly rejected | 4 / 2 / 0 | 4 / 9 / 0 | 4 / 6 / 3 |
| Cost | $0 (local) | $0 | $0 |

**v5 is not strictly better than v3, and I'm not going to pretend it is.** It uses 30% fewer output tokens and is nearly twice as fast at the median (48 s to 27 s), with the same one miss (an EY email that Gemma calls "not a drive", which I still think is arguable) and no false alarms. It pays for that with **4 more drives I have to open myself**, and with more retries, because the omission check sometimes asks about a field the email only mentions in passing (3 wrongly rejected values). For me that's the right trade: opening an email costs a minute, and skipping a drive I could have applied to costs a job.

**Trace assertions.** `python -m cutoff.traceassert runs/` fails the build if a model call hits its context or output limit, makes a silent extra call or errors, or if more than 20% of emails need a retry. All three runs pass.

**The rule I'm keeping:** *if code checks the model, something has to check the code.* In Cutoff, that's one span attribute.

## Traces and Screenshots

The trace, Explore and conversation screenshots sit where the story needs them above. These are the three AI Agents dashboards, filtered to my real-inbox runs:

![AI Agents Overview: agent runs, duration, model calls, tokens and tool calls for v3, v4 and v5](https://raw.githubusercontent.com/samarthkumble/cutoff-traced/main/docs/screenshots/annotated/01-ai-agents-overview.png)

![AI Agents Model Details: gemma4:e4b, 220K input and 35K output tokens. No cost, because Sentry has no price for a local model](https://raw.githubusercontent.com/samarthkumble/cutoff-traced/main/docs/screenshots/annotated/02-model-details.png)

![AI Agents Tool Details: verify_field, with every refused value counted as a tool error](https://raw.githubusercontent.com/samarthkumble/cutoff-traced/main/docs/screenshots/annotated/03-tool-details.png)

## Bonus

- **Conversations:** each email is one conversation (`run:email`). Prompts are recorded only for synthetic emails, so I wrote three **synthetic copies of the real failures**: a forwarded drive whose only date is the header, a "January 2027 start" internship, and a branch list that never says "branch". All three versions answered all three correctly, first time. My clean copies of the failures didn't fail. The real emails are messier: forwarded three times, line-wrapped, half in bold. That's why I evaluate on my own inbox, and why its prompts never leave the laptop.

- **Broken tool calls:** every rejected value is a failed `verify_field` tool call. In v5 they split into `Ungrounded` (8) and `Omitted` (8), so the Tools view tells the two kinds of failure apart.
- **Wasted tokens:** v3 spent a median 185 output tokens per non-drive email writing empty fields. v4 cut that to 26. v5 spends 72, because it asks non-drives for company and role. Retries are the other waste: a v3 retry rewrites all 8 fields to fix one, and v4/v5 retries ask only for the rejected fields.

![Conversations: one synthetic email, from the system prompt to Gemma's quoted evidence](https://raw.githubusercontent.com/samarthkumble/cutoff-traced/main/docs/screenshots/annotated/07-conversation.png)
