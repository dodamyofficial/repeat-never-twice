---
title: Sentry Agent Tracing showed me two wasted cards and a pointless retry loop in my three-agent support pipeline
published: false
tags: devchallenge, sentrychallenge, ai, python
cover_image: https://raw.githubusercontent.com/dodamyofficial/repeat-never-twice/main/evidence/sentry/cover-1000x420.png
ai_disclosure_level: some_ai
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02)*

## What I Built

**Repeat Never Twice** is a three-agent customer-support pipeline for a fictional Korean shop (Midori Studio). The idea: when one agent fixes a ticket, every agent should know it the next day — but only if a human approved the fix.

- **Triage** classifies the Korean ticket and names a root cause.
- **Specialist** answers only from an approved resolution card, after a single Meko `context_search` returns the closest cards from shared memory.
- **QA** checks that every key point of the cited card is in the draft before it is sent. A human support lead approves new fixes before they become shared memory (`memory_add` → `memory_promote`).

There are 12 recurring root causes. The 12 repeat tickets run through the with-memory arm and three no-memory baselines (the whole ticket archive stuffed into the prompt at 4k / 8k / 32k windows); the first-time arm runs the 12 seed tickets on a day-0 datapack that holds only the policy handbook. Every arm uses the same three agents; only the context differs.

Stack: Python 3.12, Meko MCP for memory, Sentry Python SDK 3.1 with **manual** OpenTelemetry GenAI spans (`src/rnt/tracing.py`). The agents run on a deterministic scripted model (`rnt-deterministic-v1`) so the benchmark re-runs for $0 — it receives the exact prompt an LLM would get (system instruction + context + ticket), and a transparent proxy tokenizer counts tokens over that exact prompt and completion.

## Demo

- **Live dashboard** (read-only, static): https://repeat-never-twice.dodamy-official.workers.dev
- **2:29 walkthrough video**: https://youtu.be/bGXWPyDnZrE
- **Test it yourself** (no login needed). Clone the repo, then:

```shell
pip install -r requirements.txt
pytest -q        # 29 tests, offline, no network

export MEKO_API_KEY=...   # any Meko datapack you point it at (free tier)
export SENTRY_DSN=https://6509428d84f60b54c99d0837fbc4b3fa@o4512621493944320.ingest.us.sentry.io/4512621536411648
export RNT_TRACE_RUN=my-run
python -m rnt.cli benchmark --live --no-push
```

The DSN is a write-only ingest key for the Sentry project `dodamy-studio/repeat-never-twice`; running the benchmark ships real traces that show up under environment `my-run`. Without `SENTRY_DSN`, every tracing helper is a no-op.

## Code

