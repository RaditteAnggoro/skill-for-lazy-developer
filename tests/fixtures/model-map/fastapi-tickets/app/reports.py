"""Hand-written SQL for the reporting and housekeeping paths."""

from sqlalchemy import text
from sqlalchemy.orm import Session


def transcript(session: Session, ticket_id: int) -> list[dict]:
    query = text(
        """
        SELECT c.id, c.body, c.created_at, u.full_name AS author
        FROM comments c
        JOIN users u ON u.id = c.author_id
        WHERE c.ticket_id = :ticket_id
        ORDER BY c.created_at
        """
    )
    return [dict(row) for row in session.execute(query, {"ticket_id": ticket_id}).mappings()]


def open_tickets_per_agent(session: Session) -> list[dict]:
    query = text(
        """
        SELECT u.id, u.full_name, count(t.id) AS open_tickets
        FROM users u
        LEFT JOIN tickets t ON t.assignee_id = u.id AND t.status = 'open'
        WHERE u.is_agent
        GROUP BY u.id, u.full_name
        ORDER BY open_tickets DESC
        """
    )
    return [dict(row) for row in session.execute(query).mappings()]


def stale_requesters(session: Session, days: int) -> list[dict]:
    query = text(
        """
        SELECT t.id AS ticket_id, u.email
        FROM tickets t
        INNER JOIN users u ON t.requester_id = u.id
        WHERE t.status = 'waiting' AND t.created_at < now() - make_interval(days => :days)
        """
    )
    return [dict(row) for row in session.execute(query, {"days": days}).mappings()]


def record_event(session: Session, ticket_id: int, action: str) -> None:
    session.execute(
        text("INSERT INTO audit_events (ticket_id, action) VALUES (:ticket_id, :action)"),
        {"ticket_id": ticket_id, "action": action},
    )


def clear_tags(session: Session, ticket_id: int) -> None:
    session.execute(
        text("DELETE FROM ticket_tags WHERE ticket_id = :ticket_id"),
        {"ticket_id": ticket_id},
    )
