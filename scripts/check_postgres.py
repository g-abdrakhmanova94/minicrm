"""Check PostgreSQL migration, constraints, persistence and rollback on the local demo.

Run with Python after docker compose up -d --build --wait. Adds fictional
records and creates an isolated legacy database for migration verification.
"""
import json
import os
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

BASE = 'http://127.0.0.1:8080/api'


def compose(*args, env=None, check=True):
    return subprocess.run(
        ['docker', 'compose', *args], env=env, check=check,
        capture_output=True, encoding='utf-8', errors='replace',
    )


def sql(database, query, *, check=True):
    return compose(
        'exec', '-T', 'db', 'psql', '-XAt', '-v', 'ON_ERROR_STOP=1',
        '-U', USER, '-d', database, '-c', query, check=check,
    )


def request(path, data=None):
    body = None if data is None else json.dumps(data).encode()
    try:
        with urlopen(Request(BASE + path, data=body, headers={'Content-Type': 'application/json'}), timeout=12) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, error.read().decode()


def ready():
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        try:
            if request('/health')[0] == 200:
                return
        except (URLError, TimeoutError):
            pass
        time.sleep(1)
    raise RuntimeError('API did not recover after starting the backend')


def row_state(ticket_id):
    return sql(DB, f"""SELECT t.status, t.closed_at IS NOT NULL,
        (SELECT count(*) FROM ticket_events e WHERE e.ticket_id=t.id AND e.event_type='closed')
        FROM tickets t WHERE t.id={ticket_id}""").stdout.strip()


def check_migration():
    legacy = 'minicrm_legacy_' + uuid4().hex[:8]
    compose('exec', '-T', 'db', 'createdb', '-U', USER, legacy)

    def migration(target):
        compose('exec', '-T', '-e', f'LEGACY_DB={legacy}', 'backend', 'python', '-c', f"""
import os
from sqlalchemy.engine import make_url
from app.db import DATABASE_URL
from alembic import command
from alembic.config import Config
os.environ['DATABASE_URL'] = make_url(DATABASE_URL).set(database=os.environ['LEGACY_DB']).render_as_string(hide_password=False)
command.upgrade(Config('alembic.ini'), {target!r})
""")

    migration('001')
    sql(legacy, """INSERT INTO clients(id,name,email,created_at) VALUES(100,'Legacy client','legacy@example.org',now());
        INSERT INTO tickets(id,client_id,title,description,status,created_at) VALUES(200,100,'Old ticket','','open',now())""")
    before = sql(legacy, 'SELECT id,client_id,title FROM tickets').stdout.strip()
    migration('head')
    after = sql(legacy, 'SELECT id,client_id,title,priority FROM tickets').stdout.strip()
    assert before == '200|100|Old ticket' and after == before + '|normal'
    assert sql(legacy, 'SELECT count(*) FROM clients').stdout.strip() == '1'
    orm = compose('exec', '-T', '-e', f'LEGACY_DB={legacy}', 'backend', 'python', '-c', """
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.engine import make_url
from app.db import DATABASE_URL
from app.models import Ticket
engine = create_engine(make_url(DATABASE_URL).set(database=os.environ['LEGACY_DB']))
with Session(engine) as session:
    ticket = session.get(Ticket, 200)
    assert (ticket.client_id, ticket.title, ticket.priority) == (100, 'Old ticket', 'normal')
print('application ORM read legacy record')
""").stdout.strip()
    print(f'PASS Alembic 001 → head in {legacy}: {before} → {after}; {orm}')


def check_restart_and_fault():
    status, customer = request('/clients', {
        'name': 'Проверка PostgreSQL', 'email': f'pg-{uuid4().hex}@example.org',
    })
    assert status == 201
    status, ticket = request('/tickets', {'client_id': customer['id'], 'title': 'Проверка отката и перезапуска'})
    assert status == 201
    ticket_id = ticket['id']
    compose('restart', 'backend')
    ready()
    status, restored = request(f'/tickets/{ticket_id}')
    assert status == 200 and restored == ticket
    print(f'PASS Docker backend restart, ticket #{ticket_id} preserved')
    assert row_state(ticket_id) == 'open|f|0'

    try:
        compose('up', '-d', '--wait', '--force-recreate', 'backend',
                env=dict(os.environ, ENABLE_TEST_FAULT='1', TEST_FAULT_CLOSE='1'))
        ready()
        status, _ = request(f'/tickets/{ticket_id}/close', {})
        assert status == 503
        state = row_state(ticket_id)
        assert state == 'open|f|0'
        print(f'PASS fault HTTP 503; SQL status|has closed_at|events = {state}')
    finally:
        compose('up', '-d', '--wait', '--force-recreate', 'backend',
                env=dict(os.environ, ENABLE_TEST_FAULT='0', TEST_FAULT_CLOSE='0'))
        ready()

    assert request(f'/tickets/{ticket_id}/close', {})[0] == 200
    assert request(f'/tickets/{ticket_id}/close', {})[0] == 200
    state = row_state(ticket_id)
    assert state == 'closed|t|1'
    print(f'PASS retry and repeat HTTP 200; SQL status|has closed_at|events = {state}')
    return ticket_id, customer['id']


def check_constraints(ticket_id, client_id):
    checks = [
        ('FOREIGN KEY', 'INSERT INTO tickets(client_id,title,description,status,created_at) VALUES(-1,\'Bad FK\',\'\',\'open\',now())', 'foreign key'),
        ('CHECK', f"UPDATE tickets SET status='unknown' WHERE id={ticket_id}", 'check constraint'),
        ('NOT NULL', f'UPDATE clients SET email=NULL WHERE id={client_id}', 'not-null constraint'),
        ('UNIQUE clients', f"INSERT INTO clients(name,email,created_at) SELECT 'Duplicate',email,now() FROM clients WHERE id={client_id}", 'unique constraint'),
        ('UNIQUE history', f"INSERT INTO ticket_events(ticket_id,event_type,created_at) VALUES({ticket_id},'closed',now())", 'unique constraint'),
    ]
    for label, query, expected in checks:
        result = sql(DB, query, check=False)
        assert result.returncode and expected in result.stderr, result.stderr
        print(f'PASS direct PostgreSQL {label}: {result.stderr.splitlines()[0]}')


if __name__ == '__main__':
    config = json.loads(compose('config', '--format', 'json').stdout)
    db_env = config['services']['db']['environment']
    USER, DB = db_env['POSTGRES_USER'], db_env['POSTGRES_DB']
    del config, db_env
    ready()
    check_migration()
    check_constraints(*check_restart_and_fault())
