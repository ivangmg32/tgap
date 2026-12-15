"""Synthetic labels here test API behavior, not reported research results."""
import csv
import io
import json
import time
import uuid
import pytest
from fastapi.testclient import TestClient
from test_workbench import captcha_fields
from sandbox.app import app,db,owner_key
from test_label_evaluation import sample


@pytest.fixture
def clients():
    found=[]
    for user in ('alice','bob'):
        c=TestClient(app)
        r=c.post('/api/login',json=dict(username=user,password=f'test-{user}-pass',**captcha_fields(c)))
        assert r.status_code==200,r.text
        c.headers['x-csrf-token']=r.json()['csrf'];found.append(c)
    yield found
    for c in found:c.close()


def test_private_upload_hash_binding_export_and_deletion(clients):
    alice,bob=clients;identifier=str(uuid.uuid4());r=sample()
    r['guided']=dict(spec=dict(model='persistence_bridge'),charts=[],conclusion='synthetic API test')
    r['rows']=[]
    with db() as c:c.execute('INSERT INTO jobs(id,owner,status,created,spec,result,kind) VALUES (?,?,?,?,?,?,?)',
        (identifier,owner_key('alice'),'complete',time.time(),'{}',json.dumps(r),'guided'))
    base=f'/api/guided/experiments/{identifier}/labels'
    assert bob.get(base+'/template').status_code==404
    text=alice.get(base+'/template').text
    assert 'request_hash' in text
    rows=list(csv.DictReader(io.StringIO(text)));rows[0].update(label='1',evidence='Synthetic test only')
    out=io.StringIO();w=csv.DictWriter(out,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    body=dict(request_hash=r['request_hash'],csv_text=out.getvalue())
    assert alice.post(base,json=body,headers={'x-csrf-token':'wrong'}).status_code==403
    assert bob.post(base,json=body).status_code==404
    assert alice.post(base,json={**body,'request_hash':'0'*64}).status_code==409
    assert alice.post(base,json={**body,'csv_text':body['csv_text'].replace('b'*64,'c'*64)}).status_code==422
    posted=alice.post(base,json=body);assert posted.status_code==201,posted.text
    evaluation=posted.json();assert evaluation['evaluations'][0]['roc_auc'] is None
    assert len(alice.get(base).json())==1
    download=alice.get(f'/api/guided/experiments/{identifier}/download/json')
    assert download.status_code==200
    assert download.json()['posthoc_label_evaluations'][0]['annotation_sha256']==evaluation['annotation_sha256']
    assert alice.get(f'/api/guided/experiments/{identifier}/download/csv').status_code==200
    assert bob.delete(base+'/'+evaluation['id']).status_code==404
    assert alice.delete(base+'/'+evaluation['id']).status_code==204
    assert alice.get(base).json()==[]
    with db() as c:c.execute('DELETE FROM jobs WHERE id=?',(identifier,))
