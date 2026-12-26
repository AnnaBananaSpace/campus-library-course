from smoke import login, call, sample_pdf

admin = login('admin')
reader = login('reader')
call('/research', token=reader, expected=403)
assert len(call('/research', token=admin)[1]['projects']) == 6
project = dict(id='TEST-01', title='测试项目', leader_id=1, category='校级',
               start_date='2024-02-01', end_date='2025-01-01', budget='1.22', status='进行中')
call('/projects','POST',dict(project, budget='-1'),admin,400)
call('/projects','POST',project,reader,403)
call('/projects','POST',project,admin,201)
call('/projects','POST',project,admin,409)
path='/projects/TEST-01'
call(path,'PUT',dict(project,status='延期'),admin)
paper=dict(title='示例',authors='作者甲',journal='示例刊物',publication_year=2024,
           doi='10.1234/demo',project_id=project['id'],representative=True)
call('/papers','POST',dict(paper,doi='wrong'),admin,400)
key=call('/papers','POST',paper,admin,201)[1]['id']
pp='/papers/'+str(key)
call(path,'DELETE',token=admin,expected=409)
pdf=sample_pdf()
upload=b'--book-test-boundary\r\nContent-Disposition: form-data; name="file"; filename="demo.pdf"\r\nContent-Type: application/pdf\r\n\r\n'
for url in [path,pp]:
    url+='/attachment'
    call(url,'POST',upload+pdf+b"\r\n--book-test-boundary--\r\n",admin,201)
    assert call(url,token=admin,raw=True)[1]==pdf
    call(url,token=reader,expected=403)
call(pp,'PUT',dict(paper,project_id=None),admin)
call(path,'DELETE',token=admin)
call(pp,'DELETE',token=admin)
print('PASS projects, papers, attachments, permissions and relations')
