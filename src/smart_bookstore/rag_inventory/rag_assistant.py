"""The in-app chat assistant (design 1.7, UC-12).

Every answer is labeled with where it came from:
  - "answered via RAG": built from the store's own documents or financial data.
  - "answered via LLM": the local model answered alone, because no document covered it.
Financial questions are answered from S3's FinanceReport, and only for the Super-User.
"What's my balance?" is answered from the signed-in user's own User record.
If Ollama is not running, the closest document section is shown instead, matched by words.
"""

import re
from collections.abc import Callable
from datetime import date
from typing import Protocol, TypedDict

from smart_bookstore.rag_inventory.access_policy import PUBLIC, AccessPolicy
from smart_bookstore.rag_inventory.ollama_client import OllamaUnavailable
from smart_bookstore.rag_inventory.vector_index import Passage, VectorIndex

SOURCE_RAG = "answered via RAG"
SOURCE_LLM = "answered via LLM"
SOURCE_OFFLINE = "offline: closest store document"

ACCESS_DENIED = "Access Denied: Financial reports reserved for Administrator"
OFFLINE_NO_MATCH = (
    "The assistant is offline, and no store document matches your question. "
    "Start Ollama on this computer and try again."
)

TOP_K = 3
# Lowest similarity for a passage to count as relevant. Measured with nomic-embed-text on the
# store documents: store questions scored 0.61 to 0.85, unrelated questions 0.43 to 0.60. The
# model also reports NO_ANSWER when the passages do not answer the question, which catches
# unrelated questions that score just above this line.
MIN_SCORE = 0.55
# Offline keyword search: at least half of the question's words must appear in the section.
MIN_KEYWORD_SCORE = 0.5
_NO_ANSWER = "NO_ANSWER"

_FINANCE_PATTERN = re.compile(
    r"\b(revenue|earnings|income|profits?|financ\w*|ledger|"
    r"total sales|sales (total|figures|report)|"
    r"total fines|fines (collected|charged|earned|total)|"
    r"how much (money )?(has|did|have) (the store|we) (make|made|earn|earned))\b",
    re.IGNORECASE,
)
_DATE_PATTERN = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
# Asking for the value, not how balances work: "How do I add money to my balance?" and
# "What happens if my balance goes negative?" go to the documents instead.
_BALANCE_PATTERN = re.compile(
    r"\b(what'?s|what is|how much is|check|show|tell me)\b.{0,20}?"
    r"\bmy (current |store |account )?balance\b"
    r"|\bhow much (money )?(do i have|have i got|is (left )?in my account)\b"
    r"|^\s*(my )?balance\s*\??\s*$",
    re.IGNORECASE,
)
SIGN_IN_FOR_BALANCE = "Sign in to see your balance."
BALANCE_SOURCE = "Your account"

_RAG_PROMPT = """You are the help assistant inside the Smart Bookstore desktop app.
Answer the question using only the store information below. Be brief and friendly.
The store information is all you know about this store: never add other claims about it,
such as which books are popular, in stock or on sale. It names no books, so if the question
asks for a book or about a specific book, or the store information does not answer it,
reply with exactly {no_answer} and nothing else.

Store information:
{context}

Question: {question}
Answer:"""

_LLM_PROMPT = """You are the help assistant inside the Smart Bookstore desktop app.
Answer the question helpfully from your general knowledge, in a few sentences. General
questions and general book suggestions are fine.
You know nothing about this store's own catalog, stock, prices, sales or policies: never
claim what the store has, sells or which of its books are popular. If asked about those,
say you do not have that information and suggest the Browse page.

Question: {question}
Answer:"""

_FINANCE_PROMPT = """You are the help assistant inside the Smart Bookstore desktop app,
talking to the store administrator. Answer the question in one or two sentences using only
these figures. Copy the dollar amounts exactly.

Figures: {facts}

Question: {question}
Answer:"""


class FinanceSummary(TypedDict):
    revenue_cents: int
    fines_cents: int


class Generator(Protocol):
    """The OllamaClient method this class uses."""

    def generate(self, prompt: str) -> str: ...


class Answer(TypedDict):
    answer: str
    source: str | None  # one of the SOURCE_ labels; None for a refusal or an error
    sources: list[str]  # titles of the documents used


