"""Build the four-stage comparison from measured files, not from memory.

    baseline   full KB, no techniques        results_baseline.json
    retrieval  top-3 KB entries              logs/results_improved_retrieval_only.json
    full1      retrieval + skip-LLM + cache  logs/results_improved_full_run1.json
    full2      same config, second draw      logs/results_improved_full_run2.json

The two `full` columns are not a mistake. This provider is not deterministic:
at temperature 0.0 it returned different text for 12 of 13 identical prompts,
and one question (Q09) flipped GOOD -> BAD -> GOOD across three runs. A single
quality number would therefore be luck dressed up as measurement. Both draws are
reported, and the variance is stated rather than hidden.

Every number is summed or averaged from those files plus the hand verdicts in
eval/scores.csv. Nothing is typed in by hand, so the table cannot drift from
the evidence.

Token averages are computed over **model calls only**. A cached or skipped
question made no call and produced no tokens; including its zero in the average
would silently flatter every stage that uses those techniques. API calls are
reported separately, because that is the number those techniques actually cut.

Run:
    python report.py
"""

from __future__ import annotations

import csv
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASELINE_PATH = HERE / "results_baseline.json"
RETRIEVAL_PATH = HERE / "logs" / "results_improved_retrieval_only.json"
FULL1_PATH = HERE / "logs" / "results_improved_full_run1.json"
FULL2_PATH = HERE / "logs" / "results_improved_full_run2.json"
SCORES_PATH = HERE / "eval" / "scores.csv"

# baseline.py is frozen and records only question/answer/tokens/latency, so the
# host and model it used are not in its results file. They are taken from
# logs/calls.jsonl, where every attempt is logged with its model. Stated here
# rather than silently guessed, because the runs used different hosts.
BASELINE_HOST = "https://openrouter.ai/api/v1"
BASELINE_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"

RULE = "=" * 82
THIN = "-" * 82

MODEL_STATUSES = {"ok", "truncated"}
ANSWERED_STATUSES = {"ok", "truncated", "skipped", "cached"}


def load_baseline() -> tuple[list[dict], dict]:
    """The starter code writes a bare list; keep that shape as given."""
    rows = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    return rows, {"model": BASELINE_MODEL, "base_url": BASELINE_HOST, "source": "logs/calls.jsonl"}


