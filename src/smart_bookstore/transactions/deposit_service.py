"""Add money to a customer's balance (design 1.5, UC-08)."""

from smart_bookstore.transactions.ledger import DEPOSIT, Ledger, UserRecord


class DepositService:
    """Validate a deposit, credit the balance and log it in the Ledger."""

    def __init__(self, ledger: Ledger):
        self._ledger = ledger

    @staticmethod
    def validate_amount(amount: int) -> bool:
        """Return True if `amount` is a whole number of cents greater than zero."""
        return isinstance(amount, int) and not isinstance(amount, bool) and amount > 0

    def deposit(self, user: UserRecord, amount: int) -> bool:
        """Credit `amount` cents to the user. Return False if the amount is invalid."""
        if not DepositService.validate_amount(amount):
            return False

        user["balance"] += amount
        self._ledger.save_balance(user)
        self._ledger.record_entry(user["user_id"], DEPOSIT, amount)
        return True