class RagAssistant:
    """Answer one question for one user."""

    def __init__(
        self,
        policy: AccessPolicy,
        index: VectorIndex,
        generator: Generator,
        build_summary: Callable[[str | None], FinanceSummary],
    ) -> None:
        self._policy = policy
        self._index = index
        self._generator = generator
        self._build_summary = build_summary

    def handle_query(self, user: dict, text: str) -> Answer:
        """Answer `text` for `user`, whose `role` decides what may be revealed."""
        role = user.get("role", "VS")
        question = text.strip()
        if _BALANCE_PATTERN.search(question):
            return self._balance_answer(user)
        if _FINANCE_PATTERN.search(question):
            if not self._policy.is_allowed(role, "finance"):
                return _answer(ACCESS_DENIED, None)
            return self._finance_answer(question)

        level = self._policy.get_access_level(role)
        try:
            passages = self._relevant_passages(question, level)
            if passages:
                context = "\n\n".join(f"[{p['title']}]\n{p['text']}" for p in passages)
                prompt = _RAG_PROMPT.format(
                    no_answer=_NO_ANSWER, context=context, question=question
                )
                reply = self._generator.generate(prompt)
                if _NO_ANSWER not in reply:
                    result = _answer(reply, None, _titles(passages))
                    result["source"] = self.label_source(result)
                    return result
            reply = self._generator.generate(_LLM_PROMPT.format(question=question))
            result = _answer(reply, None)
            result["source"] = self.label_source(result)
            return result
        except OllamaUnavailable:
            return self._offline_answer(question, level)

    def is_local_question(self, text: str, *, max_level: int = PUBLIC) -> bool:
        """Return True if a store document at `max_level` or below covers `text`.

        Raises OllamaUnavailable if Ollama is not running.
        """
        return bool(self._relevant_passages(text, max_level))

    def label_source(self, answer: Answer) -> str:
        """Return the label for an answer: RAG if it used store documents, else LLM."""
        return SOURCE_RAG if answer["sources"] else SOURCE_LLM

    def _relevant_passages(self, text: str, max_level: int) -> list[Passage]:
        hits = self._index.search(text, TOP_K, max_level=max_level)
        return [p for p in hits if p["score"] >= MIN_SCORE]

    def _finance_answer(self, question: str) -> Answer:
        period, label = _period(question)
        if period == "invalid":
            return _answer("Please give dates as YYYY-MM-DD, for example 2026-11-01.", None)
        summary = self._build_summary(period)
        facts = (
            f"Revenue from purchases: {_money(summary['revenue_cents'])}. "
            f"Overdraft fines: {_money(summary['fines_cents'])}. Period: {label}."
        )
        try:
            reply = self._generator.generate(_FINANCE_PROMPT.format(facts=facts, question=question))
        except OllamaUnavailable:
            return _answer(facts, SOURCE_OFFLINE, ["Financial report"])
        # The exact figures are always shown, in case the model rounded or changed them.
        return _answer(f"{reply}\n\n{facts}", SOURCE_RAG, ["Financial report"])

    def _balance_answer(self, user: dict) -> Answer:
        """Read the balance from the user's own record.

        The model is not used, so the amount is always exact and works with Ollama off.
        """
        balance = user.get("balance")
        if user.get("user_id") is None or type(balance) is not int:
            return _answer(SIGN_IN_FOR_BALANCE, None)
        text = f"Your balance is {_money(balance)}."
        if balance < 0:
            text += " It is below $0.00, so add money from the Balance page."
        return _answer(text, SOURCE_RAG, [BALANCE_SOURCE])

    def _offline_answer(self, question: str, level: int) -> Answer:
        matches = self._index.match_keywords(question, 1, max_level=level)
        if not matches or matches[0]["score"] < MIN_KEYWORD_SCORE:
            return _answer(OFFLINE_NO_MATCH, None)
        best = matches[0]
        text = (
            "The assistant is offline, so here is the closest section of the store documents:"
            f"\n\n{best['text']}"
        )
        return _answer(text, SOURCE_OFFLINE, [best["title"]])


def _answer(text: str, source: str | None, sources: list[str] | None = None) -> Answer:
    return {"answer": text, "source": source, "sources": sources or []}


def _titles(passages: list[Passage]) -> list[str]:
    return list(dict.fromkeys(p["title"] for p in passages))


def _period(question: str) -> tuple[str | None, str]:
    """Return FinanceReport's period ("start/end" or None for all time) and a label.

    One date means that day only. Returns "invalid" if a date does not exist.
    """
    found = _DATE_PATTERN.findall(question)
    if not found:
        return None, "all time"
    try:
        days = sorted(date.fromisoformat(d) for d in found[:2])
    except ValueError:
        return "invalid", ""
    start, end = days[0].isoformat(), days[-1].isoformat()
    return f"{start}/{end}", (start if start == end else f"{start} to {end}")


def _money(cents: int) -> str:
    return f"{'-' if cents < 0 else ''}${abs(cents) / 100:,.2f}"
