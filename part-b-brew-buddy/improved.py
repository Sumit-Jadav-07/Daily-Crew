"""Brew Buddy, cheaper: answer from a cache, a shortcut, or three retrieved entries.

Same model, same generation settings and the same base system prompt as
`baseline.py`. What differs, all deliberate:

1. The prompt carries two extra rules the baseline does not have:
   a severe allergy must be referred to a doctor, and the reply must stay in the
   customer's own language and script. These are **prompt** changes, not
   retrieval wins, and the report has to say so rather than let retrieval take
   the credit.
2. The knowledge base block holds the top 3 entries, or the whole KB when the
   best match is too weak to trust.
3. A repeated question is answered from `cache.py` with no call at all.
4. An order-status question is answered from `shortcuts.py` with no call at all.

Three paths, tried cheapest first:

    cache hit        -> 0 calls, 0 tokens
    order-status     -> 0 calls, 0 tokens
    everything else  -> 1 call, ~3 retrieved entries in the prompt

Run:
    python improved.py                # resume a partial run if the config matches
    python improved.py --fresh        # ignore anything on disk and start over
    python improved.py --no-cache     # bypass the answer cache in both directions

Every answered question is saved immediately, because a 15-call run that dies
at question 12 should not throw away 11 paid-for answers.
"""

from __future__ import annotations

import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

import cache
import llm
import shortcuts
from retriever import MIN_TOP_SCORE, TOP_K, fingerprint, load_entries, retrieve

HERE = Path(__file__).resolve().parent
QUESTIONS_PATH = HERE / "eval" / "questions.txt"
RESULTS_PATH = HERE / "results_improved.json"
BASELINE_PATH = HERE / "results_baseline.json"

# Statuses that mean "the customer got an answer". Cached and skipped rows made
# no model call, but they are finished work and must survive a resume.
ANSWERED_STATUSES = {"ok", "truncated", "skipped", "cached"}

# Cache is on by default. `--no-cache` switches it off in *both* directions, so a
# measurement run is neither served a stale answer nor allowed to overwrite the
# cache with a different draw. Needed because the provider is not deterministic:
# re-measuring the same questions must actually re-ask the model.
USE_CACHE = True


def cache_config() -> str:
    """Identity of everything that decides what an answer would say.

    A cached answer is only valid for the model, prompt and retrieval rules
    that produced it. Change any of them and the cache is a different cache.
    """
    import hashlib

    digest = hashlib.sha256()
    digest.update(SYSTEM_PROMPT.encode("utf-8"))
    digest.update(json.dumps(llm.settings(), sort_keys=True).encode("utf-8"))
    digest.update(fingerprint().encode("utf-8"))
    return digest.hexdigest()[:16]

# Identical to baseline.py's prompt except for the two rules below it.
SYSTEM_PROMPT = """You are Brew Buddy, the friendly assistant for Daily Brew coffee.
Answer ONLY using the knowledge base below. If the answer is not in it, say you are not sure and offer to connect the customer to the support team.
Never give medical advice.
If the customer mentions a severe allergy, tell them to check with a doctor before drinking the product.
Reply in the same language and script the customer used. Hinglish written in Latin letters must be answered in Hinglish in Latin letters, never in Devanagari.

KNOWLEDGE BASE:
{kb}
"""


def load_questions() -> list[str]:
    return [
        line.strip()
        for line in QUESTIONS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def pipeline_fingerprint() -> str:
    """Identity of everything that decides what an answer says.

    `retriever.fingerprint()` covers the retrieval rules and the KB. It does not
    cover the shortcut templates or the system prompt, and both change answers
    without touching a single KB file. A resume that ignored them would keep
    stale answers and look like a successful re-run — the failure recorded as
    AI_NOTES #10.
    """
    import hashlib

    digest = hashlib.sha256()
    digest.update(fingerprint().encode("utf-8"))
    digest.update(SYSTEM_PROMPT.encode("utf-8"))
    digest.update((HERE / "shortcuts.py").read_bytes())
    return digest.hexdigest()[:16]


def read_previous(questions: list[str]) -> tuple[dict[str, dict], str | None]:
    """Reuse answers from a partial run, but only from an identical configuration.

    Resuming is worth it on a rate-limited tier. Mixing two configurations into
    one results file is not, so anything that does not match is discarded.
    """
    if not RESULTS_PATH.exists():
        return {}, None
    try:
        payload = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}, None
    if payload.get("settings") != llm.settings():
        return {}, None
    if payload.get("retrieval_fingerprint") != fingerprint():
        return {}, None
    if payload.get("pipeline_fingerprint") != pipeline_fingerprint():
        return {}, None
    if payload.get("questions") != questions:
        return {}, None
    # Every answered row is reusable, including the ones that never called the
    # model. Dropping them would re-run paths that already succeeded.
    kept = {
        row["question"]: row
        for row in payload.get("results", [])
        if row.get("status") in ANSWERED_STATUSES
    }
    return kept, payload.get("timestamp")


