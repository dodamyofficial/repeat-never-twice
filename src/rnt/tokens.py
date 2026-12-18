"""A deterministic proxy tokenizer for mixed Korean / English text.

We cannot ship a paid tokenizer model, so we count tokens with a transparent
rule that tracks a BPE tokenizer closely enough for *comparison*:

* each Hangul syllable            -> 1 token   (Korean is ~1.5-2.5 chars per token)
* each ASCII/digit word chunk     -> ceil(len / 4) tokens
* each other non-space character  -> 0.5 token (punctuation, brackets, emoji...)

The same function is used for both arms of the benchmark, so the *relative*
token saving is what matters and it is reproducible to the token.
"""
from __future__ import annotations

import math
import re

_HANGUL_RE = re.compile(r"[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f]")
_ASCII_WORD_RE = re.compile(r"[A-Za-z0-9_]+")
_OTHER_RE = re.compile(r"[^\sA-Za-z0-9_\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f]")


def estimate_tokens(text: str) -> int:
    """Return the proxy token count of ``text``."""
    if not text:
        return 0
    hangul = len(_HANGUL_RE.findall(text))
    ascii_tokens = sum(math.ceil(len(w) / 4) for w in _ASCII_WORD_RE.findall(text))
    other = math.ceil(len(_OTHER_RE.findall(text)) * 0.5)
    return hangul + ascii_tokens + other


def estimate_messages_tokens(parts: list[str]) -> int:
    """Tokens for a chat prompt: 4 tokens of role framing per message part."""
    return sum(estimate_tokens(p) + 4 for p in parts)
