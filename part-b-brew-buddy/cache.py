"""Answer cache for questions that have been asked before.

Retrieval and skip-LLM both help a *first* question. This helps a *repeated*
one: the same question, asked again, is answered from disk with no model call
and no tokens.

Scope, stated plainly: on the 15-question eval set every question is unique, so
this cache saves **nothing** on that run. Its value is proportional to how often
real support traffic repeats itself, which the eval set cannot show. It is here
because it is the third technique in the plan and because a support inbox does
repeat, not because it flatters the numbers.

A cached answer is only served when the configuration that produced it still
matches. An answer generated with a different model, prompt or retrieval rules
is not the same answer, and serving it would quietly mix two experiments.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
CACHE_PATH = HERE / "cache" / "answers.json"


def normalise(question: str) -> str:
    """Lowercase, strip punctuation, collapse spaces.

    So "How do I make cold brew?" and "how do i make cold brew" are one entry.
    Word order is kept: "refund for a leak" and "leak for a refund" are close
    enough that a human would call them the same, but rewriting queries is a
    much bigger promise than this cache needs to make.
    """
    return " ".join(re.findall(r"[a-z0-9]+", question.lower()))


def key(question: str) -> str:
    return hashlib.sha256(normalise(question).encode("utf-8")).hexdigest()[:16]


def _load() -> dict[str, Any]:
    if not CACHE_PATH.exists():
        return {}
    try:
        payload = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        # A corrupt cache is not worth crashing a run over. Treat it as empty;
        # the next write replaces it.
        return {}
    return payload if isinstance(payload, dict) else {}


def _save(entries: dict[str, Any]) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(
        json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def get(question: str, config: str) -> dict[str, Any] | None:
    """Return the stored entry, but only if it was made with this exact config."""
    entry = _load().get(key(question))
    if not isinstance(entry, dict):
        return None
    if entry.get("config") != config:
        return None
    if not entry.get("answer"):
        return None
    return entry


def put(question: str, config: str, entry: dict[str, Any]) -> None:
    entries = _load()
    entries[key(question)] = {
        **entry,
        "question": question,
        "config": config,
        "cached_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    _save(entries)


def size() -> int:
    return len(_load())
