from pydantic import BaseModel, ConfigDict


class UserCreate(BaseModel):
    organization_id: int
    email: str
    full_name: str
    is_agent: bool = False


class UserOut(UserCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int


class TicketCreate(BaseModel):
    organization_id: int
    requester_id: int
    subject: str
    priority: str = "normal"


class TicketUpdate(BaseModel):
    assignee_id: int | None = None
    status: str | None = None


class TicketOut(TicketCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    assignee_id: int | None


class CommentCreate(BaseModel):
    author_id: int
    body: str
