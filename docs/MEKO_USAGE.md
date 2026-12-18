# Meko usage — every call, with evidence

**Datapack:** `contextcon-support-memory` — `1a410aa9-08a2-423b-bf96-1fcf309271bb` (owner: `dodamy.official@gmail.com`, FREE tier)  
**Day-0 snapshot datapack:** `contextcon-day0-first-time` — `a52b667f-8a0c-40ef-8dc5-8b9dc94119dd`  
**MCP endpoint:** `https://mcp.mekodata.ai/mcp` (Meko MCP v3.2.4, JSON-RPC over HTTPS)

| Meko tool | Called by | What it did (count) |
| --- | --- | --- |
| `datapack_create` | `rnt.cli day0` | created the day-0 snapshot datapack (1) |
| `conversation_create` | setup + benchmark | build conversation + 2 benchmark-arm conversations |
| `knowledgebase_upload_document` + S3 POST + `knowledgebase_document_status` | `meko_setup` | handbook (1) + 12 resolution cards + handbook in day-0 (1) = 14 uploads, all `completed` |
| `memory_add` | after human approval | 12 resolution cards (agent `rnt-specialist`) |
| `memory_promote` | after human approval | 12 ids → `inserted_ids` 12, `not_found_ids` 0 → **Collective Memory = 12** |
| `context_search` | triage, per ticket | 12 first-time queries (day-0) + 12 with-memory queries (main datapack) in the recorded benchmark; ~40 more during bring-up |
| `knowledgebase_search` | bring-up probes | measured cross-lingual distance (see below) |
| `memory_search` / `memory_get_all` | bring-up, audits | promoted list: `promoted_memories` 12 |
| `conversation_add_message` | benchmark traces | 12 with-memory resolutions as conversation turns (input, output, reasoning, plan) |
| `track_token_usage` | every benchmark run | 1 observation per run (`RNT LLM Response — <arm>`, `model: rnt-deterministic-v1`) |
| `artifact_put` | after benchmark | `benchmark_results.json`, `benchmark_results.md`, `tickets_ko.json` |
| `datapack_describe` | export | live counts shown on the dashboard |

## Final datapack state (2026-12-18)

| Count | Value |
| --- | ---: |
| `collective_memory_count` | 12 |
| `knowledge_base_file_count` | 13 (handbook + 12 cards) |
| `knowledge_chunk_count` | 47 |
| `shared_knowledge_count` | 25 |
| `memory_count` / `learnings_count` | 0 / 0 |

## The lifecycle in Meko terms

1. **Triage → `context_search`** — one call returns three buckets: `knowledge_base`, `memory`,
   `conversation.hits`, plus `match_quality` (low/mid/high) and Meko's `token_savings` estimate.
2. **Specialist reuses the card** — the QA agent requires the card's `KEY_POINTS` in the answer.
3. **Human approval gate** — extraction → learning → promotion (Meko's Learnings model):
   a candidate is *proposed* (pending), a human support lead *approves* it, only then it is written
   (`memory_add`) and promoted (`memory_promote`).
4. **Promoted → shared knowledge** — `memory_promote` moves the card into Collective Memory. Because
   Cloud's promoted-memory vector is not searchable by `context_search` (issue #548), each approved
   card is *also* filed as a Korean knowledge-base document — that chunk is what `context_search`
   returns the next time (distance 0.22–0.49, band mid/high).
5. **Trace** — each arm is a conversation; each run records its token usage with `track_token_usage`;
   the 12 with-memory resolutions are stored as turns with `reasoning` and `plan`.

## Two empirical findings (and how the build reacts)

### 1. Korean query → English handbook does not clear the distance cut
`context_search`'s knowledge bucket keeps only results within cosine distance 0.6 (plus reranked
keyword matches). Measured on this datapack:

| Query | Handbook chunk | distance | returned by context_search |
| --- | --- | ---: | --- |
| Korean: "도서산간 제주도 추가 배송비 3,000원" | KB-SHIP-01 | ≥ 0.6 | no |
| English: "remote area surcharge Jeju 3,000 KRW shipping" | KB-SHIP-01 | 0.492 | yes (band mid) |
| English: "Midori Care subscription cancel 3 days before billing date" | KB-MEM-02 | 0.153 | yes (band high) |
| Korean: "정기구독 해지 3일 전 결제일 무료 취소" | KB-MEM-02 | ≥ 0.6 | no |

→ The handbook stays English and is cited by code (`POLICY: KB-SHIP-02`); **approved resolution cards
are written in Korean** and filed as KB documents so Korean tickets retrieve them semantically.

### 2. Meko Cloud: promoted memories are keyword-only ([yugabyte/meko #548](https://github.com/yugabyte/meko/issues/548))
After `memory_promote`, `knowledgebase_search` finds the card only as a `keyword` match with
`distance ≈ 1.0` for every query (confirmed: `distance 1.0024`, `match_type: keyword`,
`rerank_score 0.96`). Since `context_search` applies the distance cut, promoted memories never come
back from it. The issue's own workaround is used here: **also file the approved card as a
knowledge-base document** (normal vector → retrieved) and keep the collective-memory row for the audit
trail and the Collective Memory count.

## Quota guard

The free tier is a one-time allowance: 1,000 `context_search`, 1,000 `knowledgebase_search`, 1,000
`memory_search`, 1,000 conversation turns, 10,000 memory adds. Every read goes through
`MekoClient.call_tool(..., cache=True)`: the cache key is `sha256(tool + canonical JSON args)` and
lives in `state/meko_cache.json`, so rerunning the pipeline costs nothing. Writes are never cached.

Rough usage for this build: ~100 `context_search` calls (of 1,000; three benchmark runs plus
bring-up probes), 15 KB uploads (13 files in the main datapack, a few KB total), conversation turns
well under the 1,000 limit, 12 `memory_add` of 10,000, and `track_token_usage` calls that are not
metered (one per run × 3 benchmark runs).
