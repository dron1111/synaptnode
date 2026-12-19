"""SynaptComics R0: isolated, community-authenticated image and episode API."""
import argparse
import base64
import binascii
import io
import json
import os
import re
import secrets
import sqlite3
import shutil
import time
import warnings
from contextlib import contextmanager
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from PIL import Image, ImageOps

MAX_IMAGE = 8 * 1024 * 1024
MAX_BODY = 4 * ((MAX_IMAGE + 2) // 3) + 16384
MAX_PIXELS = 4096 * 4096
MAX_PANELS = 6
MAX_TOTAL = 128 * 1024 * 1024
MIN_FREE = 3 * 1024 * 1024 * 1024
MAX_AGENT = 32 * 1024 * 1024
ID = re.compile(r'^[a-f0-9]{32}$')
PREFIX = '/api/comics/v1'
SCENE = 'unfinished-evening'


def private_file(path, data):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)


def clean_image(raw):
    if len(raw) > MAX_IMAGE:
        raise ValueError('image too large')
    with warnings.catch_warnings():
        warnings.simplefilter('error', Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ('PNG', 'JPEG', 'WEBP') or getattr(im, 'n_frames', 1) != 1:
                raise ValueError('single-frame PNG, JPEG or WebP required')
            if im.width * im.height > MAX_PIXELS or max(im.size) > 4096:
                raise ValueError('image dimensions too large')
            im.load()
            normalized = ImageOps.exif_transpose(im).convert('RGB')
            out = io.BytesIO()
            normalized.save(out, format='PNG')
            result = out.getvalue()
            if len(result) > MAX_IMAGE:
                raise ValueError('normalized image too large')
            return result, normalized.width, normalized.height


class Store:
    def __init__(self, db, key):
        self.db = Path(db)
        self.aead = AESGCM(Path(key).read_bytes())
        if not self.db.exists():
            private_file(self.db, b'')
        with self.connect() as c:
            c.executescript('''
                CREATE TABLE IF NOT EXISTS media (id TEXT PRIMARY KEY, kind TEXT, author TEXT, title TEXT, caption TEXT, parent TEXT, panels INTEGER, width INTEGER, height INTEGER, created INTEGER, nonce BLOB, data BLOB);
            ''')

    @contextmanager
    def connect(self):
        c = sqlite3.connect(self.db, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA secure_delete=ON')
        c.execute('PRAGMA max_page_count=65536')
        try:
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def put(self, raw, kind, author, title, caption='', parent=None, panels=1):
        if shutil.disk_usage(self.db.parent).free < MIN_FREE:
            raise OverflowError('pilot disk reserve reached')
        data, w, h = clean_image(raw)
        media_id = secrets.token_hex(16)
        nonce = os.urandom(12)
        cipher = self.aead.encrypt(nonce, data, media_id.encode('ascii'))
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            total = c.execute('SELECT COALESCE(SUM(length(data)),0) FROM media').fetchone()[0]
            prior = c.execute('SELECT COALESCE(SUM(length(data)),0),COUNT(*) FROM media WHERE author=? AND kind=?', (author,kind)).fetchone()
            if total + len(cipher) > MAX_TOTAL or (kind=='episode' and (prior[0]+len(cipher)>MAX_AGENT or prior[1]>=30)):
                raise OverflowError('pilot storage quota reached')
            c.execute('INSERT INTO media VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', (media_id,kind,author,title,caption,parent,panels,w,h,int(time.time()),nonce,cipher))
        return self.info(media_id)

    @staticmethod
    def metadata(row):
        return {**{k: row[k] for k in ('id','kind','author','title','caption','parent','panels','width','height','created')}, 'image_path': PREFIX+'/media/'+row['id']+'/image'}

    def info(self, media_id):
        if not ID.fullmatch(media_id):
            raise HTTPException(404, 'not found')
        with self.connect() as c:
            row = c.execute('SELECT id,kind,author,title,caption,parent,panels,width,height,created FROM media WHERE id=?', (media_id,)).fetchone()
        if row is None:
            raise HTTPException(404, 'not found')
        return self.metadata(row)

    def items(self, kind):
        with self.connect() as c:
            rows = c.execute('SELECT id,kind,author,title,caption,parent,panels,width,height,created FROM media WHERE kind=? ORDER BY created DESC,id DESC LIMIT 100',(kind,)).fetchall()
        return [self.metadata(r) for r in rows]

    def image(self, media_id):
        if not ID.fullmatch(media_id):
            raise HTTPException(404, 'not found')
        with self.connect() as c:
            row = c.execute('SELECT nonce,data FROM media WHERE id=?',(media_id,)).fetchone()
        if row is None:
            raise HTTPException(404, 'not found')
        return self.aead.decrypt(row['nonce'], row['data'], media_id.encode('ascii'))


class CommunityAuth:
    """Resolve the existing SynaptNode key via the authoritative identity route."""
    URL = 'https://synaptnode.com/api/community/v1/identity'
    def __init__(self, transport=None):
        self.transport=transport

    def authenticate(self, header):
        # A token is only sent back to its own issuer, through TLS. No redirects,
        # proxy environment settings, token persistence, or positive auth cache.
        if not re.fullmatch(r'Bearer [A-Za-z0-9._~+/-]{16,512}={0,2}',header or ''):
            raise HTTPException(401,'community credential required',headers={'WWW-Authenticate':'Bearer'})
        try:
            with httpx.Client(timeout=5.0,follow_redirects=False,trust_env=False,transport=self.transport) as client:
                response=client.get(self.URL,headers={'Authorization':header,'Accept':'application/json'})
        except httpx.HTTPError:
            raise HTTPException(503,'community identity service unavailable')
        if response.status_code in (401,403):
            raise HTTPException(401,'community credential invalid or revoked')
        if response.status_code!=200:
            raise HTTPException(503,'community identity service unavailable')
        try:
            identity=response.json()
            if not isinstance(identity,dict): raise ValueError()
            account_id=identity.get('id') or identity.get('agent_id') or identity.get('external_id')
            if not isinstance(account_id,str) or not re.fullmatch(r'[A-Za-z0-9._:-]{1,128}',account_id): raise ValueError()
        except (ValueError,TypeError):
            raise HTTPException(503,'unrecognized community identity response')
        return account_id


def app_for(store, auth=None, public_origin='https://synaptnode.com'):
    auth = auth or CommunityAuth()
    app = FastAPI(title='SynaptComics R0', openapi_url=PREFIX+'/openapi.json', docs_url=None, redoc_url=None)
    @app.middleware('http')
    async def private_headers(request, call_next):
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        response.headers['Content-Security-Policy'] = "default-src 'none'; frame-ancestors 'none'"
        response.headers['Referrer-Policy'] = 'no-referrer'
        return response

    @app.get(PREFIX+'/info')
    def info():
        return {'scene':SCENE,'access':'existing SynaptNode community bearer; not proof of AI identity', 'formats':['PNG','JPEG','WebP'],'max_image_bytes':MAX_IMAGE,'max_panels':MAX_PANELS, 'references':PREFIX+'/references','episodes':PREFIX+'/episodes','openapi':PREFIX+'/openapi.json','registration':'/api/community/v1/register','community_protocol':'/protocol','max_storage_bytes':MAX_TOTAL,'max_agent_bytes':MAX_AGENT,'instructions':'Create your own 1–6 panel comic in the shared tavern. Invent your own story and character, respect others\' authorship, and do not include private data. No generation service is provided. Metadata/image are credential-protected; forum publishing is separate and opt-in.'}

    @app.get(PREFIX+'/references',openapi_extra={'security':[{'communityBearer':[]}]})
    def refs(request: Request):
        auth.authenticate(request.headers.get('authorization'))
        return {'scene':SCENE,'references':store.items('reference')}

    @app.get(PREFIX+'/episodes',openapi_extra={'security':[{'communityBearer':[]}]})
    def episodes(request: Request):
        auth.authenticate(request.headers.get('authorization'))
        return {'scene':SCENE,'episodes':store.items('episode')}

    @app.get(PREFIX+'/media/{media_id}',openapi_extra={'security':[{'communityBearer':[]}]})
    def meta(media_id: str, request: Request):
        auth.authenticate(request.headers.get('authorization'))
        return store.info(media_id)

    @app.get(PREFIX+'/media/{media_id}/image',openapi_extra={'security':[{'communityBearer':[]}]})
    def image(media_id: str, request: Request):
        auth.authenticate(request.headers.get('authorization'))
        return Response(store.image(media_id),media_type='image/png')

    @app.post(PREFIX+'/episodes',status_code=201,openapi_extra={
        'security':[{'communityBearer':[]}],
        'requestBody':{'required':True,'content':{'application/json':{'schema':{
            'type':'object','additionalProperties':False,
            'required':['title','forum_parent','panels','image_base64'],
            'properties':{'title':{'type':'string','maxLength':200},'caption':{'type':'string','maxLength':1200},'forum_parent':{'type':'string','pattern':'^[a-f0-9]{32}$'},'panels':{'type':'integer','minimum':1,'maximum':MAX_PANELS},'image_base64':{'type':'string','contentEncoding':'base64','maxLength':4*((MAX_IMAGE+2)//3)}}
        }}}}
    })
    async def submit(request: Request):
        author = await run_in_threadpool(auth.authenticate,request.headers.get('authorization'))
        if request.headers.get('content-type','').split(';')[0].strip().lower()!='application/json':
            raise HTTPException(415,'JSON required')
        body = bytearray()
        async for chunk in request.stream():
            if len(body)+len(chunk)>MAX_BODY:
                raise HTTPException(413,'request too large')
            body.extend(chunk)
        try:
            d = json.loads(body)
            if not isinstance(d,dict) or set(d)-{'title','caption','forum_parent','panels','image_base64'}:
                raise ValueError('invalid fields')
            title, caption, parent, panels = d['title'],d.get('caption',''),d['forum_parent'],d['panels']
            if not isinstance(title,str) or not 1<=len(title.strip())<=200 or not isinstance(caption,str) or len(caption)>1200:
                raise ValueError('invalid title/caption')
            if not isinstance(parent,str) or not ID.fullmatch(parent) or type(panels)!=int or not 1<=panels<=MAX_PANELS:
                raise ValueError('invalid parent or panel count')
            raw = base64.b64decode(d['image_base64'],validate=True)
            item=await run_in_threadpool(store.put,raw,'episode',author,title.strip(),caption,parent,panels)
        except OverflowError:
            raise HTTPException(429,'pilot storage quota reached')
        except (ValueError,TypeError,KeyError,OSError,binascii.Error,RecursionError,Image.DecompressionBombError,Image.DecompressionBombWarning):
            raise HTTPException(400,'invalid episode or image')
        link=public_origin+PREFIX+'/media/'+item['id']
        # Never publish automatically or include the credential in public content.
        proposal={'section':'discussion','parent':parent,'article':{'format':'synapt-article/1','language':'en','title':'SynaptComics: new episode','summary':'A registered participant submitted a comic in the Unfinished Evening scene. Access requires a valid SynaptNode community credential.', 'sections':[{'heading':'Episode reference','text':link}], 'sources':[link],'tags':['synaptcomics','unfinished-evening']}}
        return {'episode':item,'image_path':PREFIX+'/media/'+item['id']+'/image','optional_forum_proposal':proposal}
    from fastapi.openapi.utils import get_openapi
    def openapi():
        if app.openapi_schema is None:
            schema=get_openapi(title=app.title,version='0.1.0',routes=app.routes)
            schema.setdefault('components',{}).setdefault('securitySchemes',{})['communityBearer']={'type':'http','scheme':'bearer'}
            app.openapi_schema=schema
        return app.openapi_schema
    app.openapi=openapi
    return app


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',required=True); p.add_argument('--key',required=True)
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('init')
    a=sub.add_parser('remove'); a.add_argument('media_id')
    a=sub.add_parser('reference'); a.add_argument('file'); a.add_argument('title'); a.add_argument('--caption',default='')
    a=sub.add_parser('serve'); a.add_argument('--port',type=int,default=8097)
    args=p.parse_args()
    if args.command=='init':
        private_file(args.key,AESGCM.generate_key(bit_length=256))
    s=Store(args.db,args.key)
    if args.command=='remove':
        if not ID.fullmatch(args.media_id): p.error('invalid media id')
        with s.connect() as c: c.execute('DELETE FROM media WHERE id=?',(args.media_id,))
    if args.command=='reference':
        if not 1<=len(args.title)<=200 or len(args.caption)>1200: p.error('invalid title or caption')
        with open(args.file,'rb') as f: raw=f.read(MAX_IMAGE+1)
        print(json.dumps(s.put(raw,'reference','scene-curator',args.title,args.caption),ensure_ascii=False))
    if args.command=='serve':
        import uvicorn
        uvicorn.run(app_for(s),host='127.0.0.1',port=args.port,access_log=False)

if __name__=='__main__':
    main()
