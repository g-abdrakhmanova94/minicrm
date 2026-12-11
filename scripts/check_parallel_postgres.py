"""Integration check against actual PostgreSQL via local application API.
Run when app is up: python scripts/check_parallel_postgres.py
"""
from concurrent.futures import ThreadPoolExecutor
import json
import urllib.request
import uuid
BASE='http://localhost:8080/api'
def call(path,payload=None):
    body=None if payload is None else json.dumps(payload).encode()
    with urllib.request.urlopen(urllib.request.Request(BASE+path,data=body,headers={'Content-Type':'application/json'},method='POST' if payload is not None else 'GET'),timeout=15) as resp:
        return json.load(resp)
customer=call('/clients',{'name':'Конкурентный тест','email':f'test-{uuid.uuid4().hex}@example.org','company':'Демо'})
ticket=call('/tickets',{'client_id':customer['id'],'title':'Два одновременных запроса'})
path=f"/tickets/{ticket['id']}/close"
with ThreadPoolExecutor(max_workers=2) as pool:
    results=list(pool.map(lambda _:call(path,{}),range(2)))
assert all(r['status']=='closed' for r in results), results
call(path,{})
events=call(f"/tickets/{ticket['id']}/events")
assert len([e for e in events if e['event_type']=='closed'])==1,events
print('PASS: two parallel requests + retry => exactly one closed event')
print('ticket_id=',ticket['id'],'events=',events)
