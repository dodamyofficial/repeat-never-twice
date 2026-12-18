# Repeat Never Twice

**A three-agent customer-support team that shares one governed memory in the Meko Context Engine.**

ContextCon (Yugabyte · Meko) entry for **Theme 02 — Never Solve It Twice**:
*"If one agent fixed it yesterday, every agent knows it today."*

- **Live dashboard / demo:** <https://repeat-never-twice.dodamy-official.workers.dev> (Cloudflare Workers, static assets, free)
- **Demo video (2:29, 1080p):** <https://youtu.be/bGXWPyDnZrE> (public, Dodamy Studio) — local master `video/repeat-never-twice-1080p.mp4`
- **Source code (MIT):** <https://github.com/dodamyofficial/repeat-never-twice>
- **Meko datapack:** `contextcon-support-memory` (`1a410aa9-08a2-423b-bf96-1fcf309271bb`, FREE tier)
- **Data:** 40 synthetic Korean support tickets · 12 recurring root causes · 16 one-off inquiries

---

## What it does

Support teams solve the same problem again and again. An agent resolves an issue, and the fix lives
only in that one conversation — the next agent starts from zero. **Repeat Never Twice** closes that gap
with three agents that share one Meko datapack and one rule: **only a fix a human approved becomes
shared memory.**

| Agent | Job | Meko call |
| --- | --- | --- |
| **Triage** | Classify the Korean ticket, name the root cause, set priority | — (short prompt) |
| **Triage → Specialist** | "Search before solving": fetch prior approved fixes + policy + past conversations in one call | `context_search` |
| **Specialist** | Reuse the approved resolution card for that root cause and write the Korean reply | — (context only from Meko) |
| **QA** | Verify every key point of the card is in the answer and cite the card it reused | — |
| **Human support lead** | Approve (or reject) a candidate fix — the human-in-the-loop gate | `memory_add` → `memory_promote` |

```
ticket ─▶ triage ─▶ context_search (Meko: memory + knowledge_base + conversations)
                        │
                        ▼
                   specialist ──▶ draft answer + cited card
                        │
                        ▼
                       QA ── PASS ──▶ customer answer
                        │
                        └─ ESCALATE ─▶ human approves ─▶ memory_add ─▶ memory_promote
                                                             │
                                                             └─▶ next occurrence reuses it
```

The full story is in the dashboard **Ticket explorer**: each seed ticket shows the day-0 run
(escalated to a human, who approved the fix), and each repeat ticket shows the with-memory run next to
what a no-memory baseline does.

---

## The measured result

All three arms run the **same 12 repeat tickets** through triage → specialist → QA with the same
deterministic models; only the **context** each agent receives differs.

| Arm | Runs | Avg input tok | Avg output tok | Avg total tok | Avg LLM calls | Avg tools | Avg steps | Human steps | Autonomous accuracy | Solved autonomously | Est. model ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| First time (day 0 — handbook only, human escalation) | 12 | 653 | 143 | 796 | 3.00 | 1.00 | 5.00 | 1.00 | 0% | 0% | 6,736 |
| **Repeat — With Memory (Meko `context_search`)** | 12 | **1,257** | 199 | **1,456** | 3.00 | 1.00 | **4.00** | **0.00** | **100%** | **100%** | **11,695** |
| Baseline — no Meko, archive stuffed (8k window) | 12 | 16,436 | 199 | 16,635 | 3.00 | 1.00 | 4.00 | 0.00 | 100% | 100% | 112,890 |
| Baseline — no Meko, archive stuffed (32k window) | 12 | 20,269 | 199 | 20,468 | 3.00 | 1.00 | 4.00 | 0.00 | 100% | 100% | 138,443 |
| Baseline — no Meko, archive stuffed (4k window) | 12 | 8,784 | 181 | 8,965 | 3.00 | 1.00 | 4.00 | 0.00 | **0%** | 0% | 61,577 |

- **−91.2% tokens** per repeat ticket vs the 8k-window baseline, **−92.9%** vs the 32k-window baseline, at equal accuracy.
- Numbers above are the **after-fix** run (2026-12-18). Before the Sentry-traced fixes in
  [`docs/SENTRY_TRACING.md`](docs/SENTRY_TRACING.md) the with-memory arm was 1,850 input / 2,049
  total tokens per ticket (−87.7% / −90.0%) and the 4k baseline ran 3.5 LLM calls / 10,050 tokens;
  both `before-fix` and `after-fix` benchmark files are kept in `results/sentry-*.json`.
