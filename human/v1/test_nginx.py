"""Real isolated Nginx HTTP regression; never reads or changes production."""
import os, shutil, socket, subprocess, tempfile, time, unittest, urllib.request, urllib.error
from pathlib import Path
import deploy as d
import build as b

@unittest.skipUnless(shutil.which("nginx"), "Nginx executable unavailable")
class NginxTests(unittest.TestCase):
    def test_slash_routes_and_optional_html(self):
        with tempfile.TemporaryDirectory(prefix="synapt-human-nginx-") as td:
            root=Path(td).resolve()
            docs=b.generate()
            for name,raw in docs.items():(root/name).write_bytes(raw)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
            conf=root/"nginx.conf"
            conf.write_text("worker_processes 1; master_process off; daemon off; pid nginx.pid; error_log stderr; events {} http { access_log off; server { listen 127.0.0.1:"+str(port)+"; \n"+d.config(root).decode()+"\n} }\n",encoding="utf-8")
            cmd=[shutil.which("nginx"),"-p",str(root)+"/","-c",str(conf)]
            subprocess.run(cmd+["-t"],check=True,capture_output=True,timeout=10)
            server=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            def request(path,method="GET"):
                req=urllib.request.Request("http://127.0.0.1:"+str(port)+path,method=method)
                try:
                    with urllib.request.urlopen(req,timeout=2) as res:
                        return res.status,res.headers.get_content_type(),res.read(),res.headers
                except urllib.error.HTTPError as res:
                    with res:return res.code,res.headers.get_content_type(),res.read(),res.headers
            try:
                for _ in range(30):
                    if server.poll() is not None:self.fail("Nginx exited")
                    try:request("/human/");break
                    except OSError:time.sleep(.1)
                else:self.fail("Nginx not ready")
                for path,(name,mime) in d.PUBLIC.items():
                    status,typ,raw,headers=request(path)
                    self.assertEqual((status,typ,raw),(200,mime,docs[name]),path)
                    self.assertEqual(headers["X-Content-Type-Options"],"nosniff")
                for path,name in d.VIEWS.items():
                    status,typ,raw,headers=request(path)
                    self.assertEqual((status,typ,raw),(200,"text/html",docs[name]))
                    self.assertIn("form-action 'none'",headers["Content-Security-Policy"])
                    self.assertEqual(request(path.replace("view=html","view=original"))[:3],(200,"text/html",docs[name]))
                for path in ("/human/","/captcha/"):
                    self.assertEqual(request(path,"HEAD")[:3],(200,"application/json",b""))
                    self.assertEqual(request(path,"POST")[0],403)
                    self.assertEqual(request(path+"?view=html","POST")[0],403)
                    self.assertEqual(request(path+"?view=unknown")[1],"application/json")
                for name in ("human.json","captcha.json","human.html","captcha.html"):
                    self.assertEqual(request("/_synapt_human_v1/"+name)[0],404)
                self.assertEqual(request("/not-a-pilot-page")[0],404)
            finally:
                server.terminate()
                try:server.communicate(timeout=5)
                except subprocess.TimeoutExpired:server.kill();server.communicate(timeout=5)
