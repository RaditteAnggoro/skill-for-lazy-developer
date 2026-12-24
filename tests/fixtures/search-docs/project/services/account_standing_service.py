"""Service that decides whether an account may start new activity."""
from decimal import Decimal


class AccountStandingService:
    def __init__(self, repository, settings):
        self.repository = repository
        self.settings = settings

    def open_balance(self, patron_id):
        """Sum every ledger entry that is still open."""
        cursor = self.repository.connection.execute(
            "SELECT amount FROM ledger_entry WHERE patron_id = ? AND status = 'open'",
            (patron_id,),
        )
        return sum((Decimal(row[0]) for row in cursor.fetchall()), Decimal("0"))

    def is_restricted(self, patron_id):
        """True when the open balance is above the configured ceiling."""
        ceiling = Decimal(self.settings["balance_ceiling"])
        return self.open_balance(patron_id) > ceiling

    def require_good_standing(self, patron_id):
        """Raise so callers stop before creating or changing a record."""
        if self.is_restricted(patron_id):
            raise PermissionError("account is restricted until the balance drops")

    def settle(self, entry_id):
        """Flag one ledger entry as paid."""
        self.repository.set_status("ledger_entry", entry_id, "settled")
