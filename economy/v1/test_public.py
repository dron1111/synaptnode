import json, tempfile, unittest, shutil, socket, subprocess,time,urllib.request,urllib.error
from pathlib import Path
from unittest.mock import patch
import public as p
import deploy as d
from ledger import Ledger
class PublicTests(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
    self.root=Path(self.tmp.name).resolve()
    self.db=Ledger(self.root/"synapt-economy.sqlite3",lambda:1797318000);self.db.init()
 def test_snapshot_is_actual_and_private(self):
    raw=p.documents(self.db)
    s=json.loads(raw["summary.json"]);page=json.loads(raw["economy.json"])
    self.assertEqual((s["issued"],s["wallets"]),(0,0));self.assertFalse(page["owner_access"]["enabled"])
    wid=self.db.enroll("fixture-account","fixture-enroll",operator_verified=True)["wallet_id"]
    self.db.reward(wid,"research","fixture-evidence","fixture-review","fixture-reward",operator_reviewed=True)
    snap=p.snapshot(self.db);x=json.loads(snap)
    self.assertEqual((x["issued"],x["wallets"]),(100,1))
    self.assertNotIn(wid,snap.decode());self.assertNotIn("fixture-account",snap.decode())
    self.assertTrue(x["snapshot"]);self.assertFalse(x["cash_value"])
 def fixture(self):
    import copy
    counts={"pages":1,"existing_json_pages":1}
    x={"origin":p.ORIGIN,"format":"synapt-machine-page-index/1","counts":counts,
       "pages":[{"path":"/market/","url":p.ORIGIN+"/market/","capability_id":"market"}],
       "capability_directory":{"format":"synapt-capability-directory/1","policy":{"automatic_actions":False},"counts":{"classified_pages":1},
                               "groups":[{"id":"market","prefixes":["/market/"],"entry_pages":[p.ORIGIN+"/market/"],"documents":[],"page_count":1}]}}
    h={"origin":p.ORIGIN,"page_directory":{"counts":copy.deepcopy(counts)}}
    xml=b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://synaptnode.com/market/</loc></url></urlset>'
    return x,h,xml
 def test_additive_index(self):
    x,h,s=self.fixture()
    out=p.extend(x,h,s);y=json.loads(out["index"]);z=json.loads(out["home"])
    self.assertEqual(y["counts"]["pages"],2);self.assertEqual(z["page_directory"]["counts"],y["counts"])
    self.assertIn(x["pages"][0],y["pages"]);self.assertEqual(y["capability_directory"]["groups"][0]["entry_pages"][-1],p.URL)
    self.assertEqual(x["counts"]["pages"],1)
    with self.assertRaises(ValueError):p.extend(y,z,out["sitemap"])
 def test_static_only(self):
    conf=d.config(self.root).decode()
    self.assertEqual(conf.count("limit_except GET"),3)
    self.assertNotIn("proxy_pass",conf)
    self.assertIn("rewrite ^ /_synapt_economy_v1/economy.json last;",conf)
    self.assertNotIn(str(d.DATA),conf)
 def test_rollback_retains_ledger(self):
    root=self.root;files={k:root/k for k in d.FILES};old={k:("old "+k).encode() for k in files}
    for k,f in files.items():f.write_bytes(old[k])
    out={k:("new "+k).encode() for k in files};out["index"]=p.encode({"counts":{"pages":118}})
    back=root/"backups";back.mkdir()
    with patch.multiple(d,FILES=files,CODE=root/"code",DATA=root/"data",WEB=root/"web",BACKUP=back),patch.object(d,"run",return_value=""),patch.object(d,"wait_ready",side_effect=RuntimeError("test failure")):
        with self.assertRaisesRegex(RuntimeError,"test failure"):d.install(old,out,{})
        self.assertEqual({k:f.read_bytes() for k,f in files.items()},old)
        self.assertEqual(Ledger(root/"data"/"synapt-economy.sqlite3").audit()["issued"],0)
 @unittest.skipUnless(shutil.which("nginx"),"Nginx unavailable")
 def test_real_nginx(self):
    root=self.root
    docs=p.documents(self.db)
    for n,raw in docs.items():(root/n).write_bytes(raw)
    with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    conf=root/"nginx.conf"
    conf.write_text("worker_processes 1; master_process off; daemon off; pid nginx.pid; error_log stderr; events {} http { access_log off; server { listen 127.0.0.1:"+str(port)+";\n"+d.config(root).decode()+"\n} }\n",encoding="utf-8")
    cmd=[shutil.which("nginx"),"-p",str(root)+"/","-c",str(conf)]
    subprocess.run(cmd+["-t"],check=True,capture_output=True,timeout=10)
    server=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    def req(path,method="GET"):
        try:
            with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:"+str(port)+path,method=method),timeout=2) as r:
                return r.status,r.headers.get_content_type(),r.read()
        except urllib.error.HTTPError as r:
            with r:return r.code,r.headers.get_content_type(),r.read()
    try:
        for _ in range(30):
            if server.poll() is not None:self.fail("Nginx exited")
            try:req("/economy/");break
            except OSError:time.sleep(.1)
        else:self.fail("Nginx not ready")
        for path,name in d.PUBLIC.items():self.assertEqual(req(path),(200,"application/json",docs[name]))
        self.assertEqual(req("/economy/","HEAD"),(200,"application/json",b""))
        self.assertEqual(req("/economy/","POST")[0],403)
        self.assertEqual(req("/_synapt_economy_v1/economy.json")[0],404)
    finally:
        server.terminate()
        try:server.communicate(timeout=5)
        except subprocess.TimeoutExpired:server.kill();server.communicate(timeout=5)
