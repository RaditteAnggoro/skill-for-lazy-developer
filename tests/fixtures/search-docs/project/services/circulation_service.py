"""Service that opens a new circulation record for a copy."""
from datetime import date, timedelta

from .statuses import CopyStatus, RecordStatus


class CirculationService:
    def __init__(self, repository, settings):
        self.repository = repository
        self.settings = settings

    def resolve_duration(self, copy_row):
        """Look up the number of days configured for the copy's format."""
        durations = self.settings["duration_days"]
        return durations.get(copy_row["format"], durations["default"])

    def open_record(self, patron_id, copy_id, today=None):
        """Create the record, compute its target date and mark the copy out."""
        today = today or date.today()
        copy_row = self.repository.fetch_one("copy", copy_id)
        if copy_row is None or copy_row["status"] != CopyStatus.SHELVED.value:
            raise ValueError("copy is not available")
        due = today + timedelta(days=self.resolve_duration(copy_row))
        record_id = self.repository.insert(
            "circulation_record",
            {
                "patron_id": patron_id,
                "copy_id": copy_id,
                "opened_on": today.isoformat(),
                "due_on": due.isoformat(),
                "extensions": 0,
                "status": RecordStatus.OPEN.value,
            },
        )
        self.repository.set_status("copy", copy_id, CopyStatus.OUT.value)
        return record_id
