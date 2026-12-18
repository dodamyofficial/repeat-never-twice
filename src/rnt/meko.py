"""Minimal Meko MCP client (JSON-RPC over HTTPS) with a local response cache.

The Meko free tier meters searches for the life of the account (1,000 each for
context_search / memory_search / knowledgebase_search), so every *read* call
goes through :meth:`MekoClient.call_tool` with ``cache=True`` by default: a
repeat of the exact same query is served from ``state/meko_cache.json`` instead
of spending quota. Write calls (``memory_add``, ``memory_promote``,
``track_token_usage`` ...) are never replayed from the cache.

Auth: the API key is read from the ``MEKO_API_KEY`` environment variable, which
the vault injects into a shell command. The key is never printed or logged.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from . import tracing
from .config import CACHE_FILE, DATAPACK_ID, MCP_URL


class MekoError(RuntimeError):
    """Raised when the Meko MCP endpoint answers with an error or cannot be reached."""


def _cache_key(tool: str, arguments: dict[str, Any]) -> str:
    raw = tool + "\x00" + json.dumps(arguments, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class MekoClient:
    """Thin MCP client. One instance per process."""

    def __init__(self, api_key: str | None = None, url: str = MCP_URL,
                 cache_file: Path | str = CACHE_FILE, datapack_id: str = DATAPACK_ID,
                 timeout: int = 90, persist_cache: bool = True):
        self._api_key = api_key if api_key is not None else os.environ.get("MEKO_API_KEY", "")
        self.url = url
        self.datapack_id = datapack_id
        self.timeout = timeout
        self.cache_file = Path(cache_file)
        self.persist_cache = persist_cache
        self._cache: dict[str, str] = {}
        if self.persist_cache and self.cache_file.exists():
            try:
                self._cache = json.loads(self.cache_file.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                self._cache = {}
        self.stats = {"live": 0, "cached": 0, "errors": 0, "seconds": 0.0}

    # -- transport -----------------------------------------------------------
    def _rpc(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self._api_key:
            raise MekoError("MEKO_API_KEY is not set (the vault injects it into the shell)")
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.url, data=body, headers={
                "Authorization": "Bearer " + self._api_key,
                "User-Agent": "repeat-never-twice/1.0",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            })
        started = time.perf_counter()
        try:
            raw = urllib.request.urlopen(req, timeout=self.timeout).read().decode("utf-8")
        except urllib.error.HTTPError as exc:  # pragma: no cover - network path
            self.stats["errors"] += 1
            detail = exc.read().decode("utf-8", "replace")[:400]
            raise MekoError(f"MCP HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:  # pragma: no cover - network path
            self.stats["errors"] += 1
            raise MekoError(f"MCP connection failed: {exc.reason}") from exc
        finally:
            self.stats["seconds"] += time.perf_counter() - started

        for line in raw.splitlines():
            if line.startswith("data: "):
                payload = json.loads(line[6:])
                if "error" in payload:
                    raise MekoError(str(payload["error"])[:500])
                return payload.get("result", {})
        # plain JSON response (no SSE framing)
        try:
            payload = json.loads(raw)
        except ValueError as exc:
            raise MekoError(f"unexpected MCP response: {raw[:200]}") from exc
        if "error" in payload:
            raise MekoError(str(payload["error"])[:500])
        return payload.get("result", {})

    def initialize(self) -> dict[str, Any]:
        """Handshake; returns serverInfo (used as a connectivity check)."""
        result = self._rpc({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                       "clientInfo": {"name": "repeat-never-twice", "version": "1.0.0"}},
        })
        return result.get("serverInfo", result)

    # -- tool calls ----------------------------------------------------------
    def call_tool(self, tool: str, arguments: dict[str, Any], *,
                  cache: bool = False, use_cache: bool = True,
                  trace: bool = True, agent: str = "triage") -> str:
        """Call one MCP tool and return its text content.

        With ``cache=True`` the result of an identical earlier call is reused
        when ``use_cache`` is on (this is how the demo protects Meko quota).
        Each call is reported as a Sentry ``gen_ai.execute_tool`` span unless
        ``trace=False`` (bookkeeping calls such as ``track_token_usage``).
        """
        args = dict(arguments)
        if "datapack_id" in args and args["datapack_id"] is None:
            args["datapack_id"] = self.datapack_id
        key = _cache_key(tool, args) if cache else ""
        if cache and use_cache and key in self._cache:
            self.stats["cached"] += 1
            text = self._cache[key]
            if trace:
                with tracing.tool_span(agent, tool, args, cache_hit=True) as sp:
                    sp.finish(text)
            return text

        if not trace:
            return self._call_tool(tool, args, cache=cache)
        with tracing.tool_span(agent, tool, args, cache_hit=False) as sp:
            text = self._call_tool(tool, args, cache=cache)
            sp.finish(text)
            return text

    def _call_tool(self, tool: str, args: dict[str, Any], *, cache: bool) -> str:
        key = _cache_key(tool, args) if cache else ""
        result = self._rpc({
            "jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": tool, "arguments": args},
        })
        content = result.get("content") or [{}]
        text = content[0].get("text")
        if text is None:
            text = json.dumps(result, ensure_ascii=False)
        if result.get("isError"):
            self.stats["errors"] += 1
            raise MekoError(f"{tool} error: {text[:500]}")
        self.stats["live"] += 1
        if cache:
            self._cache[key] = text
            if self.persist_cache:
                self._save_cache()
        return text

    def call_json(self, tool: str, arguments: dict[str, Any], *,
                  cache: bool = False, use_cache: bool = True,
                  trace: bool = True, agent: str = "triage") -> dict[str, Any]:
        text = self.call_tool(tool, arguments, cache=cache, use_cache=use_cache,
                              trace=trace, agent=agent)
        try:
            return json.loads(text)
        except ValueError:
            return {"text": text}

    def _save_cache(self) -> None:
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._cache, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.cache_file)


class ProtocolError(RuntimeError):
    pass
