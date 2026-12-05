"""Answer order-status questions without calling the model at all.

"Why is my order late" has exactly one correct shape of answer for this
business: apologise, ask for the order number, hand over to support. There is
nothing to retrieve beyond `kb-004` and nothing for a language model to decide.
Paying ~330 input tokens to have it rephrase the same three sentences is the
single clearest waste in the baseline.

So this module answers that one intent from a fixed template. Two templates,
because the language rule still applies: an English question gets English, a
Hinglish question gets Hinglish in Latin script.

Deliberately narrow. The matcher fires only when the question mentions an order
**and** carries a status/problem signal. That keeps it away from:

  * Q09 "Do you deliver to 781001..."        -> no order reference
  * Q11 "My bottle leaked during delivery"    -> no order reference
  * Q13 "...is shipping free on that order?"  -> order, but no status signal

A missed shortcut costs one model call. A wrong shortcut answers a customer
with the wrong canned text, so the bias is deliberately towards missing.
"""

from __future__ import annotations

from dataclasses import dataclass

from retriever import looks_hinglish

# The question must mention an order...
ORDER_NOUNS = ("order", "orders")

# ...and something must be wrong with it.
STATUS_SIGNALS = (
    "late",
    "delayed",
    "delay",
    "status",
    "tracking",
    "track",
    "not arrived",
    "hasn't arrived",
    "has not arrived",
    "still waiting",
    "where is",
    "where's",
    "kahan",
    "kaha",
    "kab",
    "nahi aaya",
    "gaye",
)

ENGLISH_REPLY = (
    "I'm really sorry about the delay — that isn't the experience we want you "
    "to have. Please share your order number and I'll connect you with our "
    "support team, who can check the shipment and get this resolved for you."
)

HINGLISH_REPLY = (
    "Bhai, sorry ki order abhi tak nahi pahuncha — ye theek nahi hai. Apna "
    "order number share kar dijiye, main aapko support team se connect kar "
    "deta hoon; wo shipment check karke aapko exact update de denge."
)


@dataclass(frozen=True)
class Shortcut:
    """A question answered without the model."""

    kind: str
    answer: str


def match(question: str) -> Shortcut | None:
    """Return a canned reply if this is an order-status question, else None."""
    text = question.lower()
    has_order = any(noun in text for noun in ORDER_NOUNS)
    if not has_order:
        return None
    if not any(signal in text for signal in STATUS_SIGNALS):
        return None

    if looks_hinglish(question):
        return Shortcut(kind="order-status-hinglish", answer=HINGLISH_REPLY)
    return Shortcut(kind="order-status-english", answer=ENGLISH_REPLY)
