import typer

from app import reports
from app.database import SessionLocal

cli = typer.Typer(help="Support desk maintenance.")


@cli.command()
def remind_stale(days: int = 7) -> None:
    """List requesters whose tickets have been waiting too long."""
    with SessionLocal() as session:
        for row in reports.stale_requesters(session, days):
            typer.echo(f"#{row['ticket_id']} {row['email']}")