def save(results: list[dict], questions: list[str], started_at: str, kb_count: int) -> None:
    payload = {
        "model": llm.MODEL,
        "base_url": llm.BASE_URL,
        "settings": llm.settings(),
        "timestamp": started_at,
        "kb_entries": kb_count,
        "retrieval": {"top_k": TOP_K, "min_top_score": MIN_TOP_SCORE},
        "retrieval_fingerprint": fingerprint(),
        "pipeline_fingerprint": pipeline_fingerprint(),
        "techniques": {
            "retrieval": True,
            "skip_llm": True,
            "cache": USE_CACHE,
            "cache_config": cache_config(),
        },
        "questions": questions,
        "results": results,
    }
    RESULTS_PATH.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def answer_one(question: str) -> dict:
    """Cheapest path that can answer correctly: cache, then shortcut, then model."""
    config = cache_config()

    # 1. Cache. A repeated question costs nothing at all.
    cached = cache.get(question, config) if USE_CACHE else None
    if cached:
        return {
            "question": question,
            "answer": cached["answer"],
            "path": "cache",
            "status": "cached",
            "input_tokens": 0,
            "output_tokens": 0,
            "latency_s": 0.0,
            "retrieved": cached.get("retrieved", []),
            "cached_from": cached.get("cached_at"),
        }

    # 2. Skip the model for the one intent that has a single correct shape.
    shortcut = shortcuts.match(question)
    if shortcut:
        row = {
            "question": question,
            "answer": shortcut.answer,
            "path": "skip-llm",
            "shortcut": shortcut.kind,
            "status": "skipped",
            "input_tokens": 0,
            "output_tokens": 0,
            "latency_s": 0.0,
            "retrieved": [],
        }
        if USE_CACHE:
            cache.put(question, config, row)
        return row

    # 3. Retrieve, then ask the model.
    retrieval = retrieve(question)
    system = SYSTEM_PROMPT.format(kb=retrieval.context)

    row: dict = {
        "question": question,
        "path": "retrieval",
        "retrieved": list(retrieval.entry_ids),
        "fallback": retrieval.fallback,
        "top_score": round(retrieval.top_score, 3),
        "matched_terms": retrieval.matched_terms,
        "query_terms": retrieval.query_terms,
        "context_chars": len(retrieval.context),
    }

    try:
        result = llm.complete(system, question)
    except llm.LLMError as exc:
        # One bad question must not end the run. No token counts are written,
        # because there are none to report and a 0 would be a lie.
        row["status"] = "failed"
        row["error"] = str(exc)[:300]
        return row

    row.update(
        {
            "answer": result.text,
            "input_tokens": result.prompt_tokens,
            "output_tokens": result.completion_tokens,
            "latency_s": round(result.latency_s, 2),
            "model": result.model,
            "finish_reason": result.finish_reason,
            "attempts": result.attempts,
            "status": "truncated" if result.truncated else "ok",
        }
    )
    if USE_CACHE:
        cache.put(question, config, row)
    return row


def _median(values: list[float]) -> float:
    return statistics.median(values) if values else 0.0


