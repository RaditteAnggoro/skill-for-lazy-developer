from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import reports
from app.database import get_session
from app.models import Comment, Ticket
from app.schemas import CommentCreate, TicketCreate, TicketOut, TicketUpdate
from app.tasks import escalate_if_unanswered

router = APIRouter(prefix="/tickets", tags=["tickets"])


def _load(session: Session, ticket_id: int) -> Ticket:
    ticket = session.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


@router.get("", response_model=list[TicketOut])
def list_tickets(status: str = "open", session: Session = Depends(get_session)):
    return session.scalars(select(Ticket).where(Ticket.status == status)).all()


@router.post("", response_model=TicketOut, status_code=201)
def create_ticket(payload: TicketCreate, session: Session = Depends(get_session)):
    ticket = Ticket(**payload.model_dump())
    session.add(ticket)
    session.commit()
    escalate_if_unanswered.apply_async(args=[ticket.id], countdown=3600)
    return ticket


@router.patch("/{ticket_id}", response_model=TicketOut)
def update_ticket(ticket_id: int, payload: TicketUpdate, session: Session = Depends(get_session)):
    ticket = _load(session, ticket_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(ticket, field, value)
    reports.record_event(session, ticket_id, "updated")
    session.commit()
    return ticket


@router.get("/{ticket_id}/comments")
def list_comments(ticket_id: int, session: Session = Depends(get_session)):
    return reports.transcript(session, ticket_id)


@router.post("/{ticket_id}/comments", status_code=201)
def add_comment(ticket_id: int, payload: CommentCreate, session: Session = Depends(get_session)):
    ticket = _load(session, ticket_id)
    comment = Comment(author_id=payload.author_id, body=payload.body)
    ticket.comments.append(comment)
    session.commit()
    return {"id": comment.id}


@router.delete("/{ticket_id}/tags", status_code=204)
def remove_tags(ticket_id: int, session: Session = Depends(get_session)):
    _load(session, ticket_id)
    reports.clear_tags(session, ticket_id)
    session.commit()
