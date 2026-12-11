"""Populate the local demo through the real API with fictional data only.
Run after Docker startup: python scripts/seed_demo.py
"""
import json
import urllib.request
from urllib.error import HTTPError
from uuid import uuid4

API='http://localhost:8080/api'
def post(path,payload):
    req=urllib.request.Request(API+path,data=json.dumps(payload).encode('utf-8'),headers={'Content-Type':'application/json'},method='POST')
    try:
        with urllib.request.urlopen(req,timeout=10) as res: return json.load(res)
    except HTTPError as err:
        raise RuntimeError(f'HTTP {err.code}: {err.read().decode()}') from err

batch=uuid4().hex[:8]
for i,(name,company,title,priority) in enumerate([
    ('Анна Смирнова','ООО Север','Не приходит подтверждение заявки','high'),
    ('Дмитрий Орлов','ООО Маяк','Не получается изменить реквизиты','normal'),
    ('Мария Лебедева','ООО Вектор','Вопрос по срокам обработки обращения','low'),
]):
    c=post('/clients',{'name':name,'email':f'demo-{batch}-{i}@example.org','company':company})
    t=post('/tickets',{'client_id':c['id'],'title':title,'description':'Учебные данные для проверки MiniCRM.','priority':priority})
    print(f"Created client #{c['id']}, ticket #{t['id']}")
