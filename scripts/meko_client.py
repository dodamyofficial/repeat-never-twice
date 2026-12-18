#!/usr/bin/env python3
"""Minimal Meko (MCP over HTTPS) client for the ContextCon build.

Auth: the API key comes from the vault as the env var MEKO_API_KEY.
The key is never printed; call it as
    python3 meko_client.py <tool> '<json arguments>'
"""
import json
import os
import sys
import urllib.request

URL = "https://mcp.mekodata.ai/mcp"
DEFAULT_DATAPACK = "contextcon-support-memory"


def call(name: str, arguments: dict, timeout: int = 60) -> str:
    key = os.environ["MEKO_API_KEY"]
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": name, "arguments": arguments}}
    ).encode()
    req = urllib.request.Request(
        URL,
        data=body,
        headers={
            "Authorization": "Bearer " + key,
            "User-Agent": "meko-mcp-installer/1.0",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )
    raw = urllib.request.urlopen(req, timeout=timeout).read().decode()
    for line in raw.splitlines():
        if line.startswith("data: "):
            payload = json.loads(line[6:])
            result = payload.get("result", {})
            content = result.get("content") or [{}]
            text = content[0].get("text")
            return text if text is not None else json.dumps(result)
    return raw[:500]


def main() -> None:
    if len(sys.argv) < 2:
        print("usage: meko_client.py <tool> ['<json args>']")
        raise SystemExit(2)
    tool = sys.argv[1]
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    print(call(tool, args))


if __name__ == "__main__":
    main()
