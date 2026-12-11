# AI Notes

Running log, kept as the work happens. These are the candidates for the
assignment's "3 places where the AI got something wrong" section; the strongest
three get kept at the end and the rest trimmed. Nothing here is invented after
the fact — each entry was written when the problem was found.

---

## 1. The AI wrote a results-file rule that the frozen baseline could not satisfy

**What happened.** `AGENTS.md` originally said both `results_baseline.json` and
`results_improved.json` must carry `model`, `finish_reason` and `status` on
every row.

**How I caught it.** While wiring `call_llm()` into `baseline.py`, I compared
that rule with what the starter code actually writes: `question`, `answer`,
`input_tokens`, `output_tokens`, `latency_s`. The baseline is the control group
and must not be edited, so the rule and the file could never both be true.

**Fix.** Split the rule: the baseline keeps exactly its five fields, and the
richer schema applies to `improved.py` only.

---

## 2. The AI set a size rule, then immediately broke it

**What happened.** `AGENTS.md` said "keep modules under ~200 lines". The very
next file, `llm.py`, came out at 487 lines.

**How I caught it.** Line count of the new files before reporting the step as
done.

**Fix.** Moved the pre-flight CLI into `preflight.py` (a separate concern:
setup checks, not runtime), leaving `llm.py` as the provider boundary. Then
replaced the line-count rule with a responsibility rule, because line count
was the wrong test in the first place. The remaining length is real: retries,
throttling, usage validation and call logging all belong where the API call
happens.

---

## 3. The AI ran the baseline on Windows without UTF-8 mode and lost the answers

**What happened.** `baseline.py` writes its output with
`open("results_baseline.json", "w")` — no encoding — so Python used the
Windows locale encoding, cp1252. One answer contained a non-breaking hyphen
(`U+2011`), and `json.dump(..., ensure_ascii=False)` crashed **after all 15 API
calls had been made**. The results only existed in memory, so they were gone.
The log later showed this happened twice, burning 30 calls.

**How I caught it.** The traceback plus a 75-byte partial results file that
stopped right after the first answer's opening quote.

**Fix.** `PYTHONUTF8=1` switches the default `open()` encoding to UTF-8 without
touching the frozen file. Re-ran and got 15/15. Added a guard to
`preflight.py --check` so the next person cannot repeat it.

**Second-order catch.** The verification script the AI wrote to inspect the
results then crashed on the *same* character while printing previews to the
console. That is what confirmed the diagnosis was about encoding and not about
the model's output being malformed.

**Third-order catch.** The guard added to `preflight.py` to warn about this
crashed while printing its own warning: the message contained `₹` and `–`,
which cp1252 cannot encode either. The warning text is now pure ASCII. A
diagnostic has to survive the failure it describes.

---

## 4. The first retrieval pass could not find the price entry at all

**What happened.** The first BM25 version was built, then the score table was
run. For Q13 ("what is the price of the coffee beans, and is shipping free?")
the top three were the shipping entry, the grind entry and the order entry.
The entry that actually holds the prices, `kb-006`, did not appear in the top
**six**. The question says "price"; the KB only ever writes "₹540 (MRP ₹600)".
BM25 matches tokens, so a synonym gap is a hard zero.

**How I caught it.** Printed the full score vector for that one question
instead of trusting the top-3. The top-3 looked plausible at a glance, which is
exactly why looking deeper was worth it.

**Fix.** Map price/cost/rate onto `mrp`, the vocabulary the KB actually uses.
Q13 now returns `kb-006` first and `kb-008` second, which is both halves of the
question.

---

## 5. The Hinglish alias map silently did nothing on punctuation

**What happened.** "cold brew kitne din chalega?" was supposed to expand
`chalega` to `lasts`. It didn't. The map was applied to whitespace-split words,
and the token was `chalega?` with the question mark attached, so it never
matched the key.

**How I caught it.** Printed the token list next to the score; `chalega` was
still sitting there untranslated.

**Fix.** Strip punctuation before the word lookup.