- A 4k window (a small hosted model) **overflows**: the old approved fixes drop out of the prompt and accuracy falls to **0%**. Stuffing the archive is not just expensive — it is fragile.
- **First time** needs a human (5 steps incl. 1 human review, 0% autonomous). Once approved and promoted, the **repeat** resolves autonomously in 4 steps.
- The memory arm's wall-clock includes the **real Meko round-trip** (≈1.4–1.6 s per `context_search`), measured on this machine; full numbers in [`results/benchmark.md`](results/benchmark.md) and `results/benchmark.json`.

**How the numbers are produced (and their limits).** No paid LLM quota is spent: each agent is a
deterministic scripted model (`src/rnt/models.py`) that receives the same prompt an LLM would receive
(system instruction + context + ticket) and reuses a resolution card only when its context actually
contains a matching card for the triaged root cause. Tokens are counted with a transparent proxy
tokenizer over the exact prompt and completion text (`rnt.tokens.estimate_tokens`: Hangul syllable = 1
token, ASCII word = ⌈len/4⌉, other = 0.5). *Est. model ms* = input/150 + output/60 tokens per second
(the same assumption for every arm). The context **is** real Meko: the with-memory arm calls the live
MCP `context_search` and every run's token usage is posted back with `track_token_usage`.

---

## Quick start (0원, free tier)

```shell
cd projects/contextcon-support-memory
pip install -r requirements.txt

export MEKO_API_KEY=...          # Meko API key (vault name MEKO_API_KEY; never committed)

python -m rnt.cli setup          # upload the handbook, approve the 12 seeds, memory_add → memory_promote → file KB docs
python -m rnt.cli day0           # create the day-0 snapshot datapack (handbook only) for the first-time arm
python -m rnt.cli benchmark      # run all three arms → results/benchmark.json + benchmark.md  (add --live to bypass the cache)
python -m rnt.cli export-web     # build web/data/data.json for the dashboard
pytest -q                        # 29 tests, no network needed
```

### Sentry Agent Tracing (optional, free)

Every agent call, tool call and token count is a manual OpenTelemetry GenAI span
(`gen_ai.invoke_agent` → `gen_ai.chat` / `gen_ai.execute_tool`) shipped to Sentry when `SENTRY_DSN` is
set. See [`docs/SENTRY_TRACING.md`](docs/SENTRY_TRACING.md) for the span schema, trace IDs, screenshots
(`evidence/sentry/`) and the before/after numbers.

```shell
export SENTRY_DSN=https://6509428d84f60b54c99d0837fbc4b3fa@o4512621493944320.ingest.us.sentry.io/4512621536411648
export RNT_TRACE_RUN=after-fix     # Sentry environment + rnt.run attribute
python -m rnt.cli benchmark --live --no-push
```

Serve the dashboard locally:

```shell
cd web && python3 -m http.server 8080    # open http://127.0.0.1:8080/
```

**Quota guard.** Meko's free tier meters searches for the life of the account (1,000 `context_search`
each). Every search goes through `MekoClient.call_tool(..., cache=True)` → identical repeated queries are
served from `state/meko_cache.json` instead of spending quota. `--live` bypasses the cache for a fresh
measurement. Write calls are never replayed from cache.

---

## How Meko is used

| Meko feature | Where it is used |
| --- | --- |
| `context_search` | one call per repeat ticket: memory + knowledge base + conversation cache in one bucket-ed response. The pipeline re-sorts the knowledge hits by cosine distance and keeps the best hit plus near-ties (within 1.10× its distance, max 3). |
| Knowledge base | the English policy handbook (`data/kb/midori_support_handbook_en.md`, 22 sections, `KB-XXX-NN` codes) + **12 Korean approved resolution cards**, each a KB document (`resolution_T-001_RC-01.md` …). |
| `memory_add` → `memory_promote` | only after a human approves a candidate (`src/rnt/approval.py`). The 12 approved cards became **12 Collective Memories** (`collective_memory_count: 12`). |
| Conversations | one stored conversation per benchmark arm; the 12 with-memory resolutions are stored as turns (`conversation_add_message`, with reasoning + plan) so the decision trace is visible in Meko. |
| Traces / token usage | every run posts its token counts with `track_token_usage` under the arm's conversation. |
| Artifacts | `benchmark_results.json`, `benchmark_results.md`, `tickets_ko.json` stored with `artifact_put`. |
| Learnings | the approval queue (`state/pending_approvals.json`) is the Learnings queue: 12 proposed → 12 approved by `human_support_lead` → 12 promoted; nothing rejected was ever promoted. |

### The datapack today

| Item | Count |
| --- | --- |
| Collective memories (promoted) | 12 |
| Knowledge-base documents | 13 (handbook + 12 resolution cards) |
| Knowledge chunks | 47 |
| Private memories / learnings | 0 / 0 |
| Conversations | 1 build + 2 benchmark arms (the with-memory arm stores the 12 resolutions as turns) |
| Artifacts | 3 |

