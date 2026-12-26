"""Run after smoke.py against a disposable --demo instance."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date,timedelta
import os
from sqlalchemy import create_engine,text
from smoke import login, call

admin, a, b = [login(x) for x in ('admin','reader','reader2')]
engine=create_engine(os.environ['LIBRARY_DATABASE_URL'])
def req(path, method='GET', data=None, user=admin, code=200):
    return call('/'+path, method, data, user, code)[1]

def single():
    return [c for c in req('circulation')['copies'] if c['book_id']==bid][0]

def hold(user,code=201):
    return req('holds','POST',dict(book_id=bid),user,code)

book=dict(title='并发流通测试',isbn='9780000000002',author='测试',publisher='测试',
          published_on='2020-01-01',category_id=1,stock_total=1)
bid=req('books','POST',book,code=201)['id']
cid=single()['id']
def loan(reader,code=201):
    payload=dict(book_id=bid,reader_id=reader,copy_id=cid,due_on=str(date.today()+timedelta(days=20)))
    return req('loans','POST',payload,code=code)
def repair(state, code=200):
    req(f'copies/{cid}','PATCH',dict(condition=state),code=code)
repair('repair')
with ThreadPoolExecutor(8) as pool:
    ans=list(pool.map(lambda _:call('/holds','POST',dict(book_id=bid),a,(201,409))[0],range(8)))
assert ans.count(201)==1
first=next(x for x in req('circulation',user=a)['holds'] if x['book_id']==bid)
second=hold(b)
assert second['state']=='waiting'
assert not any(h['reader_id']==3 for h in req('circulation',user=b)['holds'])
req('holds/'+str(first['id']),'DELETE',user=b,code=404)
repair('good')
assert single()['state']=='ready'
loan(4,409)
repair('repair',409)
req('books/'+str(bid),'PUT',dict(book,archived=True),code=409)
print('PASS concurrent holds, repair, privacy, FIFO and reserved checkout')
with engine.begin() as db:
    db.execute(text('UPDATE holds SET expires_at=NOW()-INTERVAL 1 SECOND WHERE id=:id'),dict(id=first['id']))
assert next(x for x in req('circulation')['holds'] if x['id']==second['id'])['state']=='ready'
loan(3,409)
key=loan(4)['id']
assert single()['borrower'] and not next(x for x in req('circulation',user=a)['copies'] if x['id']==cid)['borrower']
path=f'loans/{key}'
req(path+'/renew','POST',user=a,code=404)
q=hold(a)
req(path,'PATCH',dict(due_on=str(date.today()+timedelta(days=30))),code=409)
req(path+'/renew','POST',user=b,code=409)
req('holds/'+str(q['id']),'DELETE',user=a)
with ThreadPoolExecutor(5) as pool:
    ans=list(pool.map(lambda _:call('/'+path+'/renew','POST',None,b,(200,409))[0],range(5)))
assert ans.count(200)==1
due=req(path)['due_on']
assert (date.fromisoformat(due)-date.today()).days==34
hold(a)
req(path,'PATCH',dict(return_book=True))
assert single()['state']=='ready'
assert req(f'books/{bid}')['book']['available']==0
assert loan(3)['copy_id']==cid
req(f'books/{bid}','PUT',dict(book,stock_total=2))
assert req(f'books/{bid}')['book']['available']==1
req(f'books/{bid}','PUT',book)
assert req(f'books/{bid}')['book']['available']==0
print('PASS expiry, cancellation, renew race, handoff on return and resize')

