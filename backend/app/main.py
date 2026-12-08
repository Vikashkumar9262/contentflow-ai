from contextlib import asynccontextmanager
from datetime import date
from html import escape
from urllib.parse import urlsplit
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Response, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from bs4 import BeautifulSoup
from . import config, storage
from .db import Base, engine, get_db, Page, Asset, Audit
from .security import login, current, require
from .content import sanitize, redact, plain, slugify, import_records, optimize
from .ai import assist

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    yield
app = FastAPI(title='ContentFlow AI', version='1.0.0', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.ORIGINS, allow_methods=['GET','POST','PUT','PATCH','DELETE'], allow_headers=['Authorization','Content-Type'])
edit = require('admin','editor')
review = require('admin','reviewer')
TEMPLATES = {'article': {'name':'Editorial article','description':'Readable long-form content'}, 'announcement':{'name':'Announcement','description':'Bold notice with brand accent'}, 'knowledge':{'name':'Knowledge base','description':'Structured reference page'}}

class Login(BaseModel):
    username: str
    password: str
class PageInput(BaseModel):
    title: str = Field(min_length=1,max_length=250)
    slug: str = Field(default='',max_length=220)
    body: str = Field(default='',max_length=250000)
    template: str = 'article'
    description: str = Field(default='',max_length=500)
    tags: list[str] = Field(default_factory=list,max_length=30)
    expires_on: date | None = None
class Transition(BaseModel):
    action: str
    note: str = Field(default='',max_length=2000)
class Bulk(BaseModel):
    ids: list[int] = Field(min_length=1,max_length=200)
    tags: list[str] | None = Field(default=None,max_length=30)
    description: str | None = Field(default=None,max_length=500)
    expires_on: date | None = None
class AIInput(BaseModel):
    action: str
    text: str = Field(max_length=250000)
class CleanInput(BaseModel):
    text: str = Field(max_length=250000)

def page_dict(p):
    return {k:getattr(p,k) for k in ('id','title','slug','body','template','description','tags','status','expires_on','created_at','updated_at')}
def asset_dict(a):
    return {k:getattr(a,k) for k in ('id','name','alt','original_bytes','optimized_bytes','width','height')}
def get_page(db, id):
    p=db.get(Page,id)
    if p is None: raise HTTPException(404,'Page not found')
    return p
def audit(db,p,role,action,note=''):
    db.add(Audit(page_id=p.id,actor=role,action=action,note=redact(note)[0]))
def commit(db):
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409,'Slug already exists or conflicting update')
def unique_slug(db, base):
    slug=base; i=2
    while db.scalar(select(Page.id).where(Page.slug==slug)) is not None:
        slug=f'{base}-{i}'; i+=1
    return slug
def values(data):
    if data.template not in TEMPLATES: raise HTTPException(422,'Unknown template')
    return dict(title=redact(data.title.strip())[0] or 'Untitled',slug=slugify(redact(data.slug or data.title)[0]),body=sanitize(data.body)[0],template=data.template,description=redact(data.description)[0],tags=[redact(t.strip())[0][:100] for t in data.tags if t.strip()],expires_on=data.expires_on.isoformat() if data.expires_on else None)

@app.get('/health')
def health(db:Session=Depends(get_db)):
    db.execute(select(1)); return {'status':'ok','service':'contentflow-ai'}
@app.post('/api/login')
def authenticate(data:Login): return login(data.username,data.password)
@app.get('/api/templates')
def templates(role=Depends(current)): return TEMPLATES
@app.get('/api/pages')
def pages(q:str='',status:str='',role=Depends(current),db:Session=Depends(get_db)):
    stmt=select(Page).order_by(Page.updated_at.desc())
    if status: stmt=stmt.where(Page.status==status)
    if q: stmt=stmt.where(Page.title.ilike(f'%{q}%') | Page.body.ilike(f'%{q}%') | Page.description.ilike(f'%{q}%'))
    return [page_dict(p) for p in db.scalars(stmt.limit(500))]
@app.post('/api/pages',status_code=201)
def create(data:PageInput,role=Depends(edit),db:Session=Depends(get_db)):
    v=values(data); v['slug']=unique_slug(db,v['slug']); p=Page(**v); db.add(p); db.flush(); audit(db,p,role,'created'); commit(db); return page_dict(p)
@app.put('/api/pages/{id}')
def update(id:int,data:PageInput,role=Depends(edit),db:Session=Depends(get_db)):
    p=get_page(db,id)
    if p.status not in ('draft','rejected'): raise HTTPException(409,'Reopen page before editing')
    for k,v in values(data).items(): setattr(p,k,v)
    audit(db,p,role,'edited'); commit(db); return page_dict(p)
