"""Eight mandatory check-list cases. PostgreSQL parallel + backup require separate scripts.
These tests execute against an isolated SQLite DB and document actual API/SQL effects.
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sqlalchemy import select, func, text
from app.models import Ticket, TicketEvent


def test_01_crud_ui_backend_db(sample):
    (client,maker,_),customer,ticket=sample
    assert client.get('/api/clients').json()[0]['id']==customer['id']
    assert client.get(f'/api/tickets/{ticket["id"]}').json()['title']=='Не приходит письмо'
    change=client.patch(f'/api/tickets/{ticket["id"]}',json={'title':'Исправлена тема','description':'OK','priority':'high','status':'in_progress'})
    assert change.status_code==200 and change.json()['title']=='Исправлена тема'
    assert change.json()['status'] == 'in_progress'
    with maker() as db:
        assert db.get(Ticket, ticket['id']).status == 'in_progress'
    rejected = client.patch(f'/api/tickets/{ticket["id"]}', json={'title': 'Valid', 'status': 'closed'})
    assert rejected.status_code == 422
    deleted=client.post(f'/api/tickets/{ticket["id"]}/archive')
    assert deleted.status_code==200 and deleted.json()['archived_at'] is not None
    assert client.get('/api/tickets').json()==[]
    assert len(client.get('/api/tickets?archived=true').json())==1
    with maker() as db: assert db.get(Ticket,ticket['id']).archived_at is not None


def test_partial_ticket_edit_and_status_filter(sample):
    (client, _, _), _, ticket = sample
    url = f'/api/tickets/{ticket["id"]}'
    assert client.patch(url, json={'priority': 'high'}).status_code == 200
    update = client.patch(url, json={'status': 'in_progress'})
    assert update.status_code == 200
    assert update.json()['title'] == ticket['title']
    assert update.json()['description'] == ticket['description']
    assert update.json()['priority'] == 'high'
    assert client.get('/api/tickets?status=open').json() == []
    filtered = client.get('/api/tickets?status=in_progress')
    assert filtered.status_code == 200
    assert [row['id'] for row in filtered.json()] == [ticket['id']]


def test_02_invalid_boundary_and_fk(sample):
    (client,maker,_),customer,ticket=sample
    assert client.post('/api/clients',json={'name':' ','email':'notanemail'}).status_code==422
    assert client.post('/api/tickets',json={'client_id':customer['id'],'title':' ','priority':'normal'}).status_code==422
    assert client.post('/api/tickets',json={'client_id':customer['id'],'title':'Valid','priority':'impossible'}).status_code==422
    assert client.post('/api/tickets',json={'client_id':999999,'title':'Valid'}).status_code==404
    assert client.post('/api/tickets',json={'client_id':customer['id'],'title':'x'*160}).status_code==201
    assert client.post('/api/tickets',json={'client_id':customer['id'],'title':'x'*161}).status_code==422
    with maker() as db:
        try:
            db.execute(text("INSERT INTO tickets (client_id,title,description,status,priority,created_at) VALUES (999999,'bad','', 'open','normal','2026-11-22')"))
            db.commit()
            raise AssertionError('foreign key unexpectedly accepted')
        except Exception as exc:
            if isinstance(exc, AssertionError): raise
            db.rollback()


def test_03_backend_restart_persists_records(sample):
    (client,maker,engine),_,ticket=sample
    from sqlalchemy.orm import sessionmaker
    engine.dispose()  # simulate a new DB connection after backend restart
    newmaker=sessionmaker(bind=engine)
    with newmaker() as db: assert db.get(Ticket,ticket['id']).title=='Не приходит письмо'


def test_04_transaction_rollback(sample,monkeypatch):
    (client,maker,_),_,ticket=sample
    monkeypatch.setenv('ENABLE_TEST_FAULT','1')
    monkeypatch.setenv('TEST_FAULT_CLOSE','1')
    resp=client.post(f'/api/tickets/{ticket["id"]}/close')
    assert resp.status_code==503
    with maker() as db:
        assert db.get(Ticket,ticket['id']).status=='open'
        assert db.scalar(select(func.count()).select_from(TicketEvent).where(TicketEvent.ticket_id==ticket['id'],TicketEvent.event_type=='closed'))==0
    monkeypatch.delenv('TEST_FAULT_CLOSE')
    done=client.post(f'/api/tickets/{ticket["id"]}/close')
    assert done.status_code==200
    with maker() as db:
        assert db.get(Ticket,ticket['id']).status=='closed'
        assert db.scalar(select(func.count()).select_from(TicketEvent).where(TicketEvent.ticket_id==ticket['id'],TicketEvent.event_type=='closed'))==1


def test_05_repeat_and_parallel_requests(sample):
    (client,maker,_),_,ticket=sample
    tid=ticket['id']
    def close(): return client.post(f'/api/tickets/{tid}/close').status_code
    with ThreadPoolExecutor(max_workers=2) as ex: statuses=list(ex.map(lambda _:close(),range(2)))
    assert statuses==[200,200],statuses
    assert close()==200
    with maker() as db:
        assert db.get(Ticket,tid).status=='closed'
        assert db.scalar(select(func.count()).select_from(TicketEvent).where(TicketEvent.ticket_id==tid,TicketEvent.event_type=='closed'))==1


def test_06_public_board_boundaries(sample):
    (client,_,_),_,ticket=sample
    assert client.get('/api/health').json()['access']=='public-demo-only'
    assert client.get('/api/tickets').status_code==200
    assert client.get(f'/api/tickets/{ticket["id"]}').status_code==200
    assert client.get('/api/tickets/9999999').status_code==404
    # Deliberately public demo board; all data are synthetic; no private/admin API.


def test_07_migrate_preserve_old_data(tmp_path):
    from sqlalchemy import create_engine
    dbfile=tmp_path/'legacy.db'
    url='sqlite:///'+str(dbfile)
    root=Path(__file__).resolve().parents[1]
    env={**os.environ,'DATABASE_URL':url}
    subprocess.run([sys.executable,'-m','alembic','upgrade','001'],cwd=root,env=env,check=True,capture_output=True)
    engine=create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO clients(id,name,email,created_at) VALUES (100,'Старый клиент','old@example.org','2026-11-01')"))
        conn.execute(text("INSERT INTO tickets(id,client_id,title,description,status,created_at) VALUES (200,100,'Старое обращение','','open','2026-11-01')"))
    engine.dispose()
    subprocess.run([sys.executable,'-m','alembic','upgrade','head'],cwd=root,env=env,check=True,capture_output=True)
    engine=create_engine(url)
    with engine.connect() as conn:
        result=conn.execute(text('SELECT id,client_id,title,priority FROM tickets WHERE id=200')).one()
        assert tuple(result)==(200,100,'Старое обращение','normal')
        assert conn.scalar(text('SELECT count(*) FROM clients'))==1
    engine.dispose()


def test_08_sqlite_backup_restore_isolation(sample,tmp_path):
    """Fast local smoke test. Real PostgreSQL pg_dump/pg_restore is in scripts/check_backup.sh."""
    import sqlite3
    (client,maker,engine),_,ticket=sample
    backup=tmp_path/'backup.sqlite'
    src=engine.raw_connection()
    try:
        with sqlite3.connect(backup) as dst: src.driver_connection.backup(dst)
    finally:
        src.close()
    with sqlite3.connect(backup) as conn:
        assert conn.execute('SELECT count(*) FROM tickets').fetchone()[0]==1
        assert conn.execute('SELECT title FROM tickets WHERE id=?',(ticket['id'],)).fetchone()[0]=='Не приходит письмо'