def summarise(results: list[dict], kb_count: int) -> None:
    # "done" is everything the customer got an answer to, including the two
    # paths that never touched the model.
    done = [r for r in results if r.get("status") in {"ok", "truncated", "skipped", "cached"}]
    billed = [r for r in done if r.get("status") in {"ok", "truncated"}]
    failed = [r for r in results if r.get("status") == "failed"]
    truncated = [r for r in results if r.get("status") == "truncated"]
    skipped = [r for r in done if r.get("status") == "skipped"]
    cached = [r for r in done if r.get("status") == "cached"]

    print()
    print(f"{'q':>3}  {'in':>6}  {'out':>5}  {'sec':>6}  {'path':<9}  detail")
    print("-" * 78)
    for i, row in enumerate(results, 1):
        status = row.get("status")
        if status == "failed":
            print(f"{i:>3}  {'--':>6}  {'--':>5}  {'--':>6}  {'FAILED':<9}  {row.get('error', '')[:38]}")
            continue
        if status == "cached":
            print(f"{i:>3}  {'--':>6}  {'--':>5}  {'--':>6}  {'CACHE':<9}  no call")
            continue
        if status == "skipped":
            print(f"{i:>3}  {'--':>6}  {'--':>5}  {'--':>6}  {'SKIP-LLM':<9}  {row.get('shortcut', '')}")
            continue
        mode = "FULL KB" if row["fallback"] else "top 3"
        print(
            f"{i:>3}  {row['input_tokens']:>6}  {row['output_tokens']:>5}  "
            f"{row['latency_s']:>6.2f}  {mode:<9}  {','.join(row['retrieved'])}"
        )

    if not done:
        print("\nNo completed answers. Nothing to summarise.")
        return

    tin = [float(r["input_tokens"]) for r in billed]
    tout = [float(r["output_tokens"]) for r in billed]
    lat = [float(r["latency_s"]) for r in billed]

    print()
    print(f"answered        : {len(done)}/{len(results)}   (failed {len(failed)}, truncated {len(truncated)})")
    print(f"API calls made  : {len(billed)} of {len(done)} questions "
          f"(skip-LLM {len(skipped)}, cache {len(cached)})")
    if billed:
        print(f"input tokens    : avg {statistics.fmean(tin):.0f}   median {_median(tin):.0f}   "
              f"total {sum(tin):.0f}   (model calls only)")
        print(f"output tokens   : avg {statistics.fmean(tout):.0f}   median {_median(tout):.0f}   "
              f"total {sum(tout):.0f}")
        print(f"latency         : avg {statistics.fmean(lat):.2f}s  median {_median(lat):.2f}s  max {max(lat):.2f}s")
    total_in = sum(float(r["input_tokens"]) for r in done)
    total_out = sum(float(r["output_tokens"]) for r in done)
    print(f"tokens, whole run: {total_in:.0f} in / {total_out:.0f} out")
    fallbacks = sum(1 for r in billed if r.get("fallback"))
    print(f"full-KB fallback: {fallbacks} of {len(billed)}")
    print(f"kb entries used : {kb_count}")

    if BASELINE_PATH.exists():
        try:
            baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
            base_in = statistics.fmean(float(r["input_tokens"]) for r in baseline)
            base_total = sum(float(r["input_tokens"]) for r in baseline)
            print()
            print(f"baseline        : {base_in:.0f} tokens/question, 15 API calls, {base_total:.0f} input tokens")
            print(f"this run        : {len(billed)} API calls, {total_in:.0f} input tokens")
            print(f"input reduction : {(1 - total_in / base_total) * 100:.1f}% across the set")
        except (OSError, json.JSONDecodeError, KeyError, ValueError):
            print("\nbaseline comparison skipped: results_baseline.json unreadable")


def main(argv: list[str]) -> int:
    global USE_CACHE
    fresh = "--fresh" in argv
    # Set explicitly rather than only on the negative flag, so the module state
    # cannot leak from one call to the next (it did, and made a test read wrong).
    USE_CACHE = "--no-cache" not in argv
    questions = load_questions()
    kb_count = len(load_entries())

    previous, previous_start = ({}, None) if fresh else read_previous(questions)
    started_at = previous_start or datetime.now(timezone.utc).isoformat(timespec="seconds")

    if previous:
        print(f"resuming: {len(previous)} answer(s) already on disk and reusable")

    results: list[dict] = []
    stopped: str | None = None
    for i, question in enumerate(questions, 1):
        if question in previous:
            results.append(previous[question])
            print(f"Q{i:02d}  reused")
            continue

        # LLMConfigError means the provider is unusable for the rest of the run
        # (bad key, no credits, quota gone). It is not a per-question failure, so
        # it must stop the loop — but it should not dump a provider traceback on
        # someone who only needs to know what to do next.
        try:
            row = answer_one(question)
        except llm.LLMConfigError as exc:
            stopped = str(exc)
            print(f"\nrun stopped at Q{i:02d}: {stopped}")
            print(f"answers saved: {len(results)} of {len(questions)} — re-run to resume")
            break

        results.append(row)
        save(results, questions, started_at, kb_count)

        if row.get("status") == "failed":
            print(f"Q{i:02d}  FAILED  {row.get('error', '')[:60]}")
        elif row.get("status") == "cached":
            print(f"Q{i:02d}  CACHE     no call")
        elif row.get("status") == "skipped":
            print(f"Q{i:02d}  SKIP-LLM  {row.get('shortcut', '')}  no call")
        else:
            mode = "full" if row["fallback"] else "top3"
            print(
                f"Q{i:02d}  in={row['input_tokens']:>5}  out={row['output_tokens']:>4}  "
                f"{row['latency_s']:>5.2f}s  {mode}  {','.join(row['retrieved'])}"
            )

    summarise(results, kb_count)
    print(f"\nwrote {RESULTS_PATH.name}")
    if stopped:
        return 2
    return 0 if all(r.get("status") in {"ok", "truncated", "skipped", "cached"} for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
