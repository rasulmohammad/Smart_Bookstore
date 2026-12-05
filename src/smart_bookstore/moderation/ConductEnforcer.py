#wait for the auth package to be implement
from smart_bookstore.auth import AccountManager

class ConductEnforcer:
    def __init__(self):
        # wait for the transactions package to be implement
        self.account_manager = AccountManager()

    def on_blocked(self, user):
        # wait for the transactions package to be implement
        self.account_manager.add_warning(user)