- Repository (MIT): https://github.com/dodamyofficial/repeat-never-twice
- Tracing: [`src/rnt/tracing.py`](https://github.com/dodamyofficial/repeat-never-twice/blob/main/src/rnt/tracing.py)
- Pipeline + fixes: [`src/rnt/pipeline.py`](https://github.com/dodamyofficial/repeat-never-twice/blob/main/src/rnt/pipeline.py)
- Full write-up, trace IDs and screenshots: [`docs/SENTRY_TRACING.md`](https://github.com/dodamyofficial/repeat-never-twice/blob/main/docs/SENTRY_TRACING.md)

The tracing commit is [936c6bf](https://github.com/dodamyofficial/repeat-never-twice/commit/936c6bf), the two trace-driven fixes are in [548ba22](https://github.com/dodamyofficial/repeat-never-twice/commit/548ba22).

## How I Traced My Agent with Sentry

The pipeline doesn't call an AI SDK, so there was nothing for Sentry to auto-instrument. I used the Python SDK 3.1 with manual instrumentation; `tracing.py` emits three kinds of spans following the GenAI conventions:

```
invoke_agent Repeat Never Twice        sentry.op = gen_ai.invoke_agent   (one per ticket run)
├── chat rnt-deterministic-v1          gen_ai.chat       gen_ai.agent.name = triage
├── execute_tool context_search        gen_ai.execute_tool
├── chat rnt-deterministic-v1          gen_ai.chat       gen_ai.agent.name = specialist
└── chat rnt-deterministic-v1          gen_ai.chat       gen_ai.agent.name = qa
```

On every `gen_ai.chat` span I set `gen_ai.agent.name`, `gen_ai.system_instructions`, OTEL-shaped `gen_ai.input.messages` / `gen_ai.output.messages`, `gen_ai.request.model` / `gen_ai.response.model`, and `gen_ai.usage.input_tokens` / `output_tokens` / `total_tokens`. The `context_search` tool span records its arguments, result and a `rnt.cache_hit` flag. Each ticket run gets its own trace (`sentry_sdk.new_trace()`) and a conversation id (`rnt-<run>-<arm>-<ticket>`), so Explore → Agents → Conversations replays the triage → search → specialist → QA turn as one chat, titled from the first user message.

That is what the AI Agents dashboards read: LLM Calls by Model, Tokens Used, Tool Calls, Estimated Cost, plus the Agent Activity timeline (AI Spans) on every trace.

## What the Traces Showed

I ran the benchmark twice with tracing on (environments `before-fix` and `after-fix`), 60 ticket runs per environment.

| Sentry AI Agents Overview | before-fix | after-fix |
| --- | ---: | ---: |
| Agent runs | 60 | 60 |
| LLM calls | 186 | 180 |
| Tokens used | 599,966 | 579,832 |
| Tool calls | 60 | 60 |

### How the agent performs (latency, tokens, cost)

Wall-clock per with-memory ticket is **~1.55 s**, and the trace shows where it goes: the `execute_tool context_search` span takes ~1.5 s (a real Meko round-trip, with its HTTP child), while the three `gen_ai.chat` spans together finish in under 1 ms. The scripted model is fast by design; retrieval is the latency. The no-memory baselines finish in 5–10 ms because they only scan a local archive.

Token usage is where the arms differ: a with-memory ticket was **2,049 tokens** on average (1,850 in + 199 out) before the fix. The three baselines were 16,635 (8k window), 20,468 (32k) and 10,050 (4k, overflow).

Cost: Sentry's Estimated Cost widget reads **$0**, which is honest — `rnt-deterministic-v1` calls no paid model. Sentry still records the token counts on every span, so the same spans would be priced automatically if the model name were a hosted one.

### What went wrong

**1. Two irrelevant resolution cards rode along in every specialist prompt.**

Open the `gen_ai.chat` span for the specialist in trace `1e7c99f4f3ae4bcaba4a369b38f510f3` (with-memory, T-029): **1,142 input tokens + 171 output = 1,313** for a ticket whose first prompt is only 164 tokens. The Input tab in Sentry shows the reason: the context block contains `KB RESULT 1` (the right card, distance 0.301) and then `KB RESULT 2` and `KB RESULT 3` at 0.363 and 0.373, cards for two other root causes.

The cause was one line: `context_from_search()` sorted Meko's KB hits by distance and always kept the **closest 3**. Across the 12 repeat tickets that meant an average **1,096 specialist input tokens** (13,150 total) instead of 515.

**2. On ESCALATE, the baseline re-ran the specialist with the identical prompt.**

Trace `b137b17ca70d4e43885ea490dc6c2dfa` (baseline-4k, T-029) has **five** `gen_ai.chat` spans where every other baseline run has three. QA returned `ESCALATE` ("no approved resolution card matched") and `run_baseline()` still re-ran specialist and QA with the exact same overflowing context: 3.9K + 292 tokens again, for the same ESCALATE. The timeline makes the duplicate pair obvious: two 3.9K chat spans back to back.

It hit 3 of the 12 baseline-4k runs (T-029, T-030, T-031):

- `specialist-rework`: 3 calls, 11,890 in + 276 out = **12,166 tokens**
- `qa-recheck`: 3 calls, 768 in + 84 out = 852 tokens
- **13,018 wasted tokens** on 6 LLM calls that could not change the answer (avg LLM calls per baseline-4k run: 3.5 instead of 3.0)

### How I fixed it

| Fix | Where | What changed |
| --- | --- | --- |
| A | `context_from_search()` | Keep the best KB hit **and only near-ties**: neighbours within `1.10×` of the best distance (`KB_DISTANCE_MARGIN`), still capped at 3. On 11 of 12 repeat tickets that keeps a single card; T-035 is a genuine near-tie (0.328 vs 0.334) and keeps two. |
| B | `run_baseline()` | Retry only on `REWORK` (a card was cited, a KEY_POINT was missing). `ESCALATE` means no card was in the prompt at all, so a retry with the identical context cannot change the outcome. |

Then I re-ran the same 12 tickets per arm with tracing on (`after-fix`):

| Metric (Sentry spans = benchmark JSON) | before-fix | after-fix | Change |
| --- | ---: | ---: | ---: |
| `with_memory` tokens / repeat ticket | 2,049 | **1,456** | −28.9% |
| `with_memory` avg input tokens | 1,850 | 1,257 | −32.1% |
| specialist input tokens / ticket (avg) | 1,096 | 515 | −53.0% |
| `with_memory` accuracy (12 tickets) | 100% | **100%** | — |
| `baseline-4k` LLM calls / run | 3.5 | 3.0 | −0.5 |
| `baseline-4k` tokens / run | 10,050 | 8,965 | −10.8% |
| `specialist-rework` + `qa-recheck` calls | 6 | **0** | −6 |
| vs 8k baseline (16,635 tokens) | −87.7% | **−91.2%** | |
| vs 32k baseline (20,468 tokens) | −90.0% | **−92.9%** | |

Unchanged arms: baseline-8k 199,618 tokens, baseline-32k 245,613, first-time 9,550 (0% autonomous before human approval). All 29 tests pass, including new tests for the distance filter and the ESCALATE rule.

## Traces and Screenshots

**Before: AI Agents Overview (`before-fix`)**: 186 LLM calls · 599,966 tokens · 60 tool calls.

![Before: AI Agents Overview dashboard, environment before-fix](https://raw.githubusercontent.com/dodamyofficial/repeat-never-twice/main/evidence/sentry/01-before-ai-agents-overview.png)

**Before: specialist span, with-memory T-029** (trace `1e7c99f4…`): 1.1K in + 171 out; the input shows `KB RESULT 1`, `2` and `3` — two cards for other root causes.

![Before: specialist chat span with three KB results in the context block](https://raw.githubusercontent.com/dodamyofficial/repeat-never-twice/main/evidence/sentry/03-before-with-memory-T029-specialist-input.png)

**Before: baseline-4k T-029** (trace `b137b17c…`): five chat spans; the last two are the same-context rework pair (3.9K + 292).

![Before: baseline-4k trace with a duplicate specialist call and QA recheck](https://raw.githubusercontent.com/dodamyofficial/repeat-never-twice/main/evidence/sentry/04-before-baseline-4k-T029-rework-loop.png)

**After: AI Agents Overview (`after-fix`)**: 180 LLM calls · 579,832 tokens.

![After: AI Agents Overview dashboard, environment after-fix](https://raw.githubusercontent.com/dodamyofficial/repeat-never-twice/main/evidence/sentry/06-after-ai-agents-overview.png)

**After: specialist span, with-memory T-029** (trace `7ca5ec4f…`): 560 in + 171 out = 731 total, and only `KB RESULT 1` is left in the input.

![After: specialist chat span with a single KB result](https://raw.githubusercontent.com/dodamyofficial/repeat-never-twice/main/evidence/sentry/07-after-with-memory-T029-specialist-input.png)

**After: baseline-4k T-029** (trace `97bb2353…`): 5 spans, three chats, no rework.

![After: baseline-4k trace without the rework pair](https://raw.githubusercontent.com/dodamyofficial/repeat-never-twice/main/evidence/sentry/08-after-baseline-4k-T029-no-rework.png)

More screenshots (Agent Activity timeline, Conversations list) are in [`evidence/sentry/`](https://github.com/dodamyofficial/repeat-never-twice/tree/main/evidence/sentry), and the full numbers are in `results/sentry-before-fix.json` / `results/sentry-after-fix.json`.

## Bonus

Both findings are "wasted tokens" cases found by reading spans rather than aggregate metrics:

- **19,774 input tokens + 360 output tokens** removed across the 60-run benchmark (599,966 → 579,832). The single biggest chunk was the 3-run ESCALATE loop: 13,018 tokens for an answer QA had already marked as a dead end.
- The rest came from the context filter: **−53% specialist input tokens** on the with-memory arm with no accuracy change (12/12 solved before and after). The span-level input view is what made it visible: the aggregate dashboard said "186 LLM calls, 600K tokens" and looked fine; the specialist span said 1,142 tokens for a 164-token ticket.
- One more thing I added because of the traces: a `rnt.cache_hit` attribute on the `context_search` span, so the quota-protecting cache and live Meko calls are distinguishable in the trace (the tool span is ~1.5 s when live, ~0.02 ms when served from cache).
