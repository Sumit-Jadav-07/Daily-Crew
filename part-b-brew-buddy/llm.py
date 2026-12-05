"""Single provider client for Brew Buddy.

Both baseline.py and improved.py call this module, so the model and the
generation settings cannot drift apart between the two runs. That is the
whole point: a cheaper version is only meaningful if it was measured against
the same model, with the same temperature, the same token cap and the same
prompt contract.

This module only talks to the provider. Setup verification lives in
preflight.py, which imports the constants below so it can never check a
different model than the one actually used.
"""

from __future__ import annotations

import json
import os
import random
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# --------------------------------------------------------------------------
# Frozen configuration — the single source of truth.
# --------------------------------------------------------------------------

BASE_URL = "https://integrate.api.nvidia.com/v1"
MODEL = "nvidia/nemotron-3-ultra-550b-a55b"
PROVIDER_NAME = "NVIDIA"
API_KEY_ENV = "NVIDIA_API_KEY"

# Why this host and not OpenRouter: OpenRouter serves the *same* model slug but
# caps free requests at 50/day, which killed a run mid-way through. NVIDIA is
# the model's own publisher and serves it without a daily cap. This is the same
# model, not a substitute — verified by identical prompt_tokens on the same
# prompt (Q03 313, Q06 329, Q14 317 on both hosts). Any change to BASE_URL or
# MODEL invalidates the resume check, which is intended: results from two
# configurations must never be mixed into one file.

TEMPERATURE = 0.0
TOP_P = 1.0
MAX_TOKENS = 400

TIMEOUT_S = 60.0
MAX_RETRIES = 5
RETRY_BASE_DELAY_S = 2.0
RETRY_MAX_DELAY_S = 30.0
REQUEST_DELAY_S = 1.5  # free tier: keep calls apart

APP_TITLE = "Daily Brew - Brew Buddy"
APP_URL = "https://dailybrew.example"

REPO_ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = Path(__file__).resolve().parent / "logs" / "calls.jsonl"

load_dotenv(REPO_ROOT / ".env")

RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}
FATAL_STATUS = {401, 402}

_client = None
_last_request_at = 0.0


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------


class LLMError(RuntimeError):
    """One call failed. The caller records the question as failed and moves on."""

    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class LLMConfigError(RuntimeError):
    """Something that should stop the whole run: bad key, no credits, bad model."""


class LLMUsageError(RuntimeError):
    """The provider returned no token usage. We never store fake zeros."""


# --------------------------------------------------------------------------
# Result
# --------------------------------------------------------------------------


@dataclass
class LLMResult:
    text: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    finish_reason: str | None
    model: str
    latency_s: float
    attempts: int
    truncated: bool

    def as_metadata(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "finish_reason": self.finish_reason,
            "latency_s": self.latency_s,
            "attempts": self.attempts,
            "truncated": self.truncated,
        }


def settings() -> dict[str, Any]:
    """Frozen generation settings, recorded with every run for the fairness check."""
    return {
        "model": MODEL,
        "base_url": BASE_URL,
        "temperature": TEMPERATURE,
        "top_p": TOP_P,
        "max_tokens": MAX_TOKENS,
        "timeout_s": TIMEOUT_S,
    }


# --------------------------------------------------------------------------
# Client, throttling, logging
# --------------------------------------------------------------------------


def _get_client():
    global _client
    if _client is not None:
        return _client

    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover - setup problem, not logic
        raise LLMConfigError(
            "The 'openai' package is not installed. Run: pip install -r requirements.txt"
        ) from exc

    api_key = os.getenv(API_KEY_ENV, "").strip()
    if not api_key:
        raise LLMConfigError(
            f"{API_KEY_ENV} is not set. Copy .env.example to .env at the repo root "
            "and add your key."
        )

    # The Referer/X-Title headers are OpenRouter attribution. Other providers
    # ignore them, but sending them to a host that never asked for them is noise.
    headers = (
        {"HTTP-Referer": APP_URL, "X-Title": APP_TITLE}
        if "openrouter" in BASE_URL
        else {}
    )

    _client = OpenAI(
        base_url=BASE_URL,
        api_key=api_key,
        timeout=TIMEOUT_S,
        max_retries=0,  # retries are handled below so they can be logged
        default_headers=headers,
    )
    return _client


def _throttle() -> None:
    """Keep sequential calls at least REQUEST_DELAY_S apart."""
    global _last_request_at
    if REQUEST_DELAY_S <= 0:
        return
    wait = REQUEST_DELAY_S - (time.monotonic() - _last_request_at)
    if wait > 0:
        time.sleep(wait)
    _last_request_at = time.monotonic()


def _log(entry: dict[str, Any]) -> None:
    """Append one line per attempt. This file is committed as measurement evidence."""
    entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), **entry}
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _status_of(exc: Exception) -> int | None:
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    return status if isinstance(status, int) else None


def _is_transient(exc: Exception) -> bool:
    """Timeouts and connection drops have no HTTP status but are worth retrying."""
    try:
        import openai
    except ImportError:  # pragma: no cover
        return False
    return isinstance(
        exc,
        (
            openai.APITimeoutError,
            openai.APIConnectionError,
            openai.RateLimitError,
            openai.InternalServerError,
        ),
    )


def _is_daily_quota(exc: Exception) -> bool:
    """A per-day cap cannot recover inside a retry loop.

    OpenRouter returns 429 for both "slow down" and "you have used today's free
    requests". The first is worth retrying in seconds; the second will still be
    true tomorrow. Retrying it just burns the wall clock and fills the log.
    """
    text = str(exc).lower()
    return "per-day" in text or "per day" in text or "daily limit" in text


