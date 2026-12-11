from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base

def utcnow():
    return datetime.now(timezone.utc)

class Client(Base):
    __tablename__ = 'clients'
    __table_args__ = (CheckConstraint("length(trim(name)) BETWEEN 1 AND 120", name='ck_client_name'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    company: Mapped[str | None] = mapped_column(String(120))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    tickets: Mapped[list['Ticket']] = relationship(back_populates='client')

class Ticket(Base):
    __tablename__ = 'tickets'
    __table_args__ = (
        CheckConstraint("status IN ('open','in_progress','closed')", name='ck_ticket_status'),
        CheckConstraint('length(trim(title)) BETWEEN 1 AND 160', name='ck_ticket_title'),
        CheckConstraint("priority IN ('low','normal','high')", name='ck_ticket_priority'),
        Index('ix_tickets_status_created', 'status', 'created_at'),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey('clients.id', ondelete='RESTRICT'), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(4000), default='', nullable=False)
    status: Mapped[str] = mapped_column(String(20), default='open', nullable=False)
    priority: Mapped[str] = mapped_column(String(10), default='normal', nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    client: Mapped[Client] = relationship(back_populates='tickets')
    events: Mapped[list['TicketEvent']] = relationship(back_populates='ticket')

class TicketEvent(Base):
    __tablename__ = 'ticket_events'
    __table_args__ = (
        CheckConstraint("event_type IN ('created','closed')", name='ck_event_type'),
        # One closed event per ticket, even if two calls race. The other event type is created only once too.
        UniqueConstraint('ticket_id', 'event_type', name='uq_ticket_event_type'),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey('tickets.id', ondelete='RESTRICT'), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    ticket: Mapped[Ticket] = relationship(back_populates='events')
