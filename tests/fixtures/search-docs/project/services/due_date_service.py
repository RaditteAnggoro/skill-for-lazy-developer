"""Service that pushes back the target date of an open record."""
from datetime import date, timedelta

from .statuses import EntryStatus, RecordStatus


class DueDateService:
    def __init__(self, repository, settings):
        self.repository = repository
        self.settings = settings

    def extend_due_date(self, record_id, today=None):
        """Add one more period if the record passes every guard."""
        today = today or date.today()
        record = self.repository.fetch_one("circulation_record", record_id)
        if record is None or record["status"] != RecordStatus.OPEN.value:
            raise ValueError("record is not open")
        if record["extensions"] >= self.settings["max_extensions"]:
            raise ValueError("no extensions left")
        if date.fromisoformat(record["due_on"]) < today:
            raise ValueError("target date already passed")
        copy_row = self.repository.fetch_one("copy", record["copy_id"])
        waiting = self.repository.count_where(
            "queue_entry", "title_id", copy_row["title_id"],
            EntryStatus.WAITING.value,
        )
        if waiting:
            raise ValueError("another patron is waiting for this title")
        new_due = date.fromisoformat(record["due_on"]) + timedelta(
            days=self.settings["extension_days"]
        )
        self.repository.connection.execute(
            "UPDATE circulation_record SET due_on = ?, extensions = extensions + 1 "
            "WHERE id = ?",
            (new_due.isoformat(), record_id),
        )
        return new_due
