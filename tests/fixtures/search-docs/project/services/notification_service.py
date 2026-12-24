"""Service that sends messages about records nearing their target date."""
from datetime import date, timedelta


class NotificationService:
    def __init__(self, repository, mailer, settings):
        self.repository = repository
        self.mailer = mailer
        self.settings = settings

    def dispatch_upcoming(self, today=None):
        """Email everyone whose target date is a configured number of days away."""
        today = today or date.today()
        sent = 0
        for offset in self.settings["notice_offsets_days"]:
            target = today + timedelta(days=offset)
            rows = self.repository.connection.execute(
                "SELECT r.id, p.email FROM circulation_record r "
                "JOIN patron p ON p.id = r.patron_id "
                "WHERE r.status = 'open' AND r.due_on = ?",
                (target.isoformat(),),
            ).fetchall()
            for record_id, email in rows:
                self.mailer.send(email, self.render(record_id, offset))
                sent += 1
        return sent

    def render(self, record_id, offset):
        """Plain-text body for one message."""
        return f"Record {record_id} is due in {offset} day(s)."
