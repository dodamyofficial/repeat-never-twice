# ContextCon submission — Repeat Never Twice

**Hackathon:** ContextCon: Remember Everything (Yugabyte · Meko) — <https://www.hackerearth.com/community/challenges/hackathon/contextcon-remember-everything/>
**Theme:** 02 · Agentic support — *Never Solve It Twice*
**Deadline:** 2027-01-17 23:59 PT = **2027-01-18 08:59 KST** (judging 1/18–24, winners 2027-02)
**Entrant:** Dohyun In (`dodamy.official@gmail.com`) · solo
**Status (2026-12-18):** build, benchmark, dashboard (live), presentation and demo video done — submission form filling is blocked only on GitHub repo publication + video hosting (see [Open items](#open-items)).

---

## 1. Project at a glance

| Field | Value |
| --- | --- |
| **Project name** | Repeat Never Twice |
| **Tagline** | If one agent fixed it yesterday, every agent knows it today. |
| **Live demo (dashboard)** | **https://repeat-never-twice.dodamy-official.workers.dev** |
| **Demo video (2:29, 1080p)** | `video/repeat-never-twice-1080p.mp4` (also `video/poster.png`) — upload to YouTube, paste the URL in the form |
| **Presentation (11 slides, PDF)** | `docs/Repeat-Never-Twice-Presentation.pdf` (edit source: `docs/presentation.html`) |
| **Repository** | **pending** — GitHub is not connected in this workspace (`gh` → “GitHub is not connected”, vault has no `github.com` login). Source is downloadable from the live dashboard: **Source ⬇** → `source/repeat-never-twice-source.zip` |
| **Meko datapack** | `contextcon-support-memory` — `1a410aa9-08a2-423b-bf96-1fcf309271bb` (FREE tier, owner `dodamy.official@gmail.com`) |
| **Day-0 snapshot datapack** | `contextcon-day0-first-time` — `a52b667f-8a0c-40ef-8dc5-8b9dc94119dd` (handbook only, for the first-time arm) |
| **Documentation** | `README.md`, `docs/ARCHITECTURE.md`, `docs/MEKO_USAGE.md`, `results/benchmark.md` |
| **Licence** | MIT |

---

## 2. Copy for the submission form

### Short description (one or two sentences)

Repeat Never Twice is a three-agent customer-support team — triage, specialist and QA — that
shares one governed memory in a Meko datapack. A fix a human approves is promoted once and reused
by every agent on the next ticket with the same root cause: −87.7% tokens and 100% accuracy on
the 12 repeat tickets, measured against a no-memory baseline.

### Full description

Support teams solve the same problem again and again. An agent resolves an issue, but the fix lives
only in that conversation — the next agent, or the same agent in a new session, works it out from
scratch. That costs time, tokens and customer patience, and the answers drift.

**Repeat Never Twice** is a multi-agent support team built on the **Meko Context Engine** (theme 02
“Never Solve It Twice”). Three agents share one datapack:

- **Triage** classifies the Korean ticket, names the root cause, and calls `context_search` — one
  Meko call that returns memory, the knowledge base and past conversations in separate buckets.
- **Specialist** reuses the approved **resolution card** for that root cause and writes the Korean
  reply, filling the card's template with this customer's order number and amount.
- **QA** checks that every `KEY_POINT` of the cited card is in the answer and cites the card it
  reused. PASS, REWORK or ESCALATE to a human support lead.

**Only a fix a human approves becomes shared memory**: the approval gate writes the card with
`memory_add`, promotes it with `memory_promote` (12 Collective Memories today) and files it as a
Korean knowledge-base document. The knowledge base also holds an English policy handbook (22
sections, cited by code). Token usage of every run is posted to Meko with `track_token_usage`, the
12 with-memory resolutions are stored as conversation turns with reasoning + plan, and the
benchmark results are stored with `artifact_put`.

**Measured result (12 repeat tickets per arm, same deterministic models — only the context differs):**

| Arm | Avg total tokens | Steps | Human steps | Autonomous accuracy | Solved |
| --- | ---: | ---: | ---: | ---: | ---: |
| First time (day 0, handbook only → human) | 796 | 5.0 | 1.0 | 0% | 0% |
| **Repeat — With Memory (Meko `context_search`)** | **2,049** | **4.0** | **0.0** | **100%** | **100%** |
| Baseline — no Meko, archive stuffed (8k window) | 16,635 | 4.0 | 0.0 | 100% | 100% |
| Baseline — no Meko (32k window) | 20,468 | 4.0 | 0.0 | 100% | 100% |
| Baseline — no Meko (4k window, overflow) | 10,050 | 4.5 | 0.0 | 0% | 0% |

With Memory uses **87.7% fewer tokens** than the 8k-window baseline at the same accuracy, and
**90.0% fewer** than the 32k baseline. Shrink the window to 4k and the old fixes drop out of the
prompt — accuracy collapses to 0%. On day 0 (no card yet) the agent can only escalate to a human;
after approval, every repeat is solved autonomously in four steps.

**Two engineering findings** from building on Meko Cloud: (1) Korean queries do not retrieve the
English handbook past the distance-0.6 cut, so approved cards are written in Korean; (2) promoted
memories are keyword-only on Cloud (yugabyte/meko #548), so each approved card is also filed as a
knowledge-base document while `memory_promote` keeps it in Collective Memory.

Everything is free-tier: Meko FREE, static Cloudflare Workers hosting, Python + requests, a
response cache that protects the one-time free quota, and 24 offline tests.

### Built with

Meko Context Engine (MCP: `context_search`, `memory_add`, `memory_promote`, `knowledgebase_upload_document`,
`knowledgebase_search`, `conversation_add_message`, `track_token_usage`, `artifact_put`, `datapack_describe`),
Python 3.12, requests, pytest, vanilla HTML/CSS/JS dashboard, Cloudflare Workers (static assets),
Playwright + ffmpeg (demo video), Meko FREE tier.

### How we use Meko (mapping to the rubric)

| Rubric line | What the project does |
| --- | --- |
| Context: conversations, memory, learning, knowledge, artifacts, decision tracing | `context_search` (3 buckets) · 12 Collective Memories · approval-gated learnings · 13 KB documents (handbook + 12 cards) · 3 artifacts · per-run trace in `results/benchmark.json` · 12 conversation turns with reasoning + plan |
| Sharing context / collaboration | one datapack shared by three agent roles (`rnt-triage`, `rnt-specialist`, `rnt-qa`); approval gate decides what becomes shared |
| Impact | a real CS workflow: Korean tickets, repeat root causes, a Korean answer with the customer's own order number |
| Technical execution | 24 tests, CLI, quota-safe MCP client, live dashboard, reproducibility |
| Innovation | three-agent reuse of a human-approved card across reworded tickets + two Cloud-specific findings and workarounds |
| Presentation | 2:29 demo video (English captions + narration + BGM), 11-slide PDF, README + docs |

---

## 3. HackerEarth submission form — field by field

> Click **Submit Now** on the hackathon page → select **theme 02 (Agentic support — Never Solve It Twice)**.

| # | Field | Value to paste / upload |
| --- | --- | --- |
| 1 | **Video URL — Recorded Demo** | ⏳ upload `video/repeat-never-twice-1080p.mp4` (2:29, 1080p) to YouTube → paste the URL |
| 2 | **Presentation** (upload) | `docs/Repeat-Never-Twice-Presentation.pdf` (11 slides, 16:9) |
| 3 | **Demo Link** | `https://repeat-never-twice.dodamy-official.workers.dev` |
| 4 | **Repository URL — Source Code** | ⏳ public GitHub repo (push this folder; add the URL here) — until then the dashboard's **Source ⬇** zip serves the same code |
| 5 | **Documentation (optional)** | Paste the **Full description** above; attach/link `README.md`, `docs/ARCHITECTURE.md`, `docs/MEKO_USAGE.md`, `results/benchmark.md` |
| 6 | **Publish Now** | after fields 1–4 are filled |

Suggested GitHub repo settings once connected: name `repeat-never-twice`, public, MIT licence, description
“A three-agent support team that shares one governed memory in Meko — ContextCon theme 02”,
topics `contextcon`, `meko`, `multi-agent`, `memory`, `customer-support`.

---

## 4. Deliverables in this folder

| Path | What it is |
| --- | --- |
| `web/` | the live dashboard source (index.html, styles.css, app.js, data/data.json) |
| `build/repeat-never-twice-site.zip` | exact artifact deployed to Cloudflare Workers (includes the source zip) |
| `data/tickets_ko.json` · `data/root_causes.json` · `data/kb/…` | synthetic 40-ticket dataset, 28 root causes, English handbook |
| `src/rnt/…` | Meko client, setup, agents, pipeline, benchmark, approval gate, web export, CLI |
| `tests/` | 24 pytest tests (offline) |
| `results/benchmark.json` · `benchmark.md` | every run, every step, every token (the measured evidence) |
| `docs/ARCHITECTURE.md` · `docs/MEKO_USAGE.md` | design + every Meko call with evidence |
| `docs/Repeat-Never-Twice-Presentation.pdf` | 11-slide presentation |
| `video/repeat-never-twice-1080p.mp4` | 2:29 demo video, 1920×1080, 30 fps, H.264/AAC, English narration + captions + instrumental BGM with a natural ending |
| `video/poster.png` | video poster frame |
| `evidence/` | screenshots of the live dashboard (desktop, mobile, trace) + QA frames |
| `state/` | Meko state: datapack ids, memory ids, approval queue, response cache |

Re-verify everything:

```shell
cd projects/contextcon-support-memory
python3 -m pytest -q                      # 24 passed
python3 -m rnt.cli report                 # benchmark table
curl -s -o /dev/null -w "%{http_code}\n" https://repeat-never-twice.dodamy-official.workers.dev/
```

---

## 5. Open items

| # | Item | Why / what is needed |
| --- | --- | --- |
| 1 | **GitHub repository** | `gh api user` → “GitHub is not connected”; `GH_TOKEN` is invalid; the vault has no `github.com` login. Reconnect GitHub (Pickle → GitHub connection) or create the repo and push this folder (`git init && git add . && git commit -m "Repeat Never Twice" && gh repo create repeat-never-twice --public --source . --push`). |
| 2 | **Video URL** | Upload `video/repeat-never-twice-1080p.mp4` to YouTube (unlisted or public) and paste the link. Needs a signed-in channel (vault has `youtube.com` → `MyShiftPOV@gmail.com`). |
| 3 | **HackerEarth onboarding / registration** | Account (`dodamy.official@gmail.com`, Google) exists, but the `/onboarding/` page ignores clicks (language chips / intention checkboxes stay `false`; React state never updates even by coordinate click, keyboard Space, Skip→step 2, fresh login). Blocked in the remote browser → the entrant must tap the chips once on a phone. Then registration (name · email · company · LinkedIn · GitHub) and the submit form above. |
| 4 | **Submit Now** | HackerEarth “Submit Now” → theme 02 → fields 1–6. |

### Notes for the person filling the form

- Company field: entrant's own name/brand or “Independent”.
- LinkedIn: `https://www.linkedin.com/in/…` (account on file: `ehgus44@gmail.com`).
- GitHub profile: the account that hosts the repo.
- Do not mention or link any personal data; every ticket, customer and order in the project is synthetic.
