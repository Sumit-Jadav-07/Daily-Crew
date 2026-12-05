"""BM25 retrieval over the Daily Brew knowledge base.

One job: given a customer question, decide which KB entries belong in the
prompt. No LLM calls, no prompt text, no answer generation.

Two things make this more than a toy BM25:

1. Hinglish questions ("cold brew kitne din chalega?") share almost no
   vocabulary with the English KB. A small phrase/word map bridges that before
   scoring, instead of hoping the model guesses.

2. When the best match is weak, we send the whole KB instead of three
   half-relevant entries. That keeps answers from getting worse, and the
   fallback is visible in the returned object so it can be counted in the
   results rather than hidden.

Run it to inspect scores (no API calls):
    python retriever.py                 # table for eval/questions.txt
    python retriever.py "how long ..."  # single question
"""

from __future__ import annotations

import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path
try:
    from rank_bm25 import BM25Okapi
except ModuleNotFoundError:
    # The usual cause is the wrong interpreter: pip install -r requirements.txt
    # installs into .venv, and double-clicking this file uses the system Python.
    raise SystemExit(
        "rank_bm25 is not installed for the interpreter that is running this file.\n"
        f"  interpreter : {sys.executable}\n"
        "\n"
        "Install and run it with the project venv instead:\n"
        "  .venv\\Scripts\\activate\n"
        "  pip install -r requirements.txt\n"
        "  python retriever.py\n"
        "\n"
        "Or call the venv interpreter directly:\n"
        '  .venv\\Scripts\\python.exe retriever.py\n'
    )

HERE = Path(__file__).resolve().parent
KB_DIR = HERE / "kb"

TOP_K = 3

# Below this best-match score the query is treated as "nothing relevant here"
# and the full KB is sent instead. Re-measured after kb-018 was added, because
# one extra document changes BM25's idf for every term: real questions scored
# 3.56-14.03, the angry order complaint sat at 3.18 once kb-004 was reachable,
# Hinglish scored 1.56 and 1.40, and the off-topic cricket question scored 0.00.
# 2.5 keeps the order complaint in top-3 while still rejecting noise.
MIN_TOP_SCORE = 2.5

# --------------------------------------------------------------------------
# Hinglish -> English. Phrases first, then individual words.
# --------------------------------------------------------------------------

_HINGLISH_PHRASES = (
    ("kitne din", "how many days"),
    ("kitna din", "how many days"),
    ("kahan hai", "where is"),
    ("kab aayega", "when will arrive"),
    ("nahi aaya", "not arrived"),
    ("paise wapas", "money back refund"),
)

_HINGLISH_WORDS = {
    "kitne": "how many",
    "kitna": "how much",
    "din": "days",
    "chalega": "lasts",
    "chalta": "lasts",
    "kahan": "where",
    "kab": "when",
    "gaye": "passed",
    "gaya": "gone",
    "aaya": "arrived",
    "nahi": "not",
    "bhai": "",
    "mujhe": "",
    "mera": "my",
    "meri": "my",
    "paisa": "money",
    "paise": "money",
    "zyada": "more",
    "kam": "less",
    "khula": "opened",
    "khulne": "opening",
    "baad": "after",
    "pehle": "before",
    "rakhna": "keep",
    "band": "closed",
    "thanda": "cold",
}

