"""Use only on a freshly seeded disposable demo database."""
from concurrent.futures import ThreadPoolExecutor
from smoke import login, call

admin, a, b = map(login, ('admin', 'reader', 'reader2'))


def read(token, path='/services'):
    return call(path, token=token)[1]


call('/shelf/1', 'PUT', token=admin, expected=403)
for _ in range(2):
    call('/shelf/1', 'PUT', token=a)
assert [x['id'] for x in read(a)['saved']] == [1]
assert not read(b)['saved']
assert all(x['id'] != 1 and x['available'] for x in read(a)['picks'])
call('/shelf/1', 'DELETE', token=a)
assert not read(a)['saved']
loan = next(x for x in read(a)['loans'] if x['remaining'] < 0)
path = '/loans/%d/reminder' % loan['id']
call(path, 'POST', token=b, expected=403)
with ThreadPoolExecutor(4) as pool:
    codes = list(pool.map(lambda _: call(path, 'POST', token=admin, expected=(201,409))[0],range(4)))
assert codes.count(201)==1
call(path, 'PATCH', token=b, expected=404)
call(path, 'PATCH', token=a)
assert next(x for x in read(admin)['loans'] if x['id']==loan['id'])['seen_at']
print('PASS isolated reading lists, recommendations and concurrent reminders')
data = dict(title='数据可视化入门', author='示例作者', reason='课程参考书')
url='/suggestions'
call(url,'POST',dict(data,isbn='wrong'),a,400)
key=call(url,'POST',data,a,201)[1]['id']
call(url,'POST',data,a,409)
item=url+'/'+str(key)
assert not read(b,url)['items']
call(item,'PATCH',dict(state='withdrawn'),b,409)
call(item,'PATCH',dict(state='accepted',reply='ok'),a,403)
call(item,'PATCH',dict(state='accepted',reply='已列入采购计划'),admin)
call(item,'PATCH',dict(state='withdrawn'),a,409)
assert read(a,url)['items'][0]['reply']=='已列入采购计划'
print('PASS suggestions, validation, privacy, decisions and replies')

