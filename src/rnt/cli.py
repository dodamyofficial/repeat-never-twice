"""Command line entry point: python -m rnt.cli <command>."""
from __future__ import annotations

import argparse
import json
import sys

from .config import DATAPACK_ID, STATE_FILE
from .state import load_state, save_state


def cmd_setup(args: argparse.Namespace) -> int:
    from .dataset import load_root_causes, load_tickets
    from .meko import MekoClient
    from .meko_setup import (ensure_conversation, init_state_with_known_values,
                             seed_approved_resolutions, upload_handbook)

    state = load_state() or init_state_with_known_values()
    client = MekoClient()
    cid = ensure_conversation(client, state)
    print("conversation:", cid)
    print("handbook:", upload_handbook(client, state).get("status"))
    tickets = load_tickets()
    causes = load_root_causes()
    state = seed_approved_resolutions(client, state, tickets, causes)
    print(f"memories: {len(state['memories'])} · kb docs: {len(state['kb_docs'])}")
    return 0


def cmd_day0(args: argparse.Namespace) -> int:
    from .meko import MekoClient
    from .meko_setup import create_day0_datapack

    state = load_state()
    client = MekoClient()
    dp = create_day0_datapack(client, state)
    print("day-0 datapack:", dp)
    return 0


def cmd_benchmark(args: argparse.Namespace) -> int:
    from .benchmark import run_benchmark
    from .meko import MekoClient

    state = load_state()
    if not state.get("day0_datapack_id") and not args.skip_first_time:
        print("run `python -m rnt.cli day0` first (the first-time arm needs the day-0 datapack)",
              file=sys.stderr)
        return 2
    client = MekoClient()
    payload = run_benchmark(client, use_cache=not args.live,
                            push_to_meko=not args.no_push,
                            push_traces=args.push_traces)
    for arm, a in payload["arms"].items():
        print(f"{arm:14s} tokens {a['avg_total_tokens']:8.0f}  steps {a['avg_steps']:.1f}  "
              f"acc {a['accuracy']:.0%}  solved {a['solved_autonomously']:.0%}")
    print("wrote results/benchmark.json, results/benchmark.md")
    return 0


def cmd_export_web(args: argparse.Namespace) -> int:
    from .meko import MekoClient
    from .web_export import build_web_data

    state = load_state()
    # refresh live counts for the dashboard
    try:
        client = MekoClient()
        d = client.call_json("datapack_describe", {
            "datapack_id": DATAPACK_ID, "conversation_id": state.get("conversation_id", ""),
            "include_status": True})
        state["meko_counts"] = {k: d.get(k) for k in (
            "memory_count", "learnings_count", "collective_memory_count",
            "knowledge_chunk_count", "knowledge_base_file_count", "shared_knowledge_count")}
        save_state(state)
    except Exception as exc:  # offline export still works from the saved state
        print("warning: could not refresh Meko counts:", exc, file=sys.stderr)
    data = build_web_data(state=state)
    print(f"wrote web/data/data.json ({len(data['tickets'])} tickets, "
          f"{len(data['approval_queue'])} approval items)")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    from .config import RESULTS_DIR
    print((RESULTS_DIR / "benchmark.md").read_text(encoding="utf-8"))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rnt", description="Repeat Never Twice CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("setup", help="upload handbook + seed approved resolutions into Meko")
    s.set_defaults(func=cmd_setup)

    s = sub.add_parser("day0", help="create the day-0 snapshot datapack (handbook only)")
    s.set_defaults(func=cmd_day0)

    s = sub.add_parser("benchmark", help="run the three arms and write results/benchmark.*")
    s.add_argument("--live", action="store_true", help="bypass the local Meko response cache")
    s.add_argument("--no-push", action="store_true", help="do not call track_token_usage")
    s.add_argument("--push-traces", action="store_true",
                   help="also add the with-memory answers as Meko conversation turns")
    s.add_argument("--skip-first-time", action="store_true")
    s.set_defaults(func=cmd_benchmark)

    s = sub.add_parser("export-web", help="build web/data/data.json for the dashboard")
    s.set_defaults(func=cmd_export_web)

    s = sub.add_parser("report", help="print results/benchmark.md")
    s.set_defaults(func=cmd_report)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