# Word forms the light stemmer cannot connect. Deliberately short and general.
_SYNONYMS = {
    "pregnant": "pregnancy",
    "deliver": "delivery",
    "delivers": "delivery",
    "delivered": "delivery",
    "meds": "medicine",
    "medicines": "medicine",
    # The KB never writes the word "price": it lists "₹540 (MRP ₹600)".
    # Mapping price terms onto "mrp" is what lets a price question find the
    # product entry at all. Without it, Q13 retrieves shipping and brewing
    # entries and never sees the product prices.
    "price": "mrp",
    "prices": "mrp",
    "cost": "mrp",
    "costs": "mrp",
    "rate": "mrp",
    # Same shape of gap, for order complaints. No KB entry contains "late",
    # "delayed", "tracking" or even "status" as a word; the entry that explains
    # order status is kb-004, which says "For order status, ask for the order
    # number". Without this map, an angry "where is my order" complaint is won
    # by the bulk-orders entry, because "order" is common (8 of 18 entries)
    # while "status" appears in exactly one. Measured: this moves kb-004 from
    # outside the top 6 to first, and changes no other question's retrieval.
    "late": "status",
    "delayed": "status",
    "delay": "status",
    "tracking": "status",
    "track": "status",
}

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "do", "does", "did", "to", "of", "for", "and", "or", "in", "on", "at",
    "it", "its", "this", "that", "these", "those", "i", "my", "me", "you",
    "your", "we", "our", "us", "can", "could", "would", "should", "will",
    "what", "how", "when", "where", "which", "who", "why", "if", "with",
    "have", "has", "had", "from", "but", "so", "there", "any",
}

_WORD_RE = re.compile(r"[a-z0-9]+")


# --------------------------------------------------------------------------
# Text -> tokens
# --------------------------------------------------------------------------


def _expand_hinglish(text: str) -> str:
    lowered = text.lower()
    # Strip punctuation before word lookup: "chalega?" must still match "chalega".
    lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
    lowered = re.sub(r"\s+", " ", lowered).strip()
    for phrase, replacement in _HINGLISH_PHRASES:
        lowered = lowered.replace(phrase, replacement)
    words = [_HINGLISH_WORDS.get(word, word) for word in lowered.split()]
    return " ".join(word for word in words if word)


def looks_hinglish(text: str) -> bool:
    """True when the question uses the Hinglish vocabulary retrieval already knows.

    Deliberately lexical rather than statistical: it reads the same word list
    that drives the alias expansion, so "Hinglish" means one thing in this
    repo, and the decision can be explained in one sentence during a review.
    """
    lowered = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    lowered = re.sub(r"\s+", " ", lowered).strip()
    if set(lowered.split()) & set(_HINGLISH_WORDS):
        return True
    return any(phrase in lowered for phrase, _ in _HINGLISH_PHRASES)


def _undouble(token: str) -> str:
    if len(token) > 3 and token[-1] == token[-2] and token[-1] not in "ls":
        return token[:-1]
    return token


def _stem(token: str) -> str:
    """Crude, symmetric, and good enough for 18 short entries.

    Applied to documents and queries alike, so the only thing that matters is
    that both sides move the same way (leaked / leaking -> leak).
    """
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 5 and token.endswith("ing"):
        return _undouble(token[:-3])
    if len(token) > 4 and token.endswith("ed"):
        return _undouble(token[:-2])
    if len(token) > 4 and token.endswith(("ses", "xes", "zes", "ches", "shes")):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _tokenize(text: str) -> list[str]:
    tokens = []
    for raw in _WORD_RE.findall(_expand_hinglish(text)):
        if len(raw) < 2 or raw in _STOPWORDS:
            continue
        tokens.append(_stem(_SYNONYMS.get(raw, raw)))
    return tokens


# --------------------------------------------------------------------------
# Knowledge base
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class KbEntry:
    id: str
    topic: str
    text: str

    def as_block(self) -> str:
        return f"[{self.id} | {self.topic}]\n{self.text}"


@dataclass(frozen=True)
class Hit:
    entry: KbEntry
    score: float


@dataclass(frozen=True)
class Retrieval:
    question: str
    hits: tuple[Hit, ...]
    top_score: float
    fallback: bool
    context: str
    entry_ids: tuple[str, ...]
    matched_terms: int
    query_terms: int