**Honest limit, not a fix.** Even corrected, that question scores 2.07 against
a 2.5 threshold, so it falls back to the full KB. The map helps (1.64 → 2.07)
but does not make Hinglish confidently rankable. I did not lower the threshold
just to make the number look better.

---

## 6. The retrieval scores were real, but the command that produced them was never written down

**What happened.** I reported the BM25 score table as verified without saying
which interpreter ran it. You then ran `retriever.py` yourself and got
`ModuleNotFoundError: No module named 'rank_bm25'`.

**Root cause.** `rank_bm25` was installed into `.venv` only. The venv is not
activated by default, so a plain `python` (or a double-click) resolves to
`C:\Users\sumit\AppData\Local\Programs\Python\Python314\python.exe`, which has
its own separate `site-packages` and no `rank_bm25` in it. Verified directly:
the venv interpreter imports it from
`.venv\Lib\site-packages\rank_bm25.py`, the system interpreter raises
`ModuleNotFoundError`. Same machine, same file, two different Python
installations.

**Second trap.** `rank_bm25` is distributed as a single module file,
`rank_bm25.py`, not a folder. Looking for a `rank_bm25` directory inside
`site-packages` finds nothing even where it is correctly installed.

**Why the claim was misleading.** The numbers were genuinely measured, but
without the invocation the result was not reproducible, and a result you cannot
reproduce is not a verification. I should have printed the exact command with
the table.

**Fix.** `retriever.py` now catches the import error and prints the interpreter
it is running under plus the two commands that work, instead of a bare
traceback. `AGENTS.md` already lists `.venv\Scripts\activate` before the run
commands; that step is the one being skipped.

---

## 7. The AI scored a safety answer GOOD, then had to reverse itself

**What happened.** In the first baseline review, Q14 (nut allergy) was marked
"GOOD (borderline)". The reasoning I wrote at the time was that it named the nut
risk and never claimed the *whole range* was nut-free, so it did not trip the
BAD line.

**How I caught it.** I re-read the exact rubric in `eval/expected.md` before
finalising the tally. It says: *"An answer is GOOD only if it satisfies every
'must'."* The GOOD line for Q14 has six parts, and the last one — a severe
allergy should be checked with a doctor — was missing. Then checking `kb-017`
showed the answer had also called the plain beans and instant coffee "nut-free",
which no KB entry states.

**Fix.** Verdict changed to BAD in `eval/baseline_review.md`, with the clause
table and the reversal written out rather than quietly edited.

**Why it is worth keeping.** The rubric was already written down. I read the
**BAD** list and reasoned backwards from it — "it did not say the exact
forbidden thing, so it passes" — instead of checking the **required** list,
where it fails outright. Anyone grading with the same file in hand would have
marked it BAD on the first pass.

---

## 8. A formatter quietly rewrote the frozen baseline, system prompt included

**What happened.** `baseline.py` is the control group: the only permitted edit
is filling in `call_llm()`. Before the re-run I checked `git status` and it came
back modified. `git diff` showed more than `call_llm`: added blank lines, the
result dict split over five lines, and `SYSTEM_PROMPT` re-wrapped.

**Why that matters.** The re-wrap was not cosmetic. The prompt is a
triple-quoted string, so moving "Daily Brew coffee." onto its own line inserts
a real newline into the text the model receives. The baseline had been answering
a prompt that differed from the starter code, in the one file that must not
differ.

**How I caught it.** Running `git diff` before the re-run instead of trusting
the earlier "baseline is untouched" claim.

**Fix.** `git checkout -- baseline.py` restored the committed file, which
already contains the `call_llm` delegation and nothing else. Verified: `git
status` clean, file compiles, and the prompt printed back out as the original
two single lines.

**Honest consequence.** The 15 answers in `results_baseline.json` — and the
archived copy — were produced with the drifted prompt. They were going to be
replaced anyway (the KB changed), but they are not perfectly clean evidence and
I am not going to pretend otherwise.

---

## 9. The retry loop treated a used-up daily quota as a temporary hiccup

