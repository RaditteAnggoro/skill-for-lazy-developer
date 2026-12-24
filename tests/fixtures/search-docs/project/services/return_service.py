"""Service that closes a record when a copy comes back over the counter."""
from datetime import date

from .statuses import CopyStatus, EntryStatus, RecordStatus


class ReturnService:
    def __init__(self, repository, penalty_accrual):
        self.repository = repository
        self.penalty_accrual = penalty_accrual

    def check_in(self, record_id, damaged=False, today=None):
        """Close the record, then decide where the copy goes next."""
        today = today or date.today()
        record = self.repository.fetch_one("circulation_record", record_id)
        if record is None or record["status"] != RecordStatus.OPEN.value:
            raise ValueError("record is not open")
        self.repository.set_status(
            "circulation_record", record_id, RecordStatus.CLOSED.value
        )
        self.penalty_accrual.accrue_penalty(record, today)
        destination = self.route_copy(record["copy_id"], damaged)
        self.repository.set_status("copy", record["copy_id"], destination.value)
        return destination

    def route_copy(self, copy_id, damaged):
        """Damaged copies are repaired; wanted copies are set aside."""
        if damaged:
            return CopyStatus.REPAIR
        copy_row = self.repository.fetch_one("copy", copy_id)
        waiting = self.repository.count_where(
            "queue_entry", "title_id", copy_row["title_id"],
            EntryStatus.WAITING.value,
        )
        return CopyStatus.SET_ASIDE if waiting else CopyStatus.SHELVED
