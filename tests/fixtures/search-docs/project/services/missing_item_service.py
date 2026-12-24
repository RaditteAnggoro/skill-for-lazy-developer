"""Service for copies that will not come back."""
from decimal import Decimal

from .statuses import RecordStatus


class MissingItemService:
    def __init__(self, repository, settings):
        self.repository = repository
        self.settings = settings

    def declare_missing(self, record_id):
        """Mark the record missing and post the cost of a new copy."""
        record = self.repository.fetch_one("circulation_record", record_id)
        if record is None or record["status"] != RecordStatus.OPEN.value:
            raise ValueError("record is not open")
        copy_row = self.repository.fetch_one("copy", record["copy_id"])
        amount = self.recovery_amount(copy_row)
        self.repository.set_status(
            "circulation_record", record_id, RecordStatus.MISSING.value
        )
        self.repository.insert(
            "ledger_entry",
            {
                "patron_id": record["patron_id"],
                "record_id": record_id,
                "kind": "recovery",
                "amount": str(amount),
                "status": "open",
            },
        )
        return amount

    def recovery_amount(self, copy_row):
        """List price plus a flat processing surcharge."""
        price = Decimal(copy_row["list_price"])
        return price + Decimal(self.settings["processing_surcharge"])