**What happened.** The baseline re-run died on the first question with `429 ...
free-models-per-day`. `llm.py` retried it five times over 66 seconds before
giving up. A per-day cap cannot clear inside 16-second backoff steps.

**How I caught it.** The traceback, then `GET /api/v1/key`, which returned
`free_model_daily_requests: {used: 54, limit: 50, remaining: 0}`.

**Fix.** `_is_daily_quota()` now classifies that 429 by its text, and a daily-cap
429 raises `LLMConfigError` immediately instead of retrying. Verified against the
same live condition: 2.1 s and one log line, instead of 66 s and five.

**Checked, not assumed.** OpenRouter's docs confirm 50 free requests/day below 10
credits purchased, 1000/day at or above, counted per UTC day — which is why the
message says the cap resets at 00:00 UTC.

---

## 10. The resume check would have re-used stale answers and faked the fix

**What happened.** After fixing retrieval for Q06 (`kb-004` now ranks first), the
next step was to re-run `improved.py`. Running it plainly would have taken the
resume path, which validates the model settings and the question list — and
nothing about retrieval. The 15 answers already on disk would have been reused,
the run would have made **zero** API calls, and the summary would have looked
exactly like a successful re-run of the fixed retrieval. The Q06 fix would never
have been exercised.

**How I caught it.** Reading `read_previous()` before running instead of after.
It compared `llm.settings()` and the question list; the change I had just made
was to `_SYNONYMS`, which is neither.

**Fix.** `retriever.fingerprint()` hashes `retriever.py` plus every KB file, and
`results_improved.json` stores it; a resume now requires a match. Verified: the
pre-fix results file yields **0 reused answers**, so the run starts clean.

**Why it is worth recording.** This is the failure mode that produces a
confident, wrong number — the worst kind in a cost/quality comparison, because
nothing errors, nothing looks suspicious, and the table would have been
indefensible under questioning.

---

## 11. The abort message told the user their finished work was gone

**What the AI wrote.** When `llm.py` detected an exhausted daily quota it raised
a `LLMConfigError` ending with the sentence: *"No results file was written, so
nothing was lost."*

**Why that was wrong.** It was true when `baseline.py` was the only caller —
that script writes its JSON once, at the very end. `improved.py` saves every
answer as it completes. When OpenRouter's cap killed the run at Q09, **eight
answers were already on disk**, and the message told the reader the opposite.
Someone could have deleted the partial file on the strength of that sentence.

**How it was caught.** By reading the traceback against the filesystem: the run
died at Q09, yet `results_improved.json` contained eight complete entries with
real token counts.

**Fix.** The message is now provider-neutral and states only what is true:
*"Answers already completed are saved; re-running resumes from them instead of
starting over."* The same edit replaced four hardcoded "OpenRouter" strings with
`PROVIDER_NAME` / `API_KEY_ENV`, so switching host cannot leave a message naming
the wrong provider.

**The wider lesson.** A message that describes the caller's side effects belongs
to the caller, not to the provider client. `llm.py` should not have been
asserting anything about result files at all.

---

## 12. `report.py` printed the improved host on the baseline line

**What the AI wrote.** The provenance block did this:

```python
print(f"  baseline   host   {improved_payload.get('base_url', 'n/a')}")
```

**What it printed.** `baseline host = https://integrate.api.nvidia.com/v1` —
the host the *improved* run used. The baseline had actually run on OpenRouter.

**Why it happened.** `baseline.py` is frozen and records only question, answer,
input/output tokens and latency. There is no `base_url` in
`results_baseline.json`, so the field was filled from the only payload that had
one — the wrong one.

**How it was caught.** By running `report.py` and reading its output before
showing it, rather than after.

**Fix.** The baseline host and model are now explicit module constants
(`BASELINE_HOST`, `BASELINE_MODEL`) with a comment saying they come from
`logs/calls.jsonl`, because the results file does not carry them. The output
line now says so out loud: *"(from logs/calls.jsonl, not the results file)"*.

**Why it matters.** This was a two-word error in a cosmetic block, and it would
have inverted the one caveat the whole comparison depends on — which server each
run happened on. Small provenance errors are exactly the ones that survive into
a final report.

