# Architecture — Repeat Never Twice

## 1. One datapack, three agents, one gate

```
                          ┌──────────────────────────────────────────────┐
     Korean ticket ──────▶│ TRIAGE  (category, root cause, priority)     │
                          └───────────────┬──────────────────────────────┘
                                          │ query = title + body + category
                                          ▼
                 ┌───────────────────────────────────────────────────────┐
                 │ MEKO datapack  contextcon-support-memory              │
                 │  • knowledge_base : handbook (EN) + 12 approved cards │
                 │  • collective memory : 12 promoted resolutions        │
                 │  • conversations : past turns                         │
                 └───────────────┬───────────────────────────────────────┘
                                 │ context_search (one call, 3 buckets)
                                 ▼
                    closest 3 knowledge chunks (sorted by cosine distance)
                                 │
                                 ▼
                          ┌──────────────────────────────────────────────┐
                          │ SPECIALIST  reuse the approved card for the   │
                          │ triaged root cause → Korean reply + citation │
                          └───────────────┬──────────────────────────────┘
                                          ▼
                          ┌──────────────────────────────────────────────┐
                          │ QA  every KEY_POINT present? card cited?     │
                          └───────┬───────────────────────┬──────────────┘
                               PASS│                    ESCALATE
                                  ▼                       ▼
                          customer answer        HUMAN SUPPORT LEAD
                                                 approve / reject (approval gate)
                                                          │ approved
                                                          ▼
                                         memory_add (private) ─▶ memory_promote (Collective Memory)
                                                          └─▶ KB document (Korean card)   ← retrieval layer
```

The **card** is the unit of shared knowledge (`src/rnt/cards.py`):

```
[RESOLUTION CARD]
RESOLUTION_CODE: SHIP-STALL-RESHIP
ROOT_CAUSE: RC-01
ROOT_CAUSE_NAME: Parcel stalled in transit (no scan for 3+ business days)
POLICY: KB-SHIP-02
KEY_POINTS: 재발송 | 새 송장 | 추가 비용
TICKET: T-001
APPROVED_BY: human_support_lead
ISSUE_TEXT: 주문한 지 열흘 됐는데 … 5일째 움직임이 없어요. 언제 받을 수 있나요?
SEARCH_HINTS: 배송, 송장, 집하, 움직임, 안 와, 안와, 미도착, 준비 중, 준비중
ANSWER_TEMPLATE: 안녕하세요, 미도리 스튜디오입니다. 주문번호 {order} 건을 확인했습니다. …
```

- `KEY_POINTS` are what QA checks (they equal the gold check terms).
- `ANSWER_TEMPLATE` has placeholders `{order}`, `{amount}`, `{size}`, `{billing}`. The specialist fills
  them from the new ticket (`cards.fill_template`) — a reused card answers a *different* customer with
  the right order number and amount.
- `ISSUE_TEXT` + `SEARCH_HINTS` make the Korean card findable from a reworded Korean ticket.

## 2. Modules

| Module | Responsibility |
| --- | --- |
| `rnt.config` | paths, datapack id, context-window constants, throughput assumptions |
| `rnt.tokens` | deterministic proxy tokenizer (Hangul=1, ASCII=⌈len/4⌉, other=0.5) |
| `rnt.dataset` | load + validate tickets, root causes, handbook sections |
| `rnt.cards` | format / parse (incl. flattened KB chunk text) / fill a card |
| `rnt.models` | deterministic triage (keyword classifier), specialist (TF-IDF card matcher restricted to the triaged root cause), QA (KEY_POINTS check) + prompt builders |
| `rnt.meko` | MCP JSON-RPC client (`tools/call`), response cache + quota guard, error handling |
| `rnt.approval` | approval queue: `propose`, `approve`, `reject`, `mark_promoted` |
| `rnt.meko_setup` | `ensure_conversation`, `upload_handbook`, `seed_approved_resolutions` (approve → memory_add → memory_promote → KB doc), `create_day0_datapack` |
| `rnt.pipeline` | `run_first_time`, `run_with_memory`, `run_baseline`; step/token/latency recording |
| `rnt.benchmark` | runs the 5 arms (12 runs each), pushes `track_token_usage` and conversation traces, writes `results/benchmark.{json,md}` |
| `rnt.metrics` | aggregation + markdown table |
| `rnt.web_export` | builds `web/data/data.json` from results + state |
| `rnt.cli` | `setup`, `day0`, `benchmark`, `export-web`, `report` |

## 3. Benchmark arms (same models, different context)

| Arm | Context given to triage / specialist | Retrieval step |
| --- | --- | --- |
| `first_time` | day-0 snapshot datapack: English handbook only (no approved cards exist) | `context_search` on the day-0 datapack |
| `with_memory` | Meko `context_search` hits: the closest 3 knowledge chunks (after sorting by distance) | live MCP call |
| `baseline` (8k) | handbook + past-ticket archive (newest first) filled up to 8,000 tokens | local archive scan |
| `baseline_full` (32k) | same, 32,000-token window | local archive scan |
| `baseline_4k` (4k) | same, 4,000-token window → older approved fixes get dropped | local archive scan |

**Steps** count every LLM call, tool call and human review. **Tokens** are counted on the exact prompt
and completion strings. **Accuracy** requires every gold check term in the final answer.

### Why the memory arm re-sorts and takes 3
Meko's `knowledge_base` bucket comes back ranked by hybrid/rerank score; for short support tickets the
smallest cosine distance was the cleanest signal (the correct card was often #6–#8 by rank order but
lowest distance). Sorting by distance and keeping the closest 3 also cut the specialist prompt from
~2.0k tokens to ~1.85k.

### Approval gate
`approval.propose()` appends a pending item for every resolved ticket. `approve()` records the human
(`human_support_lead`) and only then `meko_setup` calls `memory_add` + `memory_promote` + the KB
document upload. A rejected item stays out of Meko forever (`tests/test_approval.py`). The queue lives
in `state/pending_approvals.json` and is shown on the dashboard.

## 4. Quota safety

Meko's free tier is a one-time allowance per account (1,000 `context_search` etc.).
`MekoClient.call_tool(..., cache=True)` hashes `(tool, arguments)` into `state/meko_cache.json`; a
repeated identical query is served from disk, never from the API. Writes (`memory_add`,
`memory_promote`, `track_token_usage`, `conversation_add_message`) are never cached or replayed.
`rnt.cli benchmark --live` bypasses the cache when a fresh measurement is wanted.

## 5. What lives where

- `data/` — the synthetic dataset (40 tickets, 28 root causes, English handbook)
- `results/` — `benchmark.json` (all runs with every step), `benchmark.md` (the table)
- `state/` — runtime state: datapack ids, memory ids, approval queue, Meko response cache
- `web/` — static dashboard (no build step, no external requests)
- `tests/` — 24 offline tests (FakeMeko for pipeline tests)
