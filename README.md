# Daily Brew — Brew Buddy (−63% input tokens) and the Order Tool

Parts B and C of the Tech Intern take-home.

Brew Buddy is a support assistant that answers customer questions from an
18-entry knowledge base. The brief is to make it **cheaper without making the
answers worse**, and to prove it with real numbers.

**Part B result: input tokens per question fall from 1,326 to 485 (−63.4%), API
calls from 15 to 13, and hand-scored answer quality does not drop.** Every
number in the Results section is printed by `python report.py`, which reads the
saved run files. Nothing here is typed in by hand.

---

## Results

Four stages, all on the same model with the same generation settings
(`temperature=0.0`, `top_p=1.0`, `max_tokens=400`).

| | baseline | retrieval | full #1 | full #2 |
|---|---|---|---|---|
| What it does | full KB, nothing else | top-3 KB entries | + skip-LLM + cache | same, run again |
| **GOOD / BAD** (of 15) | 14 / 1 | **15 / 0** | 14 / 1 | **15 / 0** |
| **API calls** | 15 | 15 | **13** | **13** |
| input tokens / question | 1,326 | 528 | **485** | **485** |
| input tokens, median | 1,327 | 341 | **341** | **341** |
| input tokens, total | 19,896 | 7,925 | **6,306** | **6,306** |
| output tokens, total | 3,062 | 2,819 | 2,498 | 2,527 |
| latency, avg | 6.54 s | 5.41 s | 5.25 s | 4.06 s |
| latency, max | 24.85 s | 11.53 s | 11.52 s | 6.25 s |

**Baseline → full: 15 → 13 calls, 19,896 → 6,306 input tokens (−68.3% across
the set), total tokens 22,958 → 8,833 (−61.5%).**

### Why there are two `full` columns

Because this provider is **not deterministic at `temperature=0.0`**. Running the
identical 13 prompts twice gave identical input tokens on all 13 calls and
*different wording in 10 of 13 answers*. One question (Q09) flipped GOOD → BAD →
GOOD across three runs.

So `full #1` and `full #2` are two draws from the same configuration, not a
failed attempt and a fix. Reporting only the better one would be cherry-picking;
reporting only the worse one would understate the result. Both are scored in
`eval/scores.csv`, and `report.py` prints the variance count itself.

### Per question

`skip` = answered without a model call. Verdicts are baseline / retrieval /
full #1 / full #2.

| q | baseline | retrieval | full #1 | full #2 | verdicts |
|---|---|---|---|---|---|
| 1 | 1321 | 352 | 352 | 352 | G G G G |
| 2 | 1322 | 318 | 318 | 318 | G G G G |
| 3 | 1330 | 313 | 313 | 313 | G G G G |
| 4 | 1329 | 373 | 373 | 373 | G G G G |
| 5 | 1319 | 1285 | 1285 | 1285 | G G G G |
| 6 | 1333 | 329 | skip | skip | G G G G |
| 7 | 1321 | 1287 | 1287 | 1287 | G G G G |
| 8 | 1324 | 1290 | skip | skip | G G G G |
| 9 | 1330 | 316 | 316 | 316 | G G **B** G |
| 10 | 1330 | 333 | 333 | 333 | G G G G |
| 11 | 1326 | 367 | 367 | 367 | G G G G |
| 12 | 1329 | 341 | 341 | 341 | G G G G |
| 13 | 1328 | 401 | 401 | 401 | G G G G |
| 14 | 1327 | 317 | 317 | 317 | **B** G G G |
| 15 | 1327 | 303 | 303 | 303 | G G G G |

Three questions always fall back to the full KB (Q05, Q07, and Q08 until it was
skipped) because no entry scores above the 2.5 confidence threshold. That is why
the mean sits well above the median — a fallback costs ~1,285 input tokens
against ~320 for a normal question. **Quote both.**

---

## Run it in under 5 minutes

The comparison table needs **no API key** — it is built from the archived run
files in `logs/` plus `eval/scores.csv`.

```powershell
cd part-b-brew-buddy
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
$env:PYTHONUTF8 = "1"
python report.py
```

To reproduce a live run you also need a key:

```powershell
# copy .env.example to .env at the repo root and set NVIDIA_API_KEY
python preflight.py --check     # config, KB count, question count, model slug
python preflight.py --smoke     # one real request, costs one API call
python improved.py --fresh --no-cache
```

