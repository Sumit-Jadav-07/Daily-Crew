# `logs/` — what is here and where it came from

Nothing in this folder is edited by hand. Every file is written by a script in
this repo, and nothing here is deleted when a run is superseded.

No API key is written to any log. `llm.py` records only the fields listed below.

---

## `results_baseline_kb17_superseded.json`

| | |
|---|---|
| Written by | `baseline.py`, on 2026-12-03 |
| KB at the time | **17 entries** — `kb-018` did not exist yet |
| `baseline.py` at the time | **not the original file.** A formatter had rewritten it and re-wrapped `SYSTEM_PROMPT`, which inserted newlines into the prompt the model received. See `AI_NOTES.md` #8. |
| Contents | 15 answers, 1,266 input / 207 output tokens average, 4.14 s average |
| Score | 13 GOOD / 2 BAD |
| Status | **SUPERSEDED. Do not quote as the baseline.** |

It is kept so the earlier reasoning can be audited against real output instead
of taken on trust.

**Two things invalidated it.** The KB gained `kb-018`, and the file was restored
to its original prompt. Either alone would be enough to require a re-run.

The live file `results_baseline.json` is now a **different, newer measurement**
(Run B). The two files are not interchangeable and do not agree.

---

## `results_improved_openrouter_partial.json`

| | |
|---|---|
| Written by | `improved.py`, on 2026-12-04, against OpenRouter |
| Model | `nvidia/nemotron-3-ultra-550b-a55b:free` |
| Contents | **8 of 15** answers — the run died at Q09 when OpenRouter's free daily cap was hit |
| Status | **PARTIAL AND SUPERSEDED. Not scored, not quoted.** |

Archived before the fresh NVIDIA run overwrote `results_improved.json`. It is
kept because it is the only evidence of the Q06 retrieval fix working on the
first attempt, and because a partial file that was never finished should not be
quietly deleted.

`llm.py` originally printed "No results file was written, so nothing was lost"
when it aborted. That was false here — eight answers existed. The wording is
fixed; this file is the reason it was fixed.

---

## The three measured stages

`report.py` reads these three files and nothing else. They are the evidence
behind every number in the comparison table.

| File | Stage | Calls | Input tokens | Score |
|---|---|---|---|---|
| `results_improved_retrieval_only.json` | `retrieval` — top-3 KB entries | 15 | 7,925 | 15 / 0 |
| `results_improved_full_run1.json` | `full1` — + skip-LLM + cache | 13 | 6,306 | 14 / 1 |
| `results_improved_full_run2.json` | `full2` — same config, second draw | 13 | 6,306 | 15 / 0 |

**Why `full` has two files.** This provider is not deterministic at
`temperature=0.0`. Both full runs sent byte-identical prompts — input tokens
match on all 13 calls, question for question — and still produced different
wording in 10 of 13 answers. Q09 flipped GOOD → BAD → GOOD across three runs.

So `full1` is not "the wrong one" and `full2` is not "the fixed one". They are
two draws from the same configuration, and reporting only the better one would
be cherry-picking. `report.py` prints both and counts the variance out loud.
See `AI_NOTES.md` #13.

`full2` was run with `--no-cache` so the cache could not hand back the first
draw's answers. On 15 unique questions the cache hits 0 times either way, so the
flag changes nothing except guaranteeing a real second measurement.

---

## `calls.jsonl`

One line per attempt, appended by `llm.py`. Fields: `ts`, `attempt`, `model`,
`status`, `latency_s`, and `error` (truncated to 300 characters) when something
failed.

**147 lines as of 2026-12-04** — 52 on 2026-12-03, 95 on 2026-12-04. Failed
attempts are logged too, which is why the line count is higher than the number
of answers.

| When (UTC) | Lines | What it was |
|---|---|---|
| 12-03 03:44 | 1 | one-request smoke test |
| 12-03 03:48 | 15 | **Run A** — the superseded baseline |
| 12-03 03:53 | 30 | two runs that finished their API calls and then crashed writing results (Windows cp1252, `AI_NOTES.md` #3) |
| 12-03 15:24 | 6 | the blocked re-run: `429 free-models-per-day`, retried before the fail-fast fix |
| 12-04 17:36 | 15 | **Run B — the final baseline** (18-entry KB, original prompt) |
| 12-04 18:07 | 15 | an early improved run whose output was replaced before it was scored; no result file in this repo comes from it |
| 12-04 18:10 | 15 | improved run on OpenRouter, scored 14 GOOD / 1 BAD (Q06 BAD) — superseded by the retrieval fix |
| 12-04 18:19 | 9 | improved run on OpenRouter after the Q06 fix: 8 answered, then `429` → archived as `results_improved_openrouter_partial.json` |
| 12-04 18:44 | 15 | **stage `retrieval`** — retrieval only, 15 calls, 15 GOOD |
| 12-04 19:46 | 13 | **stage `full1`** — + skip-LLM + cache, 13 calls, 14 GOOD / 1 BAD (Q09) |
| 12-04 19:55 | 13 | **stage `full2`** — same config, `--no-cache`, 13 calls, 15 GOOD |

**Failed attempts count against the free daily quota too.** That is why the
OpenRouter counter read `used 54` against a limit of 50.

---

## Why two hosts for one model

OpenRouter caps free requests at 50 per UTC day and killed a run at question 9.
NVIDIA publishes the same model and serves it without that cap, so the improved
run was moved there.

This is the same model, not a substitute: the same prompt produced the same
`prompt_tokens` on both hosts, question for question (verified directly — Q03
313, Q06 329, Q14 317 on both OpenRouter and NVIDIA). Token counts and quality
are therefore comparable across the two hosts. **Latency is not** — different
servers — and `report.py` prints that caveat next to the latency table.

---

## Rules for this folder

- `results_baseline.json` is written once by `baseline.py` and then left alone.
- **This archive does not change.** If the archive and a live file disagree, the
  archive is the older measurement.
- Any table in the README must say which run it came from.
