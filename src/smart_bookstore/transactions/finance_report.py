"""Revenue and fine totals for the Super-User (design 1.5, used by RagAssistant)."""

from typing import TypedDict

from smart_bookstore.transactions.ledger import FINE, PURCHASE, Ledger, LedgerEntry


class FinanceSummary(TypedDict):
    revenue_cents: int
    fines_cents: int


class FinanceReport:
    """Add up Ledger entries. All amounts are positive cents."""

    def __init__(self, ledger: Ledger) -> None:
        self._ledger = ledger

    def build_summary(self, period: str | None = None) -> FinanceSummary:
        """Return revenue and fines for a period like "2026-11-01/2026-11-30".

        `None` covers all time.
        """
        entries = self._ledger.get_entries(period)
        return {
            "revenue_cents": _total(entries, PURCHASE),
            "fines_cents": _total(entries, FINE),
        }

    def total_revenue(self) -> int:
        """Return all money received from purchases, in cents."""
        return self.build_summary()["revenue_cents"]

    def total_fines(self) -> int:
        """Return all money charged in overdraft fines, in cents."""
        return self.build_summary()["fines_cents"]


def _total(entries: list[LedgerEntry], entry_type: str) -> int:
    # Purchases and fines are stored as negative balance changes; report them as positive.
    return -sum(e["amount_cents"] for e in entries if e["type"] == entry_type)
