"""First-come, first-served waiting line per title."""
from dataclasses import dataclass
from datetime import date

from .statuses import EntryStatus


@dataclass
class QueueEntry:
    patron_id: int
    title_id: int
    created_on: date
    status: str = EntryStatus.WAITING.value


class QueueService:
    def __init__(self, repository):
        self.repository = repository

    def join_queue(self, patron_id, title_id, today=None):
        """Append an entry unless the patron is already in line."""
        cursor = self.repository.connection.execute(
            "SELECT id FROM queue_entry WHERE patron_id = ? AND title_id = ? "
            "AND status IN ('waiting', 'ready')",
            (patron_id, title_id),
        )
        if cursor.fetchone():
            raise ValueError("already in line")
        entry = QueueEntry(patron_id, title_id, today or date.today())
        values = dict(vars(entry), created_on=entry.created_on.isoformat())
        return self.repository.insert("queue_entry", values)

    def promote_next(self, title_id, today):
        """Move the oldest waiting entry to ready and stamp the date."""
        row = self.repository.connection.execute(
            "SELECT id FROM queue_entry WHERE title_id = ? AND status = 'waiting' "
            "ORDER BY created_on, id LIMIT 1",
            (title_id,),
        ).fetchone()
        if row:
            self.repository.connection.execute(
                "UPDATE queue_entry SET status = 'ready', ready_on = ? WHERE id = ?",
                (today.isoformat(), row[0]),
            )
        return row[0] if row else None