def load_improved(path: Path) -> tuple[list[dict], dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload["results"], payload


def load_scores() -> dict[tuple[str, int], dict[str, str]]:
    if not SCORES_PATH.exists():
        raise SystemExit(f"missing {SCORES_PATH} - no verdicts to report")
    scores: dict[tuple[str, int], dict[str, str]] = {}
    with SCORES_PATH.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            scores[(row["version"].strip(), int(row["q"]))] = {
                "verdict": row["verdict"].strip().upper(),
                "note": row.get("note", "").strip(),
            }
    return scores


def counts(rows: list[dict]) -> dict[str, int]:
    return {
        "answered": sum(1 for r in rows if r.get("status", "ok") in ANSWERED_STATUSES),
        "calls": sum(1 for r in rows if r.get("status", "ok") in MODEL_STATUSES),
        "skipped": sum(1 for r in rows if r.get("status") == "skipped"),
        "cached": sum(1 for r in rows if r.get("status") == "cached"),
        "failed": sum(1 for r in rows if r.get("status") == "failed"),
    }


def tokens(rows: list[dict], key: str) -> tuple[float, float, float]:
    """Average and median per model call, plus the total across the whole run."""
    billed = [float(r[key]) for r in rows if r.get("status", "ok") in MODEL_STATUSES]
    total = sum(float(r.get(key, 0) or 0) for r in rows if r.get("status") != "failed")
    if not billed:
        return 0.0, 0.0, total
    return statistics.fmean(billed), statistics.median(billed), total


def latency(rows: list[dict]) -> tuple[float, float, float]:
    values = [float(r["latency_s"]) for r in rows if r.get("status", "ok") in MODEL_STATUSES]
    if not values:
        return 0.0, 0.0, 0.0
    return statistics.fmean(values), statistics.median(values), max(values)


def score(scores: dict, version: str, n: int) -> tuple[int, int, int]:
    good = bad = unscored = 0
    for q in range(1, n + 1):
        entry = scores.get((version, q))
        if not entry:
            unscored += 1
        elif entry["verdict"] == "GOOD":
            good += 1
        else:
            bad += 1
    return good, bad, unscored


def main() -> int:
    baseline, base_meta = load_baseline()
    for path in (RETRIEVAL_PATH, FULL1_PATH, FULL2_PATH):
        if not path.exists():
            raise SystemExit(f"missing {path} - archive that run before building the table")
    retrieval, ret_meta = load_improved(RETRIEVAL_PATH)
    full1, full1_meta = load_improved(FULL1_PATH)
    full2, full2_meta = load_improved(FULL2_PATH)
    scores = load_scores()

    stages = [
        ("baseline", baseline, base_meta),
        ("retrieval", retrieval, ret_meta),
        ("full1", full1, full1_meta),
        ("full2", full2, full2_meta),
    ]

    print(RULE)
    print("DAILY BREW / BREW BUDDY - baseline vs retrieval vs full (two draws)")
    print(RULE)

    print("\nWhat each stage is")
    print(THIN)
    print("  baseline   full KB in the prompt, no other technique")
    print("  retrieval  top-3 KB entries, or full KB when the match is weak")
    print("  full1      retrieval + skip-LLM for order status + answer cache")
    print("  full2      same config as full1, run again - a second draw, not a fix")

    # ------------------------------------------------------------- provenance
    print("\nProvenance (from the files themselves)")
    print(THIN)
    for name, rows, meta in stages:
        print(f"  {name:<10} model {meta.get('model')}")
        print(f"  {'':<10} host  {meta.get('base_url')}")
        techniques = meta.get("techniques")
        if techniques:
            used = [k for k in ("retrieval", "skip_llm", "cache") if techniques.get(k)]
            print(f"  {'':<10} uses  {', '.join(used)}")
        print(f"  {'':<10} n     {len(rows)} rows, run {meta.get('timestamp', 'n/a')}")
    if full1_meta.get("timestamp") == full2_meta.get("timestamp"):
        print("\n  WARNING: full1 and full2 point at the same file - the second draw is missing.")

    settings = full2_meta.get("settings", {})
    print("\n  Generation settings (frozen in llm.py, identical for every stage)")
    print(
        f"    temperature={settings.get('temperature')}  top_p={settings.get('top_p')}  "
        f"max_tokens={settings.get('max_tokens')}"
    )

    # ------------------------------------------------------------------ table
    rows_out: list[tuple[str, list[str]]] = []

    def add(label: str, values: list[str]) -> None:
        rows_out.append((label, values))

    good_bad = [score(scores, name, len(rows)) for name, rows, _ in stages]
    add("answers GOOD / BAD", [f"{g} / {b}" for g, b, _ in good_bad])

    cnt = [counts(rows) for _, rows, _ in stages]
    add("API calls", [str(c["calls"]) for c in cnt])
    add("  skipped / cached", [f"{c['skipped']} / {c['cached']}" for c in cnt])

    tin = [tokens(rows, "input_tokens") for _, rows, _ in stages]
    tout = [tokens(rows, "output_tokens") for _, rows, _ in stages]
    add("input tokens / call", [f"{a:.0f}" for a, _, _ in tin])
    add("input tokens median", [f"{m:.0f}" for _, m, _ in tin])
    add("input tokens total", [f"{t:.0f}" for _, _, t in tin])
    add("output tokens / call", [f"{a:.0f}" for a, _, _ in tout])
    add("output tokens total", [f"{t:.0f}" for _, _, t in tout])

    lat = [latency(rows) for _, rows, _ in stages]
    add("latency avg", [f"{a:.2f}s" for a, _, _ in lat])
    add("latency median", [f"{m:.2f}s" for _, m, _ in lat])
    add("latency max", [f"{x:.2f}s" for _, _, x in lat])

    width = 24
    col = 12
    print()
    print(f"  {'metric':<{width}}" + "".join(f"{n:>{col}}" for n, _, _ in stages))
    print(THIN)
    for label, values in rows_out:
        print(f"  {label:<{width}}" + "".join(f"{v:>{col}}" for v in values))

    # ------------------------------------------------------------- per question
    print("\nPer question  (input tokens per model call; skip = no call)")
    print(THIN)
    print(f"  {'q':>3}  " + "".join(f"{n:>{col}}" for n, _, _ in stages) + "   verdicts")
    for q in range(1, max(len(r) for _, r, _ in stages) + 1):
        cells = []
        for _, rows, _ in stages:
            row = rows[q - 1] if q <= len(rows) else None
            if row is None:
                cells.append("--")
            elif row.get("status") == "cached":
                cells.append("cache")
            elif row.get("status") == "skipped":
                cells.append("skip")
            elif row.get("status") == "failed":
                cells.append("FAIL")
            else:
                cells.append(str(row["input_tokens"]))
        verdicts = "/".join(
            scores.get((name, q), {}).get("verdict", "-")[0] for name, _, _ in stages
        )
        print(f"  {q:>3}  " + "".join(f"{c:>{col}}" for c in cells) + f"   {verdicts}")

    # --------------------------------------------------------- verdict changes
    print("\nVerdict changes")
    print(THIN)
    pairs = (
        ("baseline", "retrieval"),
        ("retrieval", "full1"),
        ("retrieval", "full2"),
        ("full1", "full2"),
    )
    for prev, cur in pairs:
        lost = [q for q in range(1, 16)
                if scores.get((prev, q), {}).get("verdict") == "GOOD"
                and scores.get((cur, q), {}).get("verdict") == "BAD"]
        won = [q for q in range(1, 16)
               if scores.get((prev, q), {}).get("verdict") == "BAD"
               and scores.get((cur, q), {}).get("verdict") == "GOOD"]
        print(f"  {prev:>9} -> {cur:<9}  lost: {', '.join(f'Q{q:02d}' for q in lost) or 'none':<10}"
              f"  won: {', '.join(f'Q{q:02d}' for q in won) or 'none'}")

    # --------------------------------------------------------------- variance
    print("\nRun-to-run variance (the reason there are two full columns)")
    print(THIN)
    diffs = [
        q for q in range(1, 16)
        if full1[q - 1].get("answer") != full2[q - 1].get("answer")
    ]
    same_in = [
        q for q in range(1, 16)
        if full1[q - 1].get("status") == "ok" and full2[q - 1].get("status") == "ok"
        and full1[q - 1]["input_tokens"] == full2[q - 1]["input_tokens"]
    ]
    model_calls = sum(1 for r in full1 if r.get("status") == "ok")
    print(f"  model calls compared          : {model_calls}")
    print(f"  identical input tokens        : {len(same_in)} of {model_calls}  <- prompt unchanged")
    print(f"  answers that differ in wording: {len(diffs)} of {model_calls}")
    flipped = [
        q for q in range(1, 16)
        if scores.get(("full1", q), {}).get("verdict") != scores.get(("full2", q), {}).get("verdict")
    ]
    print(f"  verdicts that flipped         : {', '.join(f'Q{q:02d}' for q in flipped) or 'none'}")
    print("  This provider is not deterministic at temperature 0.0. Input tokens")
    print("  repeat exactly; output wording does not. A one-question quality")
    print("  difference between stages is therefore noise, not a technique effect.")

    # -------------------------------------------------------------------- notes
    print("\nRead this before quoting the numbers")
    print(THIN)
    print("  * Token averages cover model calls only. A skipped or cached question")
    print("    made no call, so it has no tokens; its saving shows up in API calls.")
    print("  * A full-KB fallback question costs ~1,285 input tokens, so the mean")
    print("    sits above the median on every stage that has fallbacks. Quote both.")
    print("  * Latency is wall-clock per call and is provider-dependent. The")
    print("    baseline ran on OpenRouter; the later stages ran on NVIDIA. Compare")
    print("    tokens and quality across stages; compare latency within a stage.")
    print("  * Quality is hand-scored. eval/scores.csv holds every verdict and the")
    print("    reason for it; eval/expected.md holds the rule behind the reason.")
    print("  * full2 ran with --no-cache so the cache could not serve the first")
    print("    draw. On 15 unique questions the cache hit 0 times either way, so")
    print("    the two columns differ only by model sampling.")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