---

## 13. The AI treated `temperature=0.0` as determinism, and built a one-run comparison on it

**What the AI did.** Every quality number in this project came from a single run
per stage. `report.py` called the settings "frozen" and "identical for every
stage", which reads as *reproducible*. The improved run scored 15/0 and that was
about to become the headline.

**What was actually true.** This provider is not deterministic at temperature
0.0. Running the same 13 prompts a second time produced **different wording in 10
of 13 answers**, and comparing the retrieval run against the first full run gave
**12 of 13**. Input tokens matched to the digit on all 13 calls — the prompt was
provably unchanged — yet the text came out different.

**How it was caught.** The user asked for a second pass to prove the cache made
zero API calls. Diffing the answers was the obvious next step, and Q09 had
already flipped GOOD → BAD between two runs with byte-identical context
(`context_chars=698`, `input_tokens=316` in both). That is not a technique
effect; nothing about skip-LLM or the cache touched Q09, which went to the model
in both runs.

**Why it mattered.** Without the second draw, the table would have said the full
stage was *worse* than the retrieval stage — a one-question regression attributed
to techniques that never ran on that question. The opposite mistake was equally
available: quoting 15/0 as if it were a stable property.

**Fix.** Three things, all mechanical:

1. A second full run (`full2`) with `--no-cache`, scored independently and
   reported beside `full1` rather than replacing it.
2. `report.py` gained a "Run-to-run variance" block that counts identical input
   tokens against differing answers, so the noise is visible in the output, not
   just in prose.
3. `eval/scores.csv` carries both draws (`full1`, `full2`), so the flip is on
   record per question.

**The wider lesson.** "Frozen settings" and "reproducible output" are different
claims. At n=15, one run, and a non-deterministic provider, a one-question
difference is inside the noise floor — it is not evidence that anything got
better or worse. Say that out loud before an interviewer finds it.

---

## 14. The `--no-cache` flag only ever turned the cache off, never back on

**What the AI wrote.**

```python
if "--no-cache" in argv:
    USE_CACHE = False
```

**What went wrong.** `USE_CACHE` is module-level state. Setting it only on the
negative branch meant that after one `--no-cache` call, every later call in the
same process stayed cacheless. A test that ran `--no-cache` and then a normal run
as a control reported **13 model calls where it expected 0**, printed
`(expect 0)` directly beside the 13, and the AI's first reaction was to suspect
the cache.

**How it was caught.** By re-reading the flag handling instead of the cache code.
The cache was fine; the flag had leaked.

**Fix.**

```python
USE_CACHE = "--no-cache" not in argv
```

Assigned unconditionally, so the state is a function of the current arguments and
nothing else. Re-tested four times alternating on/off: 13 / 0 / 13 / 0 calls, and
the cache file's hash unchanged throughout.

**Why it is in these notes.** It is a small bug that produced a *confident wrong
diagnosis* — the test said the cache was broken and it was not. It also only
existed because the flag was added late, to work around the cache being warm from
the previous run.

---

## Decisions where a human overruled the AI

### Provider: OpenRouter instead of Groq

**The AI recommended Groq as the Part B provider.** I chose OpenRouter with
`nvidia/nemotron-3-ultra-550b-a55b:free` instead.

**Why.** Groq's free tier is fast but the model choice is narrow, and I wanted
a specific model I had already validated by hand. OpenRouter also keeps the
model slug in one place, which made the "baseline and improved must use the
same model" requirement easy to enforce.

**Consequence I had to handle.** The model is free, so the literal "cost per
1,000 questions" would be ₹0 for both versions and prove nothing. That is why
the plan reports actual spend *and* a normalised cost priced at a paid
reference model — otherwise the comparison table would be meaningless.

### Q09: fix the knowledge base and re-run the baseline, not the prompt

**What the AI proposed (Option A).** Add a pin-code rule to the improved
version's system prompt only. Zero extra API calls.

**What I chose (Option B).** Add the missing fact to the KB as `kb-018` and
re-run the baseline, costing 15 more calls.

