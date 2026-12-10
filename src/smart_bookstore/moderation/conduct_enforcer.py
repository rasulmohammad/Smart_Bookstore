from smart_bookstore.auth.account_manager import AccountManager

from . import json_store


class ConductEnforcer:
    """Apply the penalty for a blocked review (root AGENTS.md Section 3)."""

    def __init__(self):
        self.account_manager = AccountManager(json_store)

    def on_blocked(self, user):
        """Add one warning. AccountManager demotes a VC or suspends an RC past 2 warnings."""
        return self.account_manager.add_warning(user)