@app.post('/api/pages/{id}/transition')
def transition(id:int,data:Transition,role=Depends(current),db:Session=Depends(get_db)):
    p=get_page(db,id)
    rules={'submit':({'draft','rejected'},'in_review',{'editor','admin'}),'approve':({'in_review'},'approved',{'reviewer','admin'}),'reject':({'in_review'},'rejected',{'reviewer','admin'}),'publish':({'approved'},'published',{'admin'}),'reopen':({'approved','in_review','published','rejected'},'draft',{'admin','editor'}),'archive':({'published','draft','rejected'},'archived',{'admin'}),'restore':({'archived'},'draft',{'admin'})}
    if data.action not in rules: raise HTTPException(422,'Unknown action')
    starts,end,roles=rules[data.action]
    if role not in roles: raise HTTPException(403,'Role not permitted')
    if p.status not in starts: raise HTTPException(409,'Invalid workflow transition')
    if data.action=='publish' and p.expires_on and p.expires_on < date.today().isoformat(): raise HTTPException(409,'Cannot publish expired content')
    p.status=end; audit(db,p,role,data.action,data.note); commit(db); return page_dict(p)
@app.get('/api/pages/{id}/audit')
def history(id:int,role=Depends(current),db:Session=Depends(get_db)):
    get_page(db,id); return [{'actor':a.actor,'action':a.action,'note':a.note,'created_at':a.created_at} for a in db.scalars(select(Audit).where(Audit.page_id==id).order_by(Audit.id.desc()))]
@app.post('/api/bulk-metadata')
def bulk(data:Bulk,role=Depends(edit),db:Session=Depends(get_db)):
    found=list(db.scalars(select(Page).where(Page.id.in_(data.ids))))
    if len(found)!=len(set(data.ids)): raise HTTPException(404,'Some pages do not exist')
    if any(p.status not in ('draft','rejected') for p in found): raise HTTPException(409,'Bulk edits require draft or rejected pages')
    for p in found:
        if data.tags is not None: p.tags=[redact(t)[0][:100] for t in data.tags if t.strip()]
        if data.description is not None: p.description=redact(data.description)[0]
        if 'expires_on' in data.model_fields_set: p.expires_on=data.expires_on.isoformat() if data.expires_on else None
        audit(db,p,role,'bulk_metadata')
    commit(db); return {'updated':len(found)}
@app.post('/api/import')
def import_file(file:UploadFile=File(...),role=Depends(edit),db:Session=Depends(get_db)):
    data=file.file.read(config.MAX_UPLOAD+1)
    if len(data)>config.MAX_UPLOAD: raise HTTPException(413,'Maximum file size 12 MB')
    try: records=[PageInput(**row) for row in import_records(file.filename or '',data)]
    except (ValueError,ValidationError,RuntimeError,KeyError) as e: raise HTTPException(422,'Import failed: invalid format or content limits') from e
    ids=[]
    for item in records:
        v=values(item); v['slug']=unique_slug(db,v['slug']); p=Page(**v); db.add(p); db.flush(); audit(db,p,role,'imported'); ids.append(p.id)
    commit(db); return {'imported':len(ids),'ids':ids}
@app.post('/api/sanitize')
def clean(data:CleanInput,role=Depends(current)):
    safe,counts=sanitize(data.text); return {'sanitized':safe,'detections':counts}
@app.post('/api/ai')
def ai(data:AIInput,role=Depends(current)):
    try: return assist(data.action,data.text)
    except ValueError as e: raise HTTPException(422,str(e))
    except Exception: raise HTTPException(502,'AI provider unavailable or invalid response')
@app.get('/api/assets')
def assets(role=Depends(current),db:Session=Depends(get_db)):
    return [asset_dict(a) for a in db.scalars(select(Asset).order_by(Asset.id.desc()).limit(200))]
@app.post('/api/assets',status_code=201)
def upload_asset(file:UploadFile=File(...),alt:str=Form(''),max_width:int=Form(1600,ge=100,le=2400),quality:int=Form(82,ge=30,le=95),role=Depends(edit),db:Session=Depends(get_db)):
    raw=file.file.read(config.MAX_UPLOAD+1)
    if len(raw)>config.MAX_UPLOAD: raise HTTPException(413,'Maximum file size 12 MB')
    try: data,w,h=optimize(raw,max_width,quality)
    except Exception: raise HTTPException(422,'Invalid or unsupported image')
    try: blob,key=storage.store(data)
    except Exception: raise HTTPException(502,'Asset storage unavailable')
    a=Asset(name=redact((file.filename or 'image').rsplit('.',1)[0])[0][:240]+'.webp',alt=redact(alt)[0][:500],original_bytes=len(raw),optimized_bytes=len(data),width=w,height=h,data=blob,storage_key=key)
    db.add(a); commit(db); return asset_dict(a)