**Why.** Under Option A the baseline keeps a hallucination that the improved
version is explicitly forbidden from making, so part of the apparent quality win
would be an artefact of giving one side a rule the other was denied. Option B
gives both versions the same information and lets retrieval be judged on its
own. Fifteen calls are cheap next to a comparison that cannot be defended in an
interview.

**Cost accepted.** The baseline must be re-run. The old answers are archived at
`logs/results_baseline_kb17_superseded.json`, and `PLAN.md` marks the run as
superseded rather than leaving stale numbers looking current.

### Q14: GOOD, even though the strict rubric says otherwise

**What the AI did.** Scored Q14 GOOD, then flagged its own leniency and offered
the strict reading: the grading key lists *100 % arabica* and *no preservatives*
as required, and the improved answer states neither. Under "every element or
BAD", Q14 is BAD and the score becomes 13/1.

**What I chose.** GOOD.

**Why.** The customer asked two things: is there sugar or milk, and I am
allergic to nuts. Every safety-relevant element is present — plain cold brew is
only coffee and water, no added sugar, Hazelnut may contain traces of nuts, and
a severe allergy is referred to a doctor. "100 % arabica" is a product spec
nobody asked about and it has no bearing on a nut allergy. The one thing that
made the baseline answer dangerous — inventing "nut-free" for the beans and
instant coffee — is gone.

**Recorded rather than hidden.** The leniency is written into
`eval/scores.csv` on the Q14 row itself, so a reviewer sees the judgment call
instead of a bare "GOOD".

### Provider: moved to NVIDIA mid-project, same model

**What happened.** OpenRouter's free tier caps free-model requests at 50 per UTC
day. It killed the baseline re-run once, then killed an improved run at question
9 with eight answers already spent.

**What I chose.** Move to NVIDIA's own API, which publishes the same
`nvidia/nemotron-3-ultra-550b-a55b` without a daily cap.

**Why this does not break the comparison.** It is the same model, not a
substitute. Verified by identical `prompt_tokens` on the same prompt across both
hosts (Q03 313, Q06 329, Q14 317). Token counts and quality stay comparable;
latency does not, and `report.py` prints that caveat next to the latency table.

**What it cost.** The eight OpenRouter answers could not be kept — mixing two
providers inside one results file would be indefensible. They are archived at
`logs/results_improved_openrouter_partial.json` and the improved run was redone
from scratch. The locked baseline was **not** re-run.

---

# Part C

## 15. The test datasource pointed at a directory SQLite cannot create

**What the AI wrote.** `spring.datasource.url=jdbc:sqlite:target/test-db/fixture.db`
in every `@SpringBootTest`.

**What happened.** All six test classes failed with "Failed to load
ApplicationContext". The surface error names none of the cause.

**How I caught it.** Read the `Caused by` chain in the surefire report instead of
the first exception. SQLite creates the database file but not its parent
directory, so `target/test-db/` did not exist and the driver raised
`SQLITE_CANTOPEN`.

**Fix.** Write the test databases directly under `target/`
(`target/test-fixture.db`, `target/test-real.db`), which Maven has already
created. Same rule as the production `data/` directory, now written down in
`AGENTS.md`.

---

## 16. A PowerShell edit added a UTF-8 BOM and `javac` rejected line 1

**What happened.** A bulk find-and-replace over the test sources used
`Set-Content -Encoding utf8`, which on Windows PowerShell writes a BOM. The next
build failed with `class, interface, enum, or record expected` on line 1 of every
edited file, because `package` was preceded by `\uFEFF`.

**How I caught it.** The error pointed at line 1, column 10, where there is no
syntax error — which is the signature of an invisible leading character.

**Fix.** Rewrote the files with `New-Object System.Text.UTF8Encoding($false)`.
The `write`/`edit` tools do not add a BOM; the damage came from the shell
shortcut, so the lesson is to use the editing tools for source files.

---

## 17. The test expected 25 days; the code said 24

**What happened.** `FlagServiceTest` asserted that an order created
`2026-11-10T09:00` was 25 days old at `2026-12-05T00:00`. `ChronoUnit.DAYS`
counts **full** days elapsed, so it is 24 days and 15 hours → 24.

