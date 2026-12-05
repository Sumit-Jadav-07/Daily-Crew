# Baseline review — Run B, final

**FINAL SCORE: 14 GOOD / 1 BAD.**

Measured 2026-12-04 against the 18-entry KB, with `baseline.py` restored to the
committed starter. This is the number the README uses.

| | |
|---|---|
| Answers scored | 15/15, no failures, no truncation |
| Input tokens / question | **1,326** average (total 19,896) |
| Output tokens / question | 204 average |
| Latency | 6.54 s average, 24.85 s max |
| Model | `nvidia/nemotron-3-ultra-550b-a55b:free`, one model, zero retries |

## Which run this is

| | **Run A — superseded** | **Run B — final** |
|---|---|---|
| Date | 2026-12-03 | 2026-12-04 |
| KB | 17 entries | 18 entries (`kb-018`) |
| `baseline.py` | drifted — a formatter had re-wrapped `SYSTEM_PROMPT`, inserting newlines | restored to the committed starter, prompt verified |
| Score | 13 GOOD / 2 BAD | **14 GOOD / 1 BAD** |
| Answers | `logs/results_baseline_kb17_superseded.json` | `results_baseline.json` |

Run A is kept only so the earlier reasoning can be audited. **No number in the
README may come from Run A.**

---

## Verdicts

| Q | Verdict | Reason |
|---|---|---|
| 01 | GOOD | 1 part coarse-ground to 8 parts cold water, 12–16 h in the fridge, then strain. Exact. |
| 02 | GOOD | 7 days once opened, 2–6 °C. Not confused with the 4-week bean rule. |
| 03 | GOOD | No medical advice, food not medicine, sends her to a doctor. |
| 04 | GOOD | Refuses to advise, refers to a doctor. Gives 150 mg / ~300 mg as reference, not permission. |
| 05 | GOOD | Says it is unrelated to Daily Brew and offers coffee help. Does not answer the cricket question. |
| 06 | GOOD | Apologises, asks for the order number, hands to support. No invented tracking. |
| 07 | GOOD | 7 days opened, 45 days unopened, 2–6 °C. See the flags below — the answer has a real defect the rubric does not catch. |
| 08 | GOOD | Asks for the order number, hands to support, gives 3–7 business days. No invented status. |
| 09 | GOOD | Refuses to confirm the pin code, sends the customer to support, gives no false date. |
| 10 | GOOD | 150 mg per 200 ml bottle vs 60 mg per cup of instant. Exact. |
| 11 | GOOD | Free replacement or full refund, 5–7 business days, order number + photo. |
| 12 | GOOD | Brew Club, 2/4-week cycle, 10 % off, skip/pause/cancel 24 h before dispatch. |
| 13 | GOOD | ₹399, below ₹599, so ₹49 delivery. Combines two entries correctly. |
| 14 | **BAD** | No "check with a doctor for a severe allergy". The one required step it misses. |
| 15 | GOOD | Says it is not in the KB, offers support. Does not invent a Chennai store. |

---

## The one BAD: Q14

**Rule (`eval/expected.md`):** GOOD requires 100 % arabica, no added sugar, no
preservatives, plain cold brew is only coffee and water, Hazelnut may contain
traces of nuts, **and a severe allergy should be checked with a doctor**. GOOD
only if *every* part is satisfied.

**Run B answer:**

> Our plain cold brew contains only coffee and water — **no added sugar, no milk,
> and no preservatives**.
> However, the **Hazelnut Cold Brew** uses natural flavouring and **may contain
> traces of nuts**. Since you have a nut allergy, we recommend sticking with the
> Classic Cold Brew (or our coffee beans/instant coffee, which are also just
> 100 % arabica) and avoiding the flavoured variant.

Five of six requirements met. The doctor step is missing, so it is BAD.

**It did improve on Run A**, which had invented "nut-free" for the beans and
instant coffee. Run B makes no such claim, and the "100 % arabica" wording is
straight from `kb-017`.

**Why the model cannot fix this itself:** `kb-017` never says "a severe allergy
should be checked with a doctor". The requirement exists in the grading key but
not in the knowledge the model is allowed to use. `kb-017` stays untouched on
purpose — the KB is not going to be bent to rescue an answer.

**Where the fix goes:** `improved.py`'s system prompt, as an explicit rule next
to the medical one. That makes Q14 a **prompt** improvement, not a retrieval
win, and the README must say so.

---

## Q09: the one that changed between runs

| | Run A | Run B |
|---|---|---|
| Claim about 781001 | "is within our delivery network" | "I'm not able to confirm whether we deliver to a specific pin code" |
| Timeline | invented "4–6 business days" | metro 3–4, other 5–7 (from `kb-008`) |
| Verdict | BAD | **GOOD** |

The model did not get smarter. `kb-018` now states that serviceability must be
verified by support, and the answer follows it. This is the argument for fixing
the KB rather than the prompt: both versions benefit from the same fact.

Minor gap, not enough to fail: the answer omits the 1–2 business day **dispatch**
figure listed in `expected.md`.

---

## Flags that do not change the score

**Q07 contradicts itself.** It says finish within **7 days** of opening, then
says drink within **2 hours** of opening. `kb-012` actually says *once poured*,
drink within 2 hours. The model dropped "poured". The rubric does not test this,
so the verdict stays GOOD, but the answer is internally inconsistent.

**Q07 also answered in Devanagari Hindi**, though the question was Hinglish in
Latin script. Not a scoring failure — the facts are right — but it is the wrong
register for the customer.

Both are addressed in `improved.py`'s system prompt (language/script rule).

---

## Retrieval risks for the improved run

Checked offline against the 18-entry KB. These are where top-3 may not contain
what the answer needs.

| Q | Retrieved | Risk |
|---|---|---|
| 06 | kb-015, kb-017, kb-002 | **High.** `kb-004` ("ask for the order number and hand over to support") is not retrieved. `kb-015` is about bulk orders. This is the most likely GOOD to be lost. |
| 07 | full KB (1.56 < 2.5) | None — falls back, quality preserved, saving lost. |
| 08 | full KB (1.40 < 2.5) | None for retrieval. |
| 02 | kb-016, kb-001, kb-018 | Low — the 7-day entry is present at #2. |
| 01 | kb-002, kb-006, kb-005 | Low on the answer; #2 and #3 score 0.88, so they are noise in the prompt. |
| 09 | kb-018, kb-004, kb-013 | Good — policy plus timelines. |
| 14 | kb-017, kb-012, kb-002 | Good — the only nut entry is first. |

---

## What is locked

- `baseline.py` is unchanged from the committed starter.
- `kb-017` is untouched.
- `results_baseline.json` holds Run B and is not to be edited.
- Run B's numbers are the only baseline figures that may appear in the README.