@app.get('/api/assets/{id}/download')
def asset_download(id:int,role=Depends(current),db:Session=Depends(get_db)):
    a=db.get(Asset,id)
    if not a: raise HTTPException(404,'Asset not found')
    return Response(storage.fetch(a),media_type='image/webp',headers={'Content-Disposition':f'attachment; filename="asset-{id}.webp"','X-Content-Type-Options':'nosniff'})
@app.get('/api/quality')
def quality(role=Depends(current),db:Session=Depends(get_db)):
    all_pages=list(db.scalars(select(Page).where(Page.status!='archived').limit(500)))
    published={p.slug for p in all_pages if p.status=='published' and (not p.expires_on or p.expires_on>=date.today().isoformat())}
    issues=[]; fingerprints={}; today=date.today().isoformat()
    for p in all_pages:
        def issue(kind,detail): issues.append({'page_id':p.id,'title':p.title,'type':kind,'detail':detail})
        if p.expires_on and p.expires_on<today: issue('expired',p.expires_on)
        if not p.description: issue('missing_metadata','Description is missing')
        normalized=' '.join(plain(p.body).lower().split())
        if normalized:
            if normalized in fingerprints: issue('duplicate',f'Duplicates page {fingerprints[normalized]}')
            else: fingerprints[normalized]=p.id
        for a in BeautifulSoup(p.body,'html.parser').find_all('a'):
            href=a.get('href','')
            if not href: issue('broken_link','Missing or removed link target')
            elif href.startswith('/p/') and urlsplit(href).path[3:].rstrip('/') not in published: issue('broken_link',href)
            elif href.startswith(('https://','http://')): issue('external_unverified',href)
            elif href.startswith('/') and not href.startswith('/p/'): issue('internal_unverified',href)
    return {'scanned':len(all_pages),'issues':issues,'scope':'Internal published /p/ links; external URLs are not fetched'}
@app.get('/api/dashboard')
def dashboard(role=Depends(current),db:Session=Depends(get_db)):
    counts=dict(db.execute(select(Page.status,func.count(Page.id)).group_by(Page.status)).all())
    return {'pages':sum(counts.values()),'statuses':counts,'assets':db.scalar(select(func.count(Asset.id))),'expired':db.scalar(select(func.count(Page.id)).where(Page.expires_on<date.today().isoformat(),Page.status!='archived'))}
@app.get('/media/{id}')
def public_media(id:int,db:Session=Depends(get_db)):
    path=f'/media/{id}'
    candidates=db.scalars(select(Page).where(Page.status=='published',Page.body.contains(path)))
    if not any((not p.expires_on or p.expires_on>=date.today().isoformat()) and BeautifulSoup(p.body,'html.parser').find('img',src=path) for p in candidates):
        raise HTTPException(404,'Asset not published')
    asset=db.get(Asset,id)
    if not asset: raise HTTPException(404,'Asset not found')
    return Response(storage.fetch(asset),media_type='image/webp',headers={'X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})

@app.get('/p/{slug}')
def public_page(slug:str,db:Session=Depends(get_db)):
    p=db.scalar(select(Page).where(Page.slug==slug,Page.status=='published'))
    if not p or p.expires_on and p.expires_on<date.today().isoformat(): raise HTTPException(404,'Page not published')
    title=escape(p.title); desc=escape(p.description,quote=True); body=sanitize(p.body)[0]
    style={'article':'#243f68','announcement':'#884719','knowledge':'#146b62'}.get(p.template,'#243f68')
    doc=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="description" content="{desc}"><title>{title}</title><style>body{{font:18px/1.7 system-ui;margin:0;color:#172033;background:#f6f8fb}}main{{max-width:780px;margin:auto;padding:48px 24px}}h1{{color:{style};line-height:1.2}}a{{color:#174a9d}}header{{border-bottom:4px solid {style};padding:18px 24px;background:white}}table{{border-collapse:collapse}}td,th{{padding:8px;border:1px solid #bbb}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}img{{max-width:100%;height:auto}}</style></head><body><header>ContentFlow · Publishing</header><main><h1>{title}</h1>{body}</main></body></html>'''
    return Response(doc,media_type='text/html',headers={'Content-Security-Policy':"default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'",'X-Content-Type-Options':'nosniff'})
