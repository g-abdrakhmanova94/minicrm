import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from app.db import Base, get_db
from app.main import app

@pytest.fixture
def env(tmp_path):
    url=f'sqlite:///{tmp_path / "test.db"}'
    engine=create_engine(url,connect_args={'check_same_thread':False,'timeout':15})
    @event.listens_for(engine, 'connect')
    def sqlite_fk(dbapi_conn, _):
        dbapi_conn.execute('PRAGMA foreign_keys=ON')
        dbapi_conn.execute('PRAGMA busy_timeout=15000')
    Base.metadata.create_all(engine)
    maker=sessionmaker(bind=engine, expire_on_commit=False)
    def override():
        with maker() as db: yield db
    app.dependency_overrides[get_db]=override
    with TestClient(app) as client:
        yield client, maker, engine
    app.dependency_overrides.clear()
    engine.dispose()

@pytest.fixture
def sample(env):
    client, maker, engine=env
    c=client.post('/api/clients',json={'name':'Тестовый клиент','email':'person@example.org','company':'ООО Тест'})
    assert c.status_code==201,c.text
    t=client.post('/api/tickets',json={'client_id':c.json()['id'],'title':'Не приходит письмо','description':'Тестовая заявка','priority':'normal'})
    assert t.status_code==201,t.text
    return env,c.json(),t.json()
