from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClientIn(RequestModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    company: str | None = Field(default=None, max_length=120)
    @field_validator('name')
    @classmethod
    def nonblank(cls, value: str):
        if not value.strip(): raise ValueError('Укажите имя клиента')
        return value.strip()

class ClientOut(ClientIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime
    archived_at: datetime | None

class TicketIn(RequestModel):
    client_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default='', max_length=4000)
    priority: str = Field(default='normal', pattern='^(low|normal|high)$')
    @field_validator('title')
    @classmethod
    def nonblank(cls, value: str):
        if not value.strip(): raise ValueError('Укажите тему обращения')
        return value.strip()

class TicketEdit(RequestModel):
    status: Literal['open', 'in_progress'] | None = None
    title: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    priority: Literal['low', 'normal', 'high'] | None = None
    @field_validator('title')
    @classmethod
    def nonblank(cls, value: str | None):
        if value is None:
            return None
        if not value.strip(): raise ValueError('Укажите тему обращения')
        return value.strip()

class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    client_id: int
    title: str
    description: str
    status: str
    priority: str
    created_at: datetime
    closed_at: datetime | None
    archived_at: datetime | None

class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ticket_id: int
    event_type: str
    created_at: datetime
