"""Computes and posts the amount owed for a late record."""
from datetime import date
from decimal import Decimal


class PenaltyAccrual:
    def __init__(self, repository, settings):
        self.repository = repository
        self.settings = settings

    def days_past(self, record, today):
        """Calendar days between the target date and today, never negative."""
        return max((today - date.fromisoformat(record["due_on"])).days, 0)

    def accrue_penalty(self, record, today):
        """Multiply late days by the daily rate and write a ledger entry."""
        days = self.days_past(record, today)
        if days <= self.settings["grace_days"]:
            return Decimal("0")
        copy_row = self.repository.fetch_one("copy", record["copy_id"])
        rates = self.settings["daily_rate"]
        rate = Decimal(rates.get(copy_row["format"], rates["default"]))
        amount = min(rate * days, Decimal(self.settings["max_total_per_record"]))
        self.repository.insert(
            "ledger_entry",
            {
                "patron_id": record["patron_id"],
                "record_id": record["id"],
                "kind": "penalty",
                "amount": str(amount),
                "status": "open",
            },
        )
        return amount
