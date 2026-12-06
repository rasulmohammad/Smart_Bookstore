"""Add money to a customer's balance (design 1.5, UC-08)."""

from smart_bookstore.storage import JsonStore
from smart_bookstore.transactions.ledger import DEPOSIT, Ledger
from smart_bookstore.transactions.user_records import UserRecord, save_balance


class DepositService:
    """Validate a deposit, credit the balance and log it in the Ledger."""

    def __init__(self, store: JsonStore, ledger: Ledger) -> None:
        self._store = store
        self._ledger = ledger

    @staticmethod
    def validate_amount(self, amount: int) -> bool:
        """Return True if `amount` is a whole number of cents greater than zero."""
        return isinstance(amount, int) and not isinstance(amount, bool) and amount > 0

    def deposit(self, user: UserRecord, amount: int) -> bool:
        """Credit `amount` cents to the user. Return False if the amount is invalid."""
        if not self.validate_amount(amount):
            return False

        user["balance_cents"] += amount
        save_balance(self._store, user)
        self._ledger.record_entry(user["user_id"], DEPOSIT, amount)
        return True

