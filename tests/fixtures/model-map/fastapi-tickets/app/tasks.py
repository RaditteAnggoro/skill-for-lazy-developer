import os

from celery import Celery

from app import reports
from app.database import SessionLocal
from app.models import Ticket

celery_app = Celery("tickets", broker=os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0"))


@celery_app.task(name="tickets.escalate_if_unanswered")
def escalate_if_unanswered(ticket_id: int) -> None:
    with SessionLocal() as session:
        ticket = session.get(Ticket, ticket_id)
        if ticket is None or ticket.status != "open" or ticket.comments:
            return
        ticket.priority = "high"
        reports.record_event(session, ticket_id, "escalated")
        session.commit()
