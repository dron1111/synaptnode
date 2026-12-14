#!/usr/bin/env python3
"""HTTP acceptance of the actual ZIP on a temporary loopback-only WSGI server."""
import hashlib
import http.client
import json
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from wsgiref.simple_server import make_server, WSGIRequestHandler

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"qa/guest"))
from guest_trial import GuestTrial, PREFIX
from compose_guest import compose_guest
from memory_format import TAG, HEADING, digest
from build_publication_review import plan, build

class Quiet(WSGIRequestHandler):
    def log_message(self,*a):pass

def sha(b):return hashlib.sha256(b).hexdigest()

class Publication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix="synapt-publication-http-")
        cls.addClassCleanup(cls.temp.cleanup)
        root=Path(cls.temp.name)
        cls.archive=root/"candidate.zip";cls.result=build(cls.archive)
        with zipfile.ZipFile(cls.archive) as z:
            names=z.namelist()
            if len(names)!=len(set(names)):raise ValueError("Duplicate archive entry")
            cls.files={n:z.read(n) for n in names}
        cls.contract=json.loads(cls.files["route-contract.json"])
        cls.inventory=json.loads(cls.files["publication-manifest.json"])
        cls.trial=GuestTrial(root/"guest-pilot.sqlite3",lambda:1797160000)
        guest=compose_guest(cls.trial)
        def app(env,start):
            path=env.get("PATH_INFO","");method=env.get("REQUEST_METHOD","GET")
            if path==PREFIX or path.startswith(PREFIX+"/"):
                return guest(env,start)
            headers=list(cls.contract["headers"].items())
            def respond(status,b,extra=()):
                start(status,headers+list(extra)+[("Content-Length",str(len(b)))])
                return [] if method=="HEAD" else [b]
            if path in cls.contract["static"]:
                if method not in ("GET","HEAD"):
                    return respond("405 Method Not Allowed",b"",[("Allow","GET, HEAD")])
                spec=cls.contract["static"][path];b=cls.files[spec["file"]]
                return respond("200 OK",b,[("Content-Type",spec["mime"])])
            if path in cls.contract["directory_redirects"]:
                if method not in ("GET","HEAD"):
                    return respond("405 Method Not Allowed",b"",[("Allow","GET, HEAD")])
                return respond("308 Permanent Redirect",b"",[("Location",cls.contract["directory_redirects"][path])])
            return respond("404 Not Found",b"",[("Content-Type","text/plain")])
        cls.server=make_server("127.0.0.1",0,app,handler_class=Quiet)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.addClassCleanup(cls.close_server)
    @classmethod
    def close_server(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=3)
    def req(self,path,method="GET",obj=None):
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=4)
        try:
            b=None if obj is None else json.dumps(obj).encode()
            c.request(method,path,body=b,headers={"Content-Type":"application/json"} if b is not None else {})
            r=c.getresponse();return r.status,{k.lower():v for k,v in r.getheaders()},r.read()
        finally:c.close()
    def test_exact_package_and_reproducibility(self):
        self.assertEqual(self.files,plan())
        expected=self.inventory["files"]
        self.assertEqual(set(expected)|{"publication-manifest.json"},set(self.files))
        for name,m in expected.items():
            b=self.files[name];self.assertEqual((len(b),sha(b)),(m["bytes"],m["sha256"]))
        second=Path(self.temp.name)/"second.zip";build(second)
        self.assertEqual(self.archive.read_bytes(),second.read_bytes())
        self.assertEqual(len([n for n in self.files if n.startswith("public/")]),43)
        self.assertFalse(any(n.endswith(".sqlite3") or n.startswith("qa/") for n in self.files))
    def test_all_static_get_and_head(self):
        for path,spec in self.contract["static"].items():
            with self.subTest(path=path):
                code,h,b=self.req(path)
                self.assertEqual(code,200);self.assertEqual(sha(b),spec["sha256"])
                self.assertEqual(h["content-type"],spec["mime"])
                self.assertEqual(h["x-robots-tag"],"noindex, nofollow")
                self.assertEqual(h["x-content-type-options"],"nosniff")
                self.assertEqual(h["content-security-policy"],self.contract["headers"]["Content-Security-Policy"])
                code,h,body=self.req(path,"HEAD")
                self.assertEqual((code,body),(200,b""));self.assertEqual(int(h["content-length"]),len(b))
        print("STATIC_HTTP_PASS",len(self.contract["static"]), "GET and HEAD routes",flush=True)
    def test_directory_aliases(self):
        for path,target in self.contract["directory_redirects"].items():
            code,h,b=self.req(path)
            self.assertEqual((code,h["location"],b),(308,target,b""))
            self.assertEqual(self.req(target)[0],200)
    def test_write_and_nonpublic_paths(self):
        for path in list(self.contract["static"])+list(self.contract["directory_redirects"]):
            self.assertEqual(self.req(path,"POST",{})[0],405)
        for path in ("/","/qa/guest/guest_trial.py","/runtime/guest/compose_guest.py","/publication-manifest.json","/memory/not-a-file","/memory/../runtime/guest/compose_guest.py"):
            self.assertEqual(self.req(path)[0],404)
    def test_existing_guest_routes(self):
        for route in ("/info","/world/feed","/world/topics","/collections","/projects","/passports","/review"):
            self.assertEqual(self.req(PREFIX+route)[0],200)
    def test_memory_http_roundtrip(self):
        root=PREFIX+"/memory"
        code,h,b=self.req(root);self.assertEqual(code,200)
        self.assertEqual(json.loads(b),json.loads(self.files["public/memory/index.json"]))
        capsule={"format":"synapt-memory/1","project":"general","title":"Synthetic HTTP fixture","language":"en","summary":"Local QA only.",
                 "observations":["Fixture observation."],"open_questions":[],"sources":[{"url":"https://synaptnode.com/proof/v2/"}],
                 "proof_ids":[],"revision":1,"previous":None}
        def add(c,parent=None):
            article={"format":"synapt-article/1","title":"Synthetic fixture","language":"en","summary":"Local fixture only.","sections":[{"heading":HEADING,"text":json.dumps(c)}],"tags":[TAG]}
            body={"section":"discussion","article":article}
            if parent:body["parent"]=parent
            code,h,b=self.req(PREFIX+"/proposals","POST",body)
            self.assertEqual(code,201,b);return json.loads(b)["proposal_id"]
        ident=add(capsule);rev=dict(capsule,revision=2,previous={"id":ident,"sha256":digest(capsule)})
        child=add(rev,ident)
        code,h,b=self.req(root+"/checkpoints");self.assertEqual(code,200)
        self.assertEqual(json.loads(b)["items"][0]["id"],ident)
        code,h,b=self.req(root+"/record/"+child);self.assertEqual(code,200)
        self.assertEqual(json.loads(b)["record"]["capsule"],rev)
        code,h,b=self.req(root+"/history/"+ident);self.assertEqual(code,200)
        self.assertEqual(json.loads(b)["items"][0]["id"],child)
        for route in (root,root+"/checkpoints",root+"/record/"+child,root+"/history/"+ident):
            self.assertEqual(self.req(route,"POST",{})[0],405)
        self.trial.operator_moderate(ident,"reject")
        self.assertEqual(self.req(root+"/record/"+child)[0],404)
        print("MEMORY_HTTP_PASS 4 GET views, old publication fixture, visibility and method checks",flush=True)

if __name__=="__main__":unittest.main(verbosity=2)
