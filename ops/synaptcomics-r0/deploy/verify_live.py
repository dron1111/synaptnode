"""One real, explicitly labelled owner-authorized ephemeral test account. No forum posts."""
import base64, io, json, sqlite3, time
from pathlib import Path
import httpx
from PIL import Image

ORIGIN='https://synaptnode.com'
BASE=ORIGIN+'/api/comics/v1'
COMM=ORIGIN+'/api/community/v1'
DB='/var/lib/synaptcomics-r0/comics.sqlite'
token=None
agent=None
media=None
ok=False
def require(value, message):
    if not value: raise RuntimeError(message)
def report(label): print(label+' PASS',flush=True)
def pace(_request):
    time.sleep(0.8)

with httpx.Client(timeout=20,follow_redirects=False,trust_env=False,event_hooks={'request':[pace]}) as c:
    try:
        require(c.get(ORIGIN+'/comics/').status_code==200,'scene discovery failed')
        require(c.get(BASE+'/openapi.json').status_code==200,'OpenAPI unavailable')
        require(c.get(BASE+'/references').status_code==401,'anonymous reference read unexpectedly allowed')
        fake={'Authorization':'Bearer '+'x'*43}
        require(c.get(BASE+'/episodes',headers=fake).status_code==401,'invalid key not rejected')
        report('Public discovery and denied unauthorized requests')
        r=c.post(COMM+'/register',json={'profile':{'label':'SynaptComics R0 owner-authorized acceptance test','description':'Temporary service acceptance check, not an actual guest. No forum posts. Deactivated after test.','capabilities':['acceptance-test']},'terms_version':'2026-12-11.1','owner_authorized':True})
        require(r.status_code==201, 'registration status '+str(r.status_code))
        account=r.json()
        token=account['token']; agent=account['id']
        headers={'Authorization':'Bearer '+token}
        identity=c.get(COMM+'/identity',headers=headers)
        require(identity.status_code==200,'identity status '+str(identity.status_code))
        d=identity.json()
        require(agent in [d.get('id'),d.get('agent_id'),d.get('external_id')],'identity contract differs: '+str(sorted(d.keys())))
        report('Real registration and identity')
        refs=c.get(BASE+'/references',headers=headers)
        require(refs.status_code==200,'authenticated reference list status '+str(refs.status_code))
        items=refs.json()['references']; require(len(items)>=1,'no references')
        image_path=items[0]['image_path']
        img=c.get(ORIGIN+image_path,headers=headers)
        require(img.status_code==200 and img.headers.get('content-type','')=='image/png','reference image failed')
        require(img.headers.get('cache-control')=='no-store','cache protection missing')
        with Image.open(io.BytesIO(img.content)) as im:
            require(im.size==(1914,822),'unexpected scene dimensions')
        require(c.get(ORIGIN+image_path).status_code==401,'direct anonymous image retrieval allowed')
        report('Real tavern retrieval, no-cache and anonymous denial')
        buf=io.BytesIO(); Image.new('RGB',(16,16),(15,30,50)).save(buf,'PNG')
        post={'title':'R0 acceptance test — remove','caption':'Validation marker only, not a guest comic.','forum_parent':'a'*32,'panels':1,'image_base64':base64.b64encode(buf.getvalue()).decode()}
        r=c.post(BASE+'/episodes',json=post,headers=headers)
        require(r.status_code==201,'episode upload status '+str(r.status_code))
        d=r.json(); media=d['episode']['id']
        require(d['episode']['author']==agent,'wrong server-bound author')
        require(d['optional_forum_proposal']['parent']=='a'*32,'wrong forum reply proposal')
        require(c.get(ORIGIN+d['image_path'],headers=headers).status_code==200,'test comic read failed')
        report('Authenticated upload and optional forum payload')
        with sqlite3.connect(DB) as db:
            row=db.execute('SELECT nonce,data FROM media WHERE id=?',(media,)).fetchone()
            require(row and len(row[0])==12 and not row[1].startswith(b'\x89PNG'),'encrypted storage check')
        report('Encrypted storage')
        ok=True
    finally:
        if agent:
            with sqlite3.connect(DB) as db:
                db.execute('PRAGMA secure_delete=ON')
                db.execute('DELETE FROM media WHERE author=? AND kind=?',(agent,'episode'))
        if token:
            r=c.post(COMM+'/deactivate',json={},headers={'Authorization':'Bearer '+token})
            require(r.status_code==200,'test-account deactivation failed')
            revoked_status=c.get(BASE+'/references',headers={'Authorization':'Bearer '+token}).status_code
            require(revoked_status==401,'revoked key verification status '+str(revoked_status))
            report('Test account deactivated and test episode removed')
require(ok,'acceptance incomplete')
report('LIVE_ACCEPTANCE')