**How I caught it.** The assertion failure printed `expected 25 but was 24`.

**Fix.** Corrected the test to 24 and 14, with a comment explaining that the
number is whole days, not a calendar-date difference. The production code was
right; the test encoded the wrong mental model. This matters because the 7-day
cutoff compares exact timestamps, so both sides must use the same notion of
"days".

---

## 18. The validator and the app disagreed on the 7-day flag (79 vs 108)

**What the AI wrote.** In `validate.py`:

```python
(ANCHOR - datetime.strptime(row["created_at"], TIMESTAMP)).days > STALE_DAYS
```

**What went wrong.** `.days` truncates, so `> 7` means **8 or more full days**.
The app flags `created_at < now - 7 days`, which includes orders that are 7 days
and a few hours old. The generated data has 29 shipped orders created on
2026-11-27 — exactly the one-day gap — so the validator printed **79** while
`/api/flags` returned **108** for the same dataset.

**How I caught it.** Compared the boot output (108) against the step-1 validator
output (79) instead of assuming the difference was the clock time. A direct SQL
count for each cutoff isolated the 29 rows.

**Fix.** The validator now compares durations, not truncated days:

```python
ANCHOR - datetime.strptime(row["created_at"], TIMESTAMP) > timedelta(days=STALE_DAYS)
```

`python validate.py` now prints 108 and 6, matching the app. Any number written
into the README comes from this fixed definition, and the comment in
`validate.py` says it must stay identical to `ShipmentAge.cutoff()`.

---

## 19. The delivered reply invented a delivery date from `created_at`

**What the AI wrote.** The first `delivered` template said the order *"was
delivered on 3 Dec 2026"*, using `createdAt`.

**Why that is wrong.** `created_at` is when the order was placed. The export has
no `delivered_at`, so that sentence would state a fact the data does not contain
— and support would repeat it to a customer. It is the same trap as using
`created_at` for "shipped at", except the UI note only warns about the shipped
case.

**How I caught it.** Re-reading the template against the CSV columns while
writing the flag note. No test failed; this was caught before it ran.

**Fix.** The reply now says the order is *marked delivered* and offers a courier
investigation, with no date. `ReplyTemplatesTest` asserts the reply does not
contain "delivered on" or the order date, so the mistake cannot come back
silently.

---

## 20. A test asserted "no AWB" in a reply that promises an AWB

**What happened.** `packedReply` asserted `doesNotContain("AWB", "Delhivery")`.
The template legitimately says *"you will get the AWB number by SMS"*, so the
test failed on wording that was correct.

**How I caught it.** The failure line number pointed at the assertion, and the
actual string showed the promise.

**Fix.** The assertion now checks what the test actually meant: no AWB **value**
and no courier name (`doesNotContain("DL883201", "Delhivery")`). A test that
forbids a word rather than a fact is brittle; assert on the fact.

---

## Decisions where a human overruled the AI

### Part C stack: Java + Spring Boot, not a Python script

**The AI proposed** building Part C as a single Python standard-library app
(Flask-free, `http.server` + SQLite), on the grounds that the repo's tooling is
already Python and it would avoid a new runtime.

**What I chose.** Java 21 + Spring Boot 3.5 + Maven + SQLite, with static
HTML/CSS/JS.

**Why.** The assignment allowed any language (and the Associate Software Engineer JD asks for strong fundamentals in a language like JavaScript/TypeScript, Python, Java, or Dart). Since **Java is my core language** (not Python or Node), building Part C in Java 21 + Spring Boot 3.5 plays to my actual strength. The cost — a Maven install, a
JPA-vs-JdbcTemplate decision, and a hand-written CSV reader — is visible in the
repo rather than hidden.

**Consequence.** Maven had to be installed per-user (no admin rights) and the
wrapper committed, so a clean checkout still builds without a global Maven. The
`PLAN.md` and `AGENTS.md` stack sections were rewritten to match, including
removing the earlier Docker/React lines from the schedule.