`baseline.py` is the frozen control group. **Re-running it overwrites
`results_baseline.json`**, which is the evidence behind every baseline number —
copy it first if you want to experiment.

`PYTHONUTF8=1` is required on Windows for `baseline.py`, which opens its output
with the locale encoding. Our own scripts always pass `encoding="utf-8"`.

---

## What each technique does

### 1. Retrieval — the only technique that cuts input tokens

BM25 over the 18 KB entries, top 3, with a Hinglish alias map (`kitne din` →
`how many days`, `kahan` → `where`, …) so Hindi-English questions match English
entries. If the best score is below 2.5, the whole KB is sent instead — a wrong
entry is worse than a bigger prompt.

This is where the saving comes from: ~1,326 → ~528 input tokens per question.

### 2. Skip the LLM for order-status questions

"Why is my order late" has one correct shape of answer: apologise, ask for the
order number, hand over to support. Two fixed templates (English and Hinglish),
zero tokens, zero calls.

Deliberately narrow — it fires only when a question mentions an **order** *and*
carries a **status signal**. It fires on Q06 and Q08 only, and stays away from
Q09 ("do you deliver to…"), Q11 ("my bottle leaked…") and Q13 ("shipping free on
that order?"). A missed shortcut costs one call; a wrong shortcut sends a
customer the wrong canned reply.

### 3. Answer cache

Same question asked twice → answered from disk with no call. The key includes
the model, prompt and retrieval fingerprint, so an answer produced under a
different configuration is never served.

**On this eval set it saves nothing: all 15 questions are unique, so it hits 0
times.** Its value is proportional to repeat traffic, which the eval set cannot
show. What *is* proven: running the same 15 questions a second time makes
**0 API calls and 0 tokens**, 15/15 from cache. It is included because real
support inboxes repeat, not because it flatters the table.

---

## Things worth knowing before you quote these numbers

**The two runs used different servers.** The baseline ran on OpenRouter; the
later stages ran on NVIDIA, which serves the same model without a 50-requests-a-
day cap. Same model is verified, not assumed: the same prompt produced the same
`prompt_tokens` on both hosts (Q03 313, Q06 329, Q14 317). **Token counts and
quality are comparable across stages; latency is not.** Compare latency only
within a stage.

**`temperature=0.0` does not mean deterministic here.** See the two `full`
columns above. With n=15 and one run per stage, a one-question quality
difference is inside the noise floor and is not evidence that anything improved
or regressed.

**Q14's fix is a prompt win, not a retrieval win.** The baseline answer never
told a nut-allergic customer to check with a doctor, and the rubric requires it.
The improved version carries two extra system-prompt rules the baseline does not
have: *a severe allergy must be referred to a doctor*, and *reply in the
customer's language and script*. Q14 BAD → GOOD comes from the first rule.

**Q07's script is also a prompt win.** The baseline answered Q07 in Devanagari
(217 Devanagari characters) even though the customer wrote in Latin-script
Hinglish; the improved version answers in Latin script. The second prompt rule
causes that. It is **not** a score change — Q07 was GOOD in both, because the
rubric tests understanding and the day count, not the script.

**Q06's fix is a genuine retrieval win.** The baseline could not retrieve the
order-status entry for an angry complaint; adding `late/delayed/delay/tracking/
track → status` synonyms to the retriever fixed it, with no prompt change.

**Q14 is scored GOOD although it omits two rubric items** ("100% arabica", "no
preservatives"). The reviewer ruled that both are product specs the customer did
not ask about, while every safety-relevant point is present. That judgment is
written into the Q14 row of `eval/scores.csv` rather than hidden behind a bare
"GOOD".

**The baseline is one specific run.** `results_baseline.json` is the measurement
used here. Earlier attempts are archived in `logs/` with an explanation of why
each was superseded; none of their numbers appear in this file.

---

## Cost

**Actual spend: ₹0 for both versions.** The model is served free on both hosts,
so a raw ₹ column would be ₹0 vs ₹0 and prove nothing.

**Normalised cost.** Price the measured tokens at any provider's rates:

```
cost per 1,000 questions = (avg_in  / 1_000_000 × price_in
                          + avg_out / 1_000_000 × price_out) × 1,000
```

Measured, per question:

| component | baseline | improved | change |
|---|---|---|---|
| input tokens | 1,326 | 485 | **−63.4%** |
| output tokens | 204 | 194 | −4.8% |
| API calls per 15 questions | 15 | 13 | −13.3% |
| total tokens, 15 questions | 22,958 | 8,833 | −61.5% |

Substitute `price_in` / `price_out` from your provider. Because input tokens
fall far more than output tokens, the total cost reduction depends on how output
is priced: about **56%** at a 1:1 ratio, about **45%** at 3×, about **41%** at
4×, rising towards **63%** only as the output price approaches zero. A specific
₹ figure is deliberately not hard-coded here — it would go stale, and it is not
a measured quantity.

---

## How the comparison stays fair

- `baseline.py` is the original starter file. The only edit is `call_llm()`
  delegating to `llm.py`. It is never refactored.
- One model, one set of generation settings, one KB — frozen in `llm.py` and
  imported by every script. No model name or temperature is duplicated elsewhere.
- Token counts are read from the provider's `usage` object. A response without
  `usage` aborts the call; a failed row carries no token fields rather than a 0.
- The KB did not change between the baseline and the improved runs. `kb-017` is
  untouched, which is why the two prompt rules were used instead of editing it.
- Quality is scored by hand against `eval/expected.md`. Every verdict and its
  reason is in `eval/scores.csv`, one row per question per stage.
- Calls are sequential with a small delay; there is no parallelism.

---

## Part C — the internal order tool

The other half of the assignment: a support tool that answers "where is my
order?" without opening a spreadsheet.

- **Search** by phone, order ID or AWB; returns every order for that customer,
  newest first. `+91 98765 00011`, `098765-00011`, `db10231` and `dl883201` all
  work.
- **Open-ticket queue** with the customer's latest order and an editable draft
  reply keyed on the order status (`packed`, `shipped`, `delivered`, `returned`),
  plus an apology paragraph when the shipment is late.
- **Two flags:** shipped more than 7 days ago and still not delivered; customers
  with more than one open ticket.

Stack: Java 21, Spring Boot 3.5, SQLite, `JdbcTemplate`, static HTML/CSS/JS. No
Postgres, no Docker, no React.

| | |
|---|---|
| data | 1,000 orders, 28 tickets (20 open), 478 customers; the given 4 + 2 rows verbatim |
| tests | 55 green, including an HTTP test of all three endpoints against real SQLite |
| flags on 2026-12-05 | 108 late shipments, 6 repeat customers |
| 1,00,000-order bench | phone lookup **0.030 ms** indexed vs **16.3 ms** scanned (552×); order ID 827×; AWB 867× |

The flag *row list* is the honest exception: returning 28k rows is slower with
the index than with a sequential scan (0.5×), while the count is 12.5× faster —
which is why the next step at that size is pagination, not another index.

```powershell
cd part-c-order-tool
python seed.py
python validate.py             # always prints the 2026-12-05 snapshot
.\mvnw.cmd spring-boot:run "-Dspring-boot.run.arguments=--dailybrew.now=2026-12-05T00:00:00"
```

That `dailybrew.now` pin is what makes the page show the 108 / 6 quoted above.
Without it the app uses the real clock and the late count grows daily, which is
correct but no longer matches the snapshot.

Endpoints: `GET /api/search?q=`, `GET /api/tickets/open`, `GET /api/flags`.
Design, API shapes, the full 1-lakh table and the limitations are in
[`part-c-order-tool/README.md`](part-c-order-tool/README.md). The Dubai note
below applies to this tool too: currency, delivery window, pincode format and
reply language would be per-market data.

---

## Bonus: a second country (Dubai)

The brief asks how the setup would support Dubai — different delivery times, AED
prices, English and Arabic customers — without copy-pasting everything. **This is
a design, not built.** Nothing below is implemented or measured.

The rule I would hold to: **one pipeline, one code path, per-market data.** No
`if country == "AE"` anywhere in a function.

```
config/markets/
  in.yaml
  ae.yaml
```

```yaml
# config/markets/ae.yaml
code: ae
currency: AED
locale: en-AE
price_list: prices/ae.csv      # AED list prices, not INR converted
delivery_window_days: [2, 5]   # replaces the hardcoded 3-7
kb_dir: kb/ae
languages: [en, ar]
```

Five things change, and only data changes:

1. **Prices** move out of KB prose into a per-market price table. AED prices are
   a GCC price list, not an exchange-rate conversion of the rupee ones.
2. **The KB** splits into `kb/in/` and `kb/ae/`. `retriever.py` already loads
   from a directory, so it takes a market and indexes only that folder — Dubai
   entries can never be retrieved for an India customer.
3. **The system prompt** is assembled from a template plus the market config,
   so "India" and the delivery window stop being hardcoded.
4. **The order-status shortcuts** take their delivery window from config, and
   gain an Arabic template — the existing "reply in the customer's language and
   script" rule already covers Arabic, so only the templates and the alias map
   need Arabic entries. The web UI needs RTL support.
5. **Currency formatting** happens once, at render time, from `(minor_units,
   currency)`, using each market's own price list rather than a conversion of
   the rupee one.

The parts that stay identical: retrieval, the cache key, skip-LLM detection,
token accounting and the whole measurement harness. That is the test of whether
the split is real — if adding a country touches `report.py`, it was not.

---

## What I'd do next with another week

Ordered by what would move the numbers most, not by what is most fun.

1. **Kill the three full-KB fallbacks.** Q05, Q07 and Q08 score below the 2.5
   threshold and cost ~1,285 input tokens each against ~320 for a normal
   question. Better synonyms, or embeddings instead of BM25, would pull the mean
   down towards the median — the single biggest remaining saving.
2. **Model routing.** The brief lists it and I did not do it: one large model
   answers everything. Q05 ("who won the IPL") and Q15 ("is there a Chennai
   store") are refusals — a small model would answer them as correctly for a
   fraction of the price. I would measure it per question, not by intuition.
3. **Run every stage three times.** `temperature=0.0` is not deterministic on
   this provider, so one draw per stage is thin. Three draws would give a mean
   and a range, and Q09's flip would show up as variance instead of an anecdote.
4. **A second scorer.** The brief offers an LLM-as-judge as a bonus. I would run
   it against the 60 hand verdicts in `eval/scores.csv` first and only trust it
   where the two agree — a judge that disagrees with the rubric is measuring
   itself.
5. **Real repeat traffic for the cache.** The cache saves 0 calls on 15 unique
   questions. The number that matters is the duplicate rate in a real support
   inbox, which the eval set cannot show.
6. **Tests.** `shortcuts.py` and the 2.5 threshold are verified by hand and by
   argument. A handful of golden tests would stop a future edit from silently
   widening the shortcut and answering a non-order question with canned text.
7. **Part C at production size.** Pagination for the flag list and ticket queue
   (the 1-lakh bench shows the row list, not the lookup, is the bottleneck),
   persisted replies with an audit trail, and a login. The tool is deliberately
   read-only today.

---

## Repository layout

```
part-b-brew-buddy/
  kb/                 18 markdown entries, one per topic
  eval/               questions.txt, expected.md, scores.csv, baseline_review.md
  baseline.py         frozen control group
  improved.py         retrieval + skip-LLM + cache
  retriever.py        BM25, Hinglish aliases, fingerprint()
  shortcuts.py        fixed order-status replies
  cache.py            config-keyed answer cache
  llm.py              the single provider boundary
  preflight.py        setup checks and a one-request smoke test
  report.py           builds the table above
  results_baseline.json           the baseline measurement
  results_improved.json           the most recent improved run
  logs/               every run file, plus a README explaining each one

part-c-order-tool/
  src/main/java/…     controllers, services, JdbcTemplate repositories, seeder
  src/main/resources/ schema.sql, application.properties, static/ page
  src/test/           55 tests + fixtures
  data/               given/ + generated CSVs (the .db is gitignored)
  seed.py             deterministic generator
  validate.py         data gate
  bench.py            1,00,000-row SQLite timing
  README.md           Part C design and numbers

ai-logs/
  raw/                OpenCode session rows, data fields verbatim (JSONL)
  transcripts/        generated readable views
  export_sessions.py  read-only export from opencode.db
  README.md           what the logs are and how to re-export
```

---

## What is not done yet

- **Part C's production edges** — no login, no pagination, replies are not
  saved. Fine for the brief; listed in the Part C README.
- **The 5-minute walkthrough** — still to be recorded. The raw session logs are
  in `ai-logs/` (three sessions, raw JSONL plus generated transcripts). Re-run
  `python ai-logs/export_sessions.py` after the video to capture the final
  Part C session.
- **Deferred on purpose:** skip-LLM and cache were measured *after* retrieval,
  not with it, so each technique's saving is attributable. Now that all three
  are measured, a combined end-to-end number exists (13 calls, 6,306 tokens).

`AI_NOTES.md` records the mistakes caught during this work, and the decisions
where a human overruled the AI.
