from smart_bookstore.auth.account_manager import AccountManager

from . import json_store


class ConductEnforcer:
    def __init__(self):
        self.account_manager = AccountManager(json_store)

    def on_blocked(self, user):
        self.account_manager.add_warning(user)
        print("user get warning")