### Two findings that shaped the build

1. **Cross-lingual retrieval does not clear Meko Cloud's distance cut.** A Korean ticket query returns
   the English handbook only when the wording is very close (`distance ≥ 0.6` is cut; we measured 0.79
   for a typical Korean query). So the **policy handbook stays English** (it is the source of truth,
   cited by code `POLICY: KB-SHIP-02` inside each card) and the **approved resolution cards are Korean**
   knowledge documents, which retrieve at distance 0.22–0.49.
2. **Promoted memories are keyword-only on Meko Cloud** ([yugabyte/meko #548](https://github.com/yugabyte/meko/issues/548)):
   after `memory_promote`, the vector distance comes back ≈1.0 for every query, so `context_search`
   never returns the promoted memory itself. The workaround in that issue is the one we use: **file each
   approved learning as a knowledge-base document too** and keep `memory_promote` for Collective
   Memory / audit trail. Both are called on every approval.

---

## Repository layout

```
data/
  tickets_ko.json            40 synthetic Korean tickets (+ gold resolution, check terms, policy refs)
  root_causes.json           28 root causes: 12 recurring (with approved answer templates) + 16 one-off
  kb/midori_support_handbook_en.md   English policy handbook (KB-SHIP-01 … KB-MEM-04)
scripts/make_dataset.py      regenerates the two JSON files from a readable Python source
src/rnt/
  meko.py                    MCP JSON-RPC client + response cache + quota guard
  meko_setup.py              seed the datapack: handbook, approval gate, memory_add/promote, KB docs
  cards.py                   the resolution-card format (format / parse / fill template)
  models.py                  deterministic triage / specialist / QA models + prompt builders
  pipeline.py                the 3 agents and the 3 benchmark arms (first_time / with_memory / baseline)
  tracing.py                 manual Sentry Agent Tracing spans (gen_ai.*, opt-in via SENTRY_DSN)
  benchmark.py, metrics.py   run the benchmark, aggregate, write markdown
  approval.py                human approval gate (propose → approve/reject → mark promoted)
  web_export.py              builds web/data/data.json for the dashboard
  cli.py                     python -m rnt.cli setup | day0 | benchmark | export-web | report
web/                         static dashboard (index.html, styles.css, app.js, data/data.json)
tests/                       29 pytest tests (dataset, tokens/cards, models, pipeline, approval, outputs, tracing)
results/                     benchmark.json · benchmark.md · sentry-before-fix.* · sentry-after-fix.*
state/                       meko_state.json · pending_approvals.json · meko_cache.json (generated)
docs/                        ARCHITECTURE.md · MEKO_USAGE.md · SENTRY_TRACING.md
evidence/sentry/             Sentry AI Agents dashboard + trace screenshots (before/after)
SUBMISSION.md                submission answers, video script, checklist
video/                       demo video + poster
```

---

## Data

All data is **synthetic** — invented customers, orders and a fictional shop ("Midori Studio"). No real
person's data is used. `scripts/make_dataset.py` is the readable source of `data/tickets_ko.json` and
`data/root_causes.json`.

- 12 **seeds** (T-001 … T-012): first occurrence of the 12 recurring root causes — solved on day 0 with
  human approval.
- 12 **repeats** (T-029 … T-040): the same root causes in different words — solved with Meko memory.
- 16 **one-offs** (T-013 … T-028): never repeat; show the breadth of the triage taxonomy.

---

## Hosting

The dashboard is plain static files — no build step, no external requests.

1. `python3 scripts/build_site.py` → `build/repeat-never-twice-site.zip` (web/ + the source zip).
2. Cloudflare dashboard → Workers & Pages → Create → **Upload your static files** → drop the zip →
   name the Worker → Deploy. (Or upload the `web/` folder to any static host.)
3. Live URL: <https://repeat-never-twice.dodamy-official.workers.dev>.

The dashboard itself is read-only evidence: it never calls Meko from the browser, so the API key
never leaves the shell.

## Limitations and what is not included

- The benchmark models are deterministic stand-ins for an LLM (free, reproducible). Swapping in a real
  LLM only changes the completion text; the prompt construction, context, token accounting and QA
  contract stay the same.
- No payments, no paid APIs, no phone/identity verification: Meko FREE tier + static hosting only.
- The dashboard is read-only static evidence (no live Meko calls from the browser — the API key never
  leaves the shell).
- Foreign-language (non-Korean) tickets are out of scope for the dataset; the handbook itself is English.

## Licence

MIT — see [LICENSE](LICENSE).