def _retry_after(exc: Exception) -> float | None:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if not headers:
        return None
    raw = headers.get("retry-after")
    if raw is None:
        return None
    try:
        return max(0.0, min(float(raw), 90.0))
    except (TypeError, ValueError):
        return None


def _sleep_before_retry(attempt: int, retry_after: float | None) -> None:
    delay = min(RETRY_BASE_DELAY_S * (2 ** (attempt - 1)), RETRY_MAX_DELAY_S)
    delay += random.uniform(0, 0.5)  # jitter so retries do not sync up
    if retry_after is not None:
        delay = max(delay, retry_after) + random.uniform(0, 0.5)
    time.sleep(delay)


# --------------------------------------------------------------------------
# The call
# --------------------------------------------------------------------------


def complete(system: str, user: str) -> LLMResult:
    """One question, with retries. Raises LLMConfigError for run-stopping problems."""
    client = _get_client()
    attempt = 0
    usage_retry_used = False
    last_error: Exception | None = None

    while attempt < MAX_RETRIES:
        attempt += 1
        _throttle()
        started = time.monotonic()

        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=TEMPERATURE,
                top_p=TOP_P,
                max_tokens=MAX_TOKENS,
                stream=False,
            )
        except Exception as exc:  # noqa: BLE001 - classified immediately below
            elapsed = round(time.monotonic() - started, 3)
            status = _status_of(exc)
            _log(
                {
                    "attempt": attempt,
                    "model": MODEL,
                    "status": status or "error",
                    "latency_s": elapsed,
                    "error": f"{type(exc).__name__}: {exc}"[:300],
                }
            )

            if status in FATAL_STATUS:
                if status == 401:
                    raise LLMConfigError(
                        f"{PROVIDER_NAME} rejected the API key (401). "
                        f"Check {API_KEY_ENV} in .env."
                    ) from exc
                raise LLMConfigError(
                    f"{PROVIDER_NAME} reports no credits on this account (402)."
                ) from exc

            if status == 404:
                raise LLMConfigError(
                    f"Model '{MODEL}' was not found on {PROVIDER_NAME} (404). "
                    "Run 'python preflight.py --check' to confirm the slug is still served."
                ) from exc

            if status == 403:
                # Content moderation or a provider block: this question is done, the run is not.
                raise LLMError("Request was blocked (403).", status_code=403) from exc

            if status == 429 and _is_daily_quota(exc):
                # Run-stopping, not retryable: every remaining question would fail the same way.
                # The old wording claimed "no results file was written", which was true only
                # for baseline.py. improved.py saves each answer as it completes, so that
                # sentence would have told the reader their finished work was gone.
                raise LLMConfigError(
                    f"{PROVIDER_NAME} reports the daily request quota is exhausted (429). "
                    "Retrying cannot fix it. Answers already completed are saved; re-running "
                    "resumes from them instead of starting over."
                ) from exc

            retryable = status in RETRYABLE_STATUS if status else _is_transient(exc)
            if not retryable:
                raise LLMError(str(exc), status_code=status) from exc

            last_error = exc
            _sleep_before_retry(attempt, _retry_after(exc))
            continue

        elapsed = round(time.monotonic() - started, 3)
        choice = response.choices[0] if response.choices else None
        text = (choice.message.content or "").strip() if choice is not None else ""
        finish_reason = choice.finish_reason if choice is not None else None
        usage = getattr(response, "usage", None)

        usage_ok = (
            usage is not None
            and getattr(usage, "prompt_tokens", None) is not None
            and getattr(usage, "completion_tokens", None) is not None
        )

        if not usage_ok:
            _log(
                {
                    "attempt": attempt,
                    "model": getattr(response, "model", MODEL),
                    "status": "usage_missing",
                    "latency_s": elapsed,
                    "error": "response contained no token usage",
                }
            )
            if not usage_retry_used:
                usage_retry_used = True
                _sleep_before_retry(attempt, None)
                continue
            raise LLMUsageError(
                "The provider returned no token usage twice. Refusing to store fake zeros."
            )

        if not text:
            _log(
                {
                    "attempt": attempt,
                    "model": getattr(response, "model", MODEL),
                    "status": "empty_content",
                    "prompt_tokens": usage.prompt_tokens,
                    "completion_tokens": usage.completion_tokens,
                    "latency_s": elapsed,
                    "finish_reason": finish_reason,
                }
            )
            if attempt < MAX_RETRIES:
                _sleep_before_retry(attempt, None)
                continue
            raise LLMError("Model returned empty content on every attempt.")

        result = LLMResult(
            text=text,
            prompt_tokens=int(usage.prompt_tokens),
            completion_tokens=int(usage.completion_tokens),
            total_tokens=int(getattr(usage, "total_tokens", 0) or 0),
            finish_reason=finish_reason,
            model=getattr(response, "model", MODEL) or MODEL,
            latency_s=elapsed,
            attempts=attempt,
            truncated=finish_reason == "length",
        )
        _log(
            {
                "attempt": attempt,
                "model": result.model,
                "status": "ok",
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
                "latency_s": result.latency_s,
                "finish_reason": result.finish_reason,
                "truncated": result.truncated,
            }
        )
        return result

    raise LLMError(
        f"Gave up after {MAX_RETRIES} attempts. Last error: {type(last_error).__name__}: {last_error}"
    )


def call_llm(system: str, user: str) -> tuple[str, int, int]:
    """The contract the starter baseline expects: (answer, input_tokens, output_tokens)."""
    result = complete(system, user)
    return result.text, result.prompt_tokens, result.completion_tokens
