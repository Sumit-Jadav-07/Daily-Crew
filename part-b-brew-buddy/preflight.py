"""Pre-flight checks for Part B.

    python preflight.py --check    verifies setup and that the model slug still exists
    python preflight.py --smoke    sends one real request (spends one API call)

--check makes a single unauthenticated GET to the model catalogue and no
generation calls, so it is safe to run before the API key is added.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

import llm

HERE = Path(__file__).resolve().parent


def _count_kb() -> int:
    return len(list((HERE / "kb").glob("*.md")))


def _count_questions() -> int:
    path = HERE / "eval" / "questions.txt"
    if not path.exists():
        return 0
    return len([line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()])


def _fetch_models() -> list[dict]:
    request = urllib.request.Request(
        f"{llm.BASE_URL}/models", headers={"User-Agent": llm.APP_TITLE}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8")).get("data", [])


def check() -> int:
    print("== Brew Buddy pre-flight ==")
    print(f"repo root   : {llm.REPO_ROOT}")
    print(f"base url    : {llm.BASE_URL}")
    print(f"model       : {llm.MODEL}")

    problems = 0

    env_file = llm.REPO_ROOT / ".env"
    key_present = bool(os.getenv(llm.API_KEY_ENV, "").strip())
    print(f".env file   : {'found' if env_file.exists() else 'MISSING'}")
    print(f"api key     : {'found' if key_present else 'MISSING'}")
    if not env_file.exists() or not key_present:
        problems += 1

    kb_count = _count_kb()
    print(f"kb entries  : {kb_count} (expected 18)")
    if kb_count != 18:
        problems += 1

    utf8_ok = bool(sys.flags.utf8_mode) or os.name != "nt"
    print(f"utf-8 mode  : {'on' if utf8_ok else 'OFF'}")
    if not utf8_ok:
        print("              Windows: run  $env:PYTHONUTF8 = \"1\"  before baseline.py.")
        print("              The starter code opens its output with the locale encoding (cp1252),")
        print("              so any non-ASCII character in an answer crashes the write")
        problems += 1

    question_count = _count_questions()
    print(f"questions   : {question_count} (expected 15)")
    if question_count != 15:
        problems += 1

    print(f"catalogue   : fetching {llm.PROVIDER_NAME} model list ...")
    try:
        models = _fetch_models()
    except Exception as exc:  # noqa: BLE001 - report the network problem plainly
        print(f"catalogue   : FAILED ({type(exc).__name__}: {exc})")
        problems += 1
    else:
        match = next((m for m in models if m.get("id") == llm.MODEL), None)
        print(f"catalogue   : {len(models)} models listed")
        if match is None:
            print("model check : NOT FOUND - the slug may have been renamed or retired")
            problems += 1
        else:
            pricing = match.get("pricing", {})
            print(f"model check : found (context {match.get('context_length')})")
            print(
                "pricing     : "
                f"prompt={pricing.get('prompt')} completion={pricing.get('completion')} per token"
            )

    print()
    if problems:
        print(f"RESULT: {problems} problem(s). Fix them before running the baseline.")
        return 1
    print("RESULT: ready. Next: python preflight.py --smoke")
    return 0


def smoke() -> int:
    print("Sending one small request (this spends one API call) ...")
    try:
        result = llm.complete("You are a terse assistant.", "Reply with exactly: brew buddy ready")
    except Exception as exc:  # noqa: BLE001 - show the real reason, do not hide it
        print(f"FAILED: {type(exc).__name__}: {exc}")
        return 1

    print(
        f"ok  model={result.model}  prompt_tokens={result.prompt_tokens}  "
        f"completion_tokens={result.completion_tokens}  latency={result.latency_s}s"
    )
    print(f"text: {result.text[:200]}")
    if result.truncated:
        print("warning: the response hit the token cap")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] in {"-h", "--help"}:
        print(__doc__)
        raise SystemExit(0)
    if args[0] == "--check":
        raise SystemExit(check())
    if args[0] == "--smoke":
        raise SystemExit(smoke())
    print(f"unknown option: {args[0]}")
    raise SystemExit(2)
