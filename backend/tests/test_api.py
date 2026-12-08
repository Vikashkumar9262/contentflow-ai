import os, tempfile, io
from pathlib import Path
os.environ['DATABASE_URL']='sqlite:///'+str(Path(tempfile.mkdtemp())/'test.db')
os.environ['ADMIN_PASSWORD']='test-password'
os.environ['EDITOR_PASSWORD']='editor-password'
os.environ['REVIEWER_PASSWORD']='reviewer-password'
os.environ['APP_ENV']='test'
os.environ['AI_BASE_URL']=''
os.environ['S3_BUCKET']=''
from fastapi.testclient import TestClient
from PIL import Image
from app.main import app
from app.content import sanitize
import pytest

@pytest.fixture(scope='module')
def client():
    with TestClient(app) as c: yield c

def auth(c,role='admin'):
    token=c.post('/api/login',json={'username':role,'password':{'admin':'test-password','editor':'editor-password','reviewer':'reviewer-password'}[role]}).json()['access_token']
    return {'Authorization':'Bearer '+token}

def test_auth(client):
    assert client.get('/api/pages').status_code==401
    assert client.post('/api/login',json={'username':'admin','password':'bad'}).status_code==401

def test_sanitize():
    safe,counts=sanitize('<script>alert(1)</script><p onclick="x">Email user@example.com</p><a href="javascript:alert(1)">Click</a>')
    assert 'script' not in safe and 'onclick' not in safe and 'javascript:' not in safe and 'user@example.com' not in safe
    assert counts['email']==1

def test_workflow(client):
    editor,reviewer,admin=[auth(client,r) for r in ('editor','reviewer','admin')]
    p=client.post('/api/pages',headers=editor,json={'title':'Safety guide','body':'<p>Mail example@test.com</p>','description':'Guide'}).json()
    id=p['id']; path=f'/api/pages/{id}/transition'
    assert 'example@test.com' not in p['body']
    assert client.get('/p/'+p['slug']).status_code==404
    assert client.post(path,headers=admin,json={'action':'publish'}).status_code==409
    assert client.post(path,headers=editor,json={'action':'submit'}).status_code==200
    assert client.post(path,headers=editor,json={'action':'approve'}).status_code==403
    assert client.post(path,headers=reviewer,json={'action':'approve'}).status_code==200
    assert client.post(path,headers=admin,json={'action':'publish'}).status_code==200
    assert client.get('/p/'+p['slug']).status_code==200
    assert client.put(f'/api/pages/{id}',headers=admin,json={'title':'Changed'}).status_code==409
    assert len(client.get(f'/api/pages/{id}/audit',headers=admin).json())==4

def test_import_bulk_quality(client):
    h=auth(client)
    r=client.post('/api/import',headers=h,files={'file':('sample.csv',b'title,body\nFirst,<p>Same content</p>\nSecond,<p>Same content</p>','text/csv')})
    assert r.status_code==200 and r.json()['imported']==2
    ids=r.json()['ids']
    assert client.post('/api/bulk-metadata',headers=h,json={'ids':ids,'description':'New metadata','expires_on':'2000-01-01'}).json()['updated']==2
    issues=client.get('/api/quality',headers=h).json()['issues']
    assert any(x['type']=='duplicate' for x in issues)
    assert any(x['type']=='expired' for x in issues)

def test_image(client):
    h=auth(client); out=io.BytesIO(); Image.new('RGB',(800,400),'red').save(out,'PNG')
    r=client.post('/api/assets',headers=h,files={'file':('photo.png',out.getvalue(),'image/png')},data={'max_width':400,'alt':'Sample'})
    assert r.status_code==201 and r.json()['width']==400
    d=client.get(f"/api/assets/{r.json()['id']}/download",headers=h)
    assert d.status_code==200 and d.headers['content-type']=='image/webp'

def test_ai_fallback(client):
    h=auth(client)
    r=client.post('/api/ai',headers=h,json={'action':'summarize','text':'One sentence. Two sentences. Three sentences. Four sentences.'})
    assert r.status_code==200 and 'fallback' in r.json()['provider'] and 'Four' not in r.json()['result']
    assert client.post('/api/ai',headers=h,json={'action':'rewrite','text':'Some text'}).status_code==422

def test_public_media(client):
    h=auth(client); out=io.BytesIO(); Image.new('RGB',(100,100),'blue').save(out,'PNG')
    asset=client.post('/api/assets',headers=h,files={'file':('public.png',out.getvalue(),'image/png')}).json()
    url=f"/media/{asset['id']}"
    p=client.post('/api/pages',headers=h,json={'title':'Image page','body':f'<img src="{url}" alt="Blue square">'}).json()
    assert client.get(url).status_code==404
    for action in ('submit','approve','publish'):
        assert client.post(f"/api/pages/{p['id']}/transition",headers=h,json={'action':action}).status_code==200
    assert client.get(url).status_code==200
    assert url in client.get('/p/'+p['slug']).text
    assert client.post(f"/api/pages/{p['id']}/transition",headers=h,json={'action':'reopen'}).status_code==200
    assert client.get(url).status_code==404
