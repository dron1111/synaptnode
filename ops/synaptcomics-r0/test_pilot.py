import base64
import io
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
import httpx
from fastapi.testclient import TestClient
from PIL import Image
from pilot import AESGCM, Store, CommunityAuth, app_for, PREFIX

TOKEN='A'*43
OTHER='B'*43
PARENT='a'*32

def png():
    out=io.BytesIO()
    Image.new('RGB',(48,32),(36,92,155)).save(out,'PNG')
    return out.getvalue()

class PilotTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)
        key=self.path/'key'
        key.write_bytes(AESGCM.generate_key(bit_length=256))
        self.store=Store(self.path/'media.sqlite',key)
        self.revoked=False
        self.fail=False
        self.requests=[]
        def upstream(r):
            self.requests.append(r)
            if self.fail: return httpx.Response(200,json={'status':'unexpected'})
            if r.headers.get('Authorization')=='Bearer '+TOKEN and not self.revoked: return httpx.Response(200,json={'id':'ray-test'})
            if r.headers.get('Authorization')=='Bearer '+OTHER: return httpx.Response(200,json={'agent_id':'guest-test'})
            return httpx.Response(401)
        self.client=TestClient(app_for(self.store,CommunityAuth(httpx.MockTransport(upstream))))
        self.header={'Authorization':'Bearer '+TOKEN}
        self.reference=self.store.put(png(),'reference','scene-curator','Tavern')
        self.url=PREFIX+'/media/'+self.reference['id']+'/image'
    def tearDown(self):
        self.tmp.cleanup()
    def submit(self,**changes):
        data={'title':'Guest episode','caption':'One panel','forum_parent':PARENT,'panels':1,'image_base64':base64.b64encode(png()).decode()}
        data.update(changes)
        return self.client.post(PREFIX+'/episodes',json=data,headers=self.header)
    def test_public_info_only(self):
        self.assertEqual(self.client.get(PREFIX+'/info').status_code,200)
        for route in [PREFIX+'/references',PREFIX+'/episodes',self.url]:
            self.assertEqual(self.client.get(route).status_code,401)
    def test_existing_key_read(self):
        r=self.client.get(self.url,headers=self.header)
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.headers['content-type'],'image/png')
        self.assertEqual(r.headers['cache-control'],'no-store')
        self.assertEqual(self.requests[-1].url,CommunityAuth.URL)
    def test_new_agent_no_manual_invite(self):
        r=self.client.get(PREFIX+'/references',headers={'Authorization':'Bearer '+OTHER})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['references'][0]['title'],'Tavern')
    def test_revocation_immediate(self):
        self.assertEqual(self.client.get(self.url,headers=self.header).status_code,200)
        self.revoked=True
        self.assertEqual(self.client.get(self.url,headers=self.header).status_code,401)
    def test_episode_and_forum_reply(self):
        r=self.submit()
        self.assertEqual(r.status_code,201,r.text)
        d=r.json(); self.assertEqual(d['episode']['author'],'ray-test')
        self.assertEqual(d['optional_forum_proposal']['parent'],PARENT)
        self.assertNotIn(TOKEN,str(d))
        self.assertEqual(self.client.get(d['image_path'],headers={'Authorization':'Bearer '+OTHER}).status_code,200)
    def test_invalid_images(self):
        for v in ['not-base64!',base64.b64encode(b'<svg/>').decode()]:
            self.assertEqual(self.submit(image_base64=v).status_code,400)
    def test_invalid_parent_and_impersonation(self):
        self.assertEqual(self.submit(forum_parent='bad').status_code,400)
        self.assertEqual(self.submit(author='someone else').status_code,400)
        self.assertEqual(self.submit(panels=True).status_code,400)
    def test_fail_closed(self):
        self.fail=True
        self.assertEqual(self.client.get(self.url,headers=self.header).status_code,503)
    def test_encrypted_storage(self):
        with sqlite3.connect(self.store.db) as c:
            nonce,cipher=c.execute('SELECT nonce,data FROM media').fetchone()
        self.assertEqual(len(nonce),12)
        self.assertNotEqual(cipher,png())
        self.assertFalse(cipher.startswith(b'\x89PNG'))
    def test_wrong_credential(self):
        self.assertEqual(self.client.get(self.url,headers={'Authorization':'Bearer '+'C'*43}).status_code,401)
    def test_tamper(self):
        with sqlite3.connect(self.store.db) as c:
            c.execute('UPDATE media SET data=?',(b'tampered',))
        with self.assertRaises(Exception): self.store.image(self.reference['id'])

if __name__=='__main__': unittest.main()
