# Sentry Agent Tracing — what the traces showed, and what we fixed

This document is the evidence behind our **DEV × Sentry Agent Tracing Challenge** entry
([`#sentrychallenge`](https://dev.to/tag/sentrychallenge)). Everything in it was measured by running
the Repeat Never Twice benchmark twice — once before the fix (`before-fix`) and once after
(`after-fix`) — with every agent call, tool call and token count shipped to Sentry.

- **Sentry org / project:** `dodamy-studio` / `repeat-never-twice` (Developer free plan)
- **DSN (public ingest key, safe for clients):**
  `https://6509428d84f60b54c99d0837fbc4b3fa@o4512621493944320.ingest.us.sentry.io/4512621536411648`
- **Environments:** `before-fix` and `after-fix` (one benchmark run each)
- **Screenshots:** [`evidence/sentry/`](../evidence/sentry/)
- **Raw benchmark results:** [`results/sentry-before-fix.json`](../results/sentry-before-fix.json),
  [`results/sentry-after-fix.json`](../results/sentry-after-fix.json)

## 1. How the agent is instrumented

The agent is the three-agent support pipeline in `src/rnt/pipeline.py`
(triage → Meko `context_search` → specialist → QA). It runs a deterministic scripted model
(`rnt-deterministic-v1`) so the benchmark is reproducible for $0; the token counts come from the
same proxy tokenizer the benchmark reports (`rnt.tokens.estimate_tokens`).

Tracing is **manual OpenTelemetry GenAI instrumentation** in [`src/rnt/tracing.py`](../src/rnt/tracing.py)
(Sentry SDK 3.x, no auto-instrumented AI library), enabled only when `SENTRY_DSN` is set:

```
invoke_agent Repeat Never Twice        sentry.op = gen_ai.invoke_agent   (root, one per ticket run)
├── chat rnt-deterministic-v1          gen_ai.chat       gen_ai.agent.name = triage
├── execute_tool context_search        gen_ai.execute_tool
├── chat rnt-deterministic-v1          gen_ai.chat       gen_ai.agent.name = specialist
└── chat rnt-deterministic-v1          gen_ai.chat       gen_ai.agent.name = qa
```

| Span | `sentry.op` | Key attributes |
| --- | --- | --- |
| `invoke_agent Repeat Never Twice` | `gen_ai.invoke_agent` | `gen_ai.agent.name`, `gen_ai.input.messages`, `gen_ai.output.messages`, `rnt.arm`, `rnt.ticket_id`, `rnt.outcome`, `gen_ai.conversation.id` |
| `chat rnt-deterministic-v1` | `gen_ai.chat` | `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.provider.name`, `gen_ai.agent.name`, `gen_ai.system_instructions`, `gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.total_tokens`, `rnt.step` |
| `execute_tool context_search` | `gen_ai.execute_tool` | `gen_ai.tool.name`, `gen_ai.tool.description`, `gen_ai.tool.call.arguments`, `gen_ai.tool.call.result`, `rnt.cache_hit` |
| `execute_tool local_archive_scan` | `gen_ai.execute_tool` | same, for the no-memory baseline's archive scan |

Each ticket run gets a fresh trace (`sentry_sdk.new_trace()`) and a conversation id
`rnt-<run>-<arm>-<ticket>` so Explore → Agents → **Conversations** replays the turns
(triage → search → specialist → QA) as one chat.

**Reproduce a traced run (free):**

```shell
export MEKO_API_KEY=...           # your Meko key
export SENTRY_DSN=https://6509428d84f60b54c99d0837fbc4b3fa@o4512621493944320.ingest.us.sentry.io/4512621536411648
export RNT_TRACE_RUN=after-fix    # becomes the Sentry environment + rnt.run attribute
python -m rnt.cli benchmark --live --no-push
```

Without `SENTRY_DSN` every helper in `tracing.py` is a no-op, so `pytest -q` (29 tests) never
touches the network.

## 2. What the traces showed (before-fix)

Sentry's AI Agents Overview for environment `before-fix`:
**60 agent runs · 186 LLM calls · 599,966 tokens · 60 tool calls · $0 estimated cost** (the scripted
model is not a paid one, so Sentry's cost widget is zero; latency is real).

Two problems stood out from the traces:

### Finding A — wasted tokens: 2 irrelevant resolution cards in every specialist prompt

Trace `1e7c99f4f3ae4bcaba4a369b38f510f3` (`rnt-before-fix-with_memory-T-029`):
the specialist `gen_ai.chat` span reported **1,142 input tokens** (+171 out = 1,313), while the
same ticket's triage prompt was only 164 tokens. Opening the span's input in Sentry showed why: `context_from_search()` kept the
**closest 3** KB chunks no matter how far apart they were, so the context block carried
`KB RESULT 1` (the right card, distance 0.301) plus `KB RESULT 2` and `3` (two unrelated resolution
cards at 0.363 and 0.373 — ~600 tokens of noise).

Across the 12 repeat tickets: specialist input averaged **1,096 tokens** (13,150 total) and
`with_memory` averaged **2,049 total tokens/ticket**.

### Finding B — a pointless retry loop: ESCALATE re-ran the specialist with the same prompt

Trace `b137b17ca70d4e43885ea490dc6c2dfa` (`rnt-before-fix-baseline-4k-T-029`) showed **five**
`gen_ai.chat` spans where a run should have three: the QA agent returned `ESCALATE` ("no approved
resolution card matched"), and `run_baseline()` still re-ran the specialist and QA with the
identical context — **3.9K + 292 tokens again for the same ESCALATE**. This hit 3 of the 12
`baseline-4k` runs (T-029, T-030, T-031):

- `specialist-rework`: 3 calls · **11,890 in + 276 out = 12,166 tokens**
- `qa-recheck`: 3 calls · 768 in + 84 out = 852 tokens
- **13,018 wasted tokens** on 6 extra LLM calls (avg LLM calls per `baseline-4k` run: 3.5)
- outcome unchanged (all three still escalated)

## 3. What we changed

| Fix | File | Change |
| --- | --- | --- |
| A | `src/rnt/pipeline.py` — `context_from_search()` | Keep the best KB hit **and only near-ties** — neighbours whose distance is within `1.10×` of the best (`KB_DISTANCE_MARGIN`) — capped at 3. On 11 of 12 repeat tickets that keeps a single card; only T-035 is a genuine near-tie (0.328 vs 0.334, ratio 1.017) so it keeps two. |
| B | `src/rnt/pipeline.py` — `run_baseline()` | Retry only on `REWORK` (a card was cited, a KEY_POINT was missing). `ESCALATE` means no approved card was in the prompt at all, so a second pass with the identical context cannot change the answer. |

Both are covered by new/updated tests (`tests/test_models_pipeline.py`, 29 tests pass).

## 4. Before / after (Sentry spans = benchmark JSON, same numbers)

| Metric | before-fix | after-fix | Change |
| --- | ---: | ---: | ---: |
| LLM calls (all 60 runs) | 186 | 180 | −6 |
| Tokens used (Sentry "Tokens Used") | 599,966 | 579,832 | −20,134 (−3.4%) |
| Tool calls | 60 | 60 | — |
| `with_memory` tokens / repeat ticket | 2,049 | **1,456** | **−28.9%** |
| `with_memory` avg input tokens | 1,850 | 1,257 | −32.1% |
| specialist input tokens / ticket (avg) | 1,096 | 515 | −53.0% |
| `with_memory` accuracy (12 tickets) | 100% | **100%** | — |
| `baseline-4k` LLM calls / run | 3.5 | 3.0 | −0.5 |
| `baseline-4k` tokens / run | 10,050 | 8,965 | −10.8% |
| `specialist-rework` + `qa-recheck` calls | 6 | **0** | −6 |
| Tokens vs no-memory 8k baseline (16,635) | −87.7% | **−91.2%** | |
| Tokens vs no-memory 32k baseline (20,468) | −90.0% | **−92.9%** | |

Unchanged arms: `baseline-8k` 199,618 tokens, `baseline-32k` 245,613, `first_time` 9,550
(0% autonomous, 100% after human approval).

**After-fix traces:**

- `with_memory` T-029 → trace `7ca5ec4f786549c0a45b1e580ba4e0e8`: specialist span is now
  **560 in + 171 out = 731 tokens**, context block contains only `KB RESULT 1`.
- `baseline-4k` T-029 → trace `97bb23536297442f87319c5da92da996`: 5 spans instead of 7, three chat
  spans, no rework pair.

**Latency / cost:** wall-clock per `with_memory` ticket is ~1.55 s (before 1.57 s) — about 1.5 s of
that is the real Meko `context_search` round-trip (the `execute_tool` span and its HTTP child);
the three scripted-model `gen_ai.chat` spans take <2 ms together. Sentry's Estimated Cost widget
shows $0 for `rnt-deterministic-v1` because no paid model was called; the trace still records the
tokens Sentry would price for a real model.

## 5. Screenshots (in `evidence/sentry/`)

1. `01-before-ai-agents-overview.png` — Sentry → Dashboards → AI Agents Overview, env `before-fix`:
   186 LLM calls · 599,966 tokens · 60 tool calls.
2. `02-before-with-memory-T029-timeline.png` — trace `1e7c99f4…`, Agent Activity timeline:
   chat 187 → context_search 1.62 s → chat 1.3K → chat 711.
3. `03-before-with-memory-T029-specialist-input.png` — the specialist span: 1.1K in + 171 out,
   input showing `KB RESULT 1`, `KB RESULT 2`, `KB RESULT 3` (two unrelated cards).
4. `04-before-baseline-4k-T029-rework-loop.png` — trace `b137b17c…`: five chat spans, the last
   two are the identical-context rework pair (3.9K + 292).
5. `05-before-conversations.png` — Explore → Agents → Conversations (60 conversations).
6. `06-after-ai-agents-overview.png` — same dashboard, env `after-fix`: 180 LLM calls · 579,832 tokens.
7. `07-after-with-memory-T029-specialist-input.png` — trace `7ca5ec4f…`: specialist 560 in + 171 out,
   context shows only `KB RESULT 1`.
8. `08-after-baseline-4k-T029-no-rework.png` — trace `97bb2353…`: 5 spans, three chats, no rework.

## 6. Trace IDs

| Run | Trace ID |
| --- | --- |
| before-fix, with_memory T-029 | `1e7c99f4f3ae4bcaba4a369b38f510f3` |
| before-fix, baseline-4k T-029 | `b137b17ca70d4e43885ea490dc6c2dfa` |
| after-fix, with_memory T-029 | `7ca5ec4f786549c0a45b1e580ba4e0e8` |
| after-fix, baseline-4k T-029 | `97bb23536297442f87319c5da92da996` |

Conversation IDs: `rnt-before-fix-with_memory-T-029`, `rnt-after-fix-with_memory-T-029`, etc.
All data is synthetic (see `data/tickets_ko.json`); no personal data is sent to Sentry.
