from fastapi import FastAPI

from app.routers import tickets, users

app = FastAPI(title="Support tickets")
app.include_router(users.router, prefix="/api/v1")
app.include_router(tickets.router, prefix="/api/v1")


@app.get("/healthz")
def healthz() -> dict[str, bool]:
    return {"ok": True}