def load_entries(kb_dir: Path = KB_DIR) -> list[KbEntry]:
    entries: list[KbEntry] = []
    for path in sorted(kb_dir.glob("kb-*.md")):
        raw = path.read_text(encoding="utf-8")
        match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
        if match is None:
            raise ValueError(f"missing frontmatter: {path.name}")
        fields: dict[str, str] = {}
        for line in match.group(1).splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                fields[key.strip()] = value.strip()
        entries.append(
            KbEntry(id=fields["id"], topic=fields["topic"], text=match.group(2).strip())
        )
    return entries


def fingerprint() -> str:
    """Hash of everything that decides what gets retrieved.

    A saved run must not survive a change to the retriever's rules or to any KB
    file: the results file describes one configuration, and a resume that mixed
    two would look like a successful re-run that never happened.
    """
    digest = hashlib.sha256()
    digest.update(Path(__file__).read_bytes())
    for path in sorted(KB_DIR.glob("kb-*.md")):
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


class _Index:
    def __init__(self, entries: list[KbEntry]) -> None:
        self.entries = entries
        self.docs = [_tokenize(entry.text) for entry in entries]
        self.bm25 = BM25Okapi(self.docs)
        self.vocabulary = {token for doc in self.docs for token in doc}
        self.full_context = "\n\n".join(entry.as_block() for entry in entries)


_index: _Index | None = None


def _get_index() -> _Index:
    global _index
    if _index is None:
        _index = _Index(load_entries())
    return _index


# --------------------------------------------------------------------------
# Retrieval
# --------------------------------------------------------------------------


def retrieve(question: str, k: int = TOP_K) -> Retrieval:
    index = _get_index()
    terms = _tokenize(question)
    scores = list(index.bm25.get_scores(terms)) if terms else [0.0] * len(index.entries)

    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
    hits = tuple(Hit(index.entries[i], float(scores[i])) for i in order)
    top_score = hits[0].score if hits else 0.0

    matched = sum(1 for term in set(terms) if term in index.vocabulary)
    fallback = top_score < MIN_TOP_SCORE

    if fallback:
        context = index.full_context
        entry_ids = tuple(entry.id for entry in index.entries)
    else:
        context = "\n\n".join(hit.entry.as_block() for hit in hits)
        entry_ids = tuple(hit.entry.id for hit in hits)

    return Retrieval(
        question=question,
        hits=hits,
        top_score=top_score,
        fallback=fallback,
        context=context,
        entry_ids=entry_ids,
        matched_terms=matched,
        query_terms=len(set(terms)),
    )


# --------------------------------------------------------------------------
# Inspection
# --------------------------------------------------------------------------


def _print_table() -> None:
    questions = [
        line.strip()
        for line in (HERE / "eval" / "questions.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    print(f"threshold MIN_TOP_SCORE = {MIN_TOP_SCORE}\n")
    header = f"{'q':>3}  {'top score':>9}  {'#2':>6}  {'#3':>6}  {'matched':>7}  {'action':<8}  top entry"
    print(header)
    print("-" * len(header))
    for i, question in enumerate(questions, 1):
        result = retrieve(question)
        second = result.hits[1].score if len(result.hits) > 1 else 0.0
        third = result.hits[2].score if len(result.hits) > 2 else 0.0
        action = "FULL KB" if result.fallback else "top 3"
        print(
            f"{i:>3}  {result.top_score:>9.2f}  {second:>6.2f}  {third:>6.2f}  "
            f"{result.matched_terms:>3}/{result.query_terms:<3}  {action:<8}  "
            f"{result.hits[0].entry.id} {result.hits[0].entry.topic}"
        )
        print(f"     {question}")
        print(f"     -> {', '.join(result.entry_ids)}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        result = retrieve(" ".join(sys.argv[1:]))
        print(f"fallback={result.fallback}  top_score={result.top_score:.2f}")
        for hit in result.hits:
            print(f"  {hit.score:6.2f}  {hit.entry.id}  {hit.entry.topic}")
        raise SystemExit(0)

    _print_table()
