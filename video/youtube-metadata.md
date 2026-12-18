# YouTube — Dodamy Studio upload metadata

- Channel: Dodamy Studio (@DodamyStudio, UCcgRYyE4-XLnjA0DdKiFmag)
- Video: https://youtu.be/bGXWPyDnZrE
- File uploaded: repeat-never-twice-1080p-youtube.mp4 (21.06 MiB re-encode of repeat-never-twice-1080p.mp4; 1920×1080, 30 fps, 2:29, H.264/AAC)
- Visibility: Public
- Audience: Not made for kids

## Title
Repeat Never Twice — AI Support Memory with Human Approval Gate | ContextCon Demo

## Description
Repeat Never Twice is a three-agent customer-support team — triage, specialist and QA — that shares one governed memory in the Meko Context Engine (ContextCon, Theme 02: Never Solve It Twice). A fix a human approves is promoted once and reused by every agent on the next ticket with the same root cause: −87.7% to −90.0% tokens at 100% accuracy on 12 repeat tickets, measured against a no-memory baseline.

Live dashboard → https://repeat-never-twice.dodamy-official.workers.dev
Source code (MIT) → https://github.com/dodamyofficial/repeat-never-twice

Chapters
0:00 The problem — every new session starts from zero
0:19 The fix — one Meko datapack, three agents, one human approval gate
0:43 Live dashboard & benchmark — 2,049 vs 16,635 tokens
1:06 Decision trace — T-030 reuses the approved card from T-002
1:20 Baseline & the 4k window
1:30 Day 0 & the approval gate
1:51 Inside the datapack & two engineering findings
2:18 Reproducible for free & outro

Built with: Meko Context Engine MCP (context_search, memory_add, memory_promote, knowledgebase_upload_document, conversation_add_message, track_token_usage, artifact_put), Python 3.12, vanilla HTML/CSS/JS dashboard, Cloudflare Workers (static assets), pytest — 24 offline tests.

All data is synthetic (fictional shop "Midori Studio" — no real customer data). Demo video narration is AI-generated. ContextCon hackathon entry, Theme 02 — Never Solve It Twice.

#ContextCon #Meko #AIAgents #CustomerSupport #AgenticAI
