"""MiniCRM: shared educational board with fictional records only.

No login means *all* records are deliberately public to anyone with access to the app.
Never deploy with real client data or expose on the Internet without auth.
"""
import os
from datetime import datetime, timezone
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .db import get_db
from .models import Client, Ticket, TicketEvent
from .schemas import ClientIn, ClientOut, TicketIn, TicketEdit, TicketOut, EventOut

app = FastAPI(title='MiniCRM — общая учебная доска', version='1.0.0')
configured_origins = os.getenv(
    'CORS_ORIGINS',
    'http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080,http://127.0.0.1:8080',
)
allowed_origins = [origin.strip() for origin in configured_origins.split(',') if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=['GET', 'POST', 'PATCH'],
    allow_headers=['Content-Type'],
)


@app.middleware('http')
async def guard_browser_writes(request: Request, call_next):
    origin = request.headers.get('origin')
    if (
        request.url.path.startswith('/api/')
        and request.method not in {'GET', 'HEAD', 'OPTIONS'}
        and origin is not None
        and origin not in allowed_origins
    ):
        return JSONResponse(status_code=403, content={'detail': 'Источник запроса не разрешён'})
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError):
    details = [
        {'loc': error['loc'], 'msg': error['msg'], 'type': error['type']}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={'detail': details})


@app.get('/api/health')
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {'status': 'ok', 'access': 'public-demo-only'}

@app.get('/api/clients', response_model=list[ClientOut])
def clients(db: Session = Depends(get_db), archived: bool = False):
    return db.scalars(select(Client).where(Client.archived_at.is_not(None) if archived else Client.archived_at.is_(None)).order_by(Client.id.desc())).all()

@app.post('/api/clients', response_model=ClientOut, status_code=201)
def create_client(data: ClientIn, db: Session = Depends(get_db)):
    obj = Client(**data.model_dump())
    db.add(obj)
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Клиент с таким email уже существует')
    db.refresh(obj)
    return obj

@app.patch('/api/clients/{client_id}', response_model=ClientOut)
def edit_client(client_id: int, data: ClientIn, db: Session = Depends(get_db)):
    obj = db.get(Client, client_id, with_for_update=True)
    if obj is None or obj.archived_at is not None: raise HTTPException(404, 'Клиент не найден')
    for k,v in data.model_dump().items(): setattr(obj,k,v)
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Клиент с таким email уже существует')
    db.refresh(obj)
    return obj

@app.post('/api/clients/{client_id}/archive', response_model=ClientOut)
def archive_client(client_id: int, db: Session = Depends(get_db)):
    obj = db.get(Client, client_id, with_for_update=True)
    if obj is None: raise HTTPException(404, 'Клиент не найден')
    if obj.archived_at is None:
        # Existing tickets keep their client reference and current archive state.
        obj.archived_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(obj)
    return obj

@app.get('/api/tickets', response_model=list[TicketOut])
def tickets(db: Session = Depends(get_db), status: str | None = Query(None, pattern='^(open|in_progress|closed)$'), archived: bool = False):
    stmt = select(Ticket).where(Ticket.archived_at.is_not(None) if archived else Ticket.archived_at.is_(None))
    if status: stmt = stmt.where(Ticket.status == status)
    return db.scalars(stmt.order_by(Ticket.created_at.desc(), Ticket.id.desc())).all()

@app.get('/api/tickets/{ticket_id}', response_model=TicketOut)
def get_ticket(ticket_id: int, db: Session = Depends(get_db)):
    obj = db.get(Ticket, ticket_id)
    if obj is None: raise HTTPException(404, 'Обращение не найдено')
    return obj

@app.post('/api/tickets', response_model=TicketOut, status_code=201)
def create_ticket(data: TicketIn, db: Session = Depends(get_db)):
    client = db.get(Client, data.client_id, with_for_update=True)
    if client is None or client.archived_at is not None: raise HTTPException(404, 'Активный клиент не найден')
    obj = Ticket(**data.model_dump(), status='open')
    db.add(obj)
    db.flush()
    db.add(TicketEvent(ticket_id=obj.id, event_type='created'))
    db.commit()
    db.refresh(obj)
    return obj

@app.patch('/api/tickets/{ticket_id}', response_model=TicketOut)
def edit_ticket(ticket_id: int, data: TicketEdit, db: Session = Depends(get_db)):
    obj = db.get(Ticket, ticket_id, with_for_update=True)
    if obj is None or obj.archived_at is not None: raise HTTPException(404, 'Обращение не найдено')
    if obj.status == 'closed': raise HTTPException(409, 'Закрытое обращение нельзя изменять')
    for key, value in data.model_dump(exclude_none=True).items():
        setattr(obj, key, value)
    db.commit()
    db.refresh(obj)
    return obj

@app.post('/api/tickets/{ticket_id}/archive', response_model=TicketOut)
def archive_ticket(ticket_id: int, db: Session = Depends(get_db)):
    obj = db.get(Ticket, ticket_id, with_for_update=True)
    if obj is None: raise HTTPException(404, 'Обращение не найдено')
    if obj.archived_at is None:
        obj.archived_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(obj)
    return obj

@app.post('/api/tickets/{ticket_id}/close', response_model=TicketOut)
def close_ticket(ticket_id: int, db: Session = Depends(get_db)):
    # Critical rule: 1 closed ticket = exactly 1 'closed' history event.
    # Conditional UPDATE locks the matching row on PostgreSQL and ensures only one
    # concurrent request transitions open -> closed. Only the winner writes event.
    try:
        result = db.execute(update(Ticket).where(Ticket.id == ticket_id, Ticket.status != 'closed', Ticket.archived_at.is_(None)).values(status='closed', closed_at=datetime.now(timezone.utc)).execution_options(synchronize_session=False))
        if result.rowcount == 1:
            db.flush()
            if os.getenv('ENABLE_TEST_FAULT') == '1' and os.getenv('TEST_FAULT_CLOSE') == '1':
                raise RuntimeError('Controlled fault after status UPDATE, before event INSERT')
            db.add(TicketEvent(ticket_id=ticket_id, event_type='closed'))
            db.commit()
        else:
            db.rollback()
        obj = db.get(Ticket, ticket_id)
        if obj is None: raise HTTPException(404, 'Обращение не найдено')
        if obj.archived_at is not None: raise HTTPException(409, 'Архивное обращение нельзя закрыть')
        return obj
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Нарушено ограничение уникальности события')
    except RuntimeError:
        db.rollback()
        raise HTTPException(503, 'Контролируемый сбой: транзакция полностью отменена')

@app.get('/api/tickets/{ticket_id}/events', response_model=list[EventOut])
def events(ticket_id: int, db: Session = Depends(get_db)):
    if db.get(Ticket, ticket_id) is None: raise HTTPException(404, 'Обращение не найдено')
    return db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == ticket_id).order_by(TicketEvent.id)).all()
