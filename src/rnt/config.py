"""Paths, constants and settings for Repeat Never Twice."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
KB_DIR = DATA_DIR / "kb"
STATE_DIR = ROOT / "state"
RESULTS_DIR = ROOT / "results"
WEB_DATA = ROOT / "web" / "data" / "data.json"

# --- Meko -------------------------------------------------------------------
MCP_URL = "https://mcp.mekodata.ai/mcp"
DATAPACK_ID = os.environ.get(
    "MEKO_DATAPACK_ID", "1a410aa9-08a2-423b-bf96-1fcf309271bb")
DATAPACK_NAME = "contextcon-support-memory"
KB_FILENAME = "midori_support_handbook_en.md"

# --- Agents -----------------------------------------------------------------
AGENT_TRIAGE = "rnt-triage"
AGENT_SPECIALIST = "rnt-specialist"
AGENT_QA = "rnt-qa"
HUMAN_APPROVER = "human_support_lead"

# --- Benchmark --------------------------------------------------------------
# A small hosted model's context window: 8k tokens (the "stuff the archive" baseline).
BASELINE_CONTEXT_WINDOW = 8000
# A generous window to show what "keep everything in the prompt" costs.
BASELINE_FULL_CONTEXT_WINDOW = 32000
# Transparent throughput assumptions used for the estimated hosted-model latency.
INPUT_TOKENS_PER_SEC = 150.0
OUTPUT_TOKENS_PER_SEC = 60.0

# Local state files (committed? no — regenerated; ids are not secrets but keep them out of git)
STATE_FILE = STATE_DIR / "meko_state.json"
CACHE_FILE = STATE_DIR / "meko_cache.json"
PENDING_FILE = STATE_DIR / "pending_approvals.json"
