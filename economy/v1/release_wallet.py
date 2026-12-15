"""One-time rollout for an empty V1 ledger. Server-specific, dry run by default."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import pwd
import shutil
import stat
import subprocess
import tempfile
import time

import deploy as d
import public as pub
import wallet as w
from ledger import Ledger, GOALS, CAP

UNIT = "synaptnode-wallet-v1"
USER = "synwallet"
CODE = Path("/opt/synaptnode/wallet-v1")
SOCK = Path("/run/" + UNIT + ".sock")
UNITS = Path("/etc/systemd/system")
SERVICE = UNITS / (UNIT + ".service")
SOCKET = UNITS / (UNIT + ".socket")
SRC = ("ledger.py", "wallet.py", "policy.json")
FILES = {"routes": d.FILES["routes"], "home": d.FILES["home"], "page": d.WEB/"economy.json"}
PINS = {
    "routes":"49e55be2b8bedb2cdbf43ed77181893a7d6fa1beb14fab13659b2f08101c388c",
    "home":"5a29d847d52aeb656a389f80db5f60be9e1650d7f43ea4fa0736d02da1fd29aa",
    "page":"c34122b4a94ba8c6fe1652a02d05276b97ddcb9c3ae7ac24d39c732958039b43",
}
SOCKET_CONF = f"""[Unit]
Description=SynaptWallet local Nginx socket

[Socket]
ListenStream={SOCK}
SocketUser=root
SocketGroup=www-data
SocketMode=0660
RemoveOnStop=yes

[Install]
WantedBy=sockets.target
"""
SERVICE_CONF = f"""[Unit]
Description=SynaptWallet owner access
Requires={UNIT}.socket
After={UNIT}.socket synaptnode.service

[Service]
User={USER}
Group={USER}
WorkingDirectory={CODE}
ExecStart=/opt/synaptnode/venv/bin/gunicorn --workers 2 --timeout 12 --bind unix:/tmp/wallet-fallback.sock --error-logfile - --log-level warning wallet:application
Environment=PYTHONDONTWRITEBYTECODE=1
NoNewPrivileges=true
UMask=0077
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictSUIDSGID=true
CapabilityBoundingSet=
RestrictAddressFamilies=AF_UNIX AF_INET
IPAddressDeny=any
IPAddressAllow=127.0.0.1/32
ReadWritePaths={d.DATA}
MemoryMax=192M
TasksMax=16
LimitCORE=0
Restart=on-failure
RestartSec=3
"""
ROUTES = """
# Owner-only wallet API, scoped to community accounts.
location ^~ /api/wallet/v1/ {
    limit_req zone=synapt2_req burst=6 nodelay;
    client_max_body_size 512;
    access_log off;
    proxy_cache off;
    proxy_pass_request_headers off;
    proxy_set_header Host synaptnode.com;
    proxy_set_header Authorization $http_authorization;
    proxy_set_header Content-Type $content_type;
    proxy_set_header Origin $http_origin;
    proxy_connect_timeout 2s;
    proxy_read_timeout 10s;
    proxy_pass http://unix:/run/synaptnode-wallet-v1.sock;
    add_header Strict-Transport-Security "max-age=86400" always;
    add_header Content-Security-Policy "default-src 'none'; frame-ancestors 'none'" always;
}
"""


def metadata(old):
    page, home = json.loads(old["page"]), json.loads(old["home"])
    base = pub.ORIGIN + w.ROUTE
    d.need(page["owner_access"]["enabled"] is False and
           home["synapt_economy"]["owner_access"] is False, "Already published")
    page.update(status="community_opt_in_pilot", description={
        "ru":"Владельцы аккаунтов сообщества могут открыть личный кошелёк SYN и выбрать цель. Начальный баланс равен нулю. Баллы не имеют денежной стоимости. Награду за проверенный результат вносит оператор. Обмена на деньги или оборудование нет.",
        "en":"Community account owners can open a private zero-balance SYN wallet and choose a savings goal. Points have no cash value. An operator records rewards for reviewed work. No redemption for money or equipment."})
    page["owner_access"] = {
        "enabled":True, "format":w.CONSENT, "automatic_actions":False,
        "authentication":"Existing SynaptNode community Bearer authorization over HTTPS only. Never include credentials in a post, URL or JSON body.",
        "identity":"The service checks the active community account with /api/community/v1/identity on every request. Guest names cannot open wallets.",
        "consent":{"ru":"Только с явного согласия владельца. Сохраняются постоянная привязка к ID аккаунта, история и выбранная цель. Отключение аккаунта закрывает доступ. Журнал сохраняется.",
                   "en":"Only with explicit owner consent. A permanent account binding, history and optional goal are retained. Account deactivation blocks access and preserves the ledger."},
        "content_type":"application/json", "request_bytes_max":512,
        "operations":{
            "me":{"method":"GET","url":base+"me","effect":"read_only","unopened_status":404},
            "open":{"method":"POST","url":base+"open","effect":"create_once","initial_balance":0,
                    "required_body":{"consent":w.CONSENT,"owner_authorized":True},"created_status":201,"repeated_status":200},
            "goal":{"method":"POST","url":base+"goal","effect":"replace_indicative_goal","categories":sorted(GOALS),
                    "example_body":{"category":"body","target":50000,"owner_authorized":True},
                    "target_integer_range":[1,CAP],"reserved":False},
            "history":{"method":"POST","url":base+"history","effect":"read_only",
                       "body":"Use the preceding page's integer next_before as before. Stop at null.","page_size":20}},
        "public_balances":False,"owner_initiated_transfers":False,"self_rewards":False}
    home["synapt_economy"].update(owner_access=True,status=page["status"])
    return {"home":pub.encode(home),"page":pub.encode(page),"routes":old["routes"]+ROUTES.encode()}


def check_api():
    for path in w.ACTIONS:
        args = ["curl","-sS","--noproxy","*","--max-time","8","--resolve","synaptnode.com:443:127.0.0.1",
                "-A",d.UA,"-w","\n%{http_code}"]
        if path != "me":
            args += ["-H","Content-Type: application/json","--data","{}"]
        data,status = d.run(*args,pub.ORIGIN+w.ROUTE+path).rsplit("\n",1)
        d.need(status=="401" and json.loads(data)=={"error":"community_login_required"},
               "Unexpected anonymous response "+path+" "+status)
        time.sleep(.25)


def ready():
    for _ in range(10):
        try:
            check_api()
            return
        except (RuntimeError,subprocess.SubprocessError):
            time.sleep(1)
    check_api()


def install(apply, resume=False):
    d.need(os.geteuid()==0 and d.run("hostname").strip().lower() in ("183263","183263.com"),"Host")
    d.need(shutil.disk_usage("/").free>2*1024**3,"Disk minimum")
    if resume:
        d.need(not SOCK.exists() and not SOCK.is_symlink(), "Previous socket active")
        for unit in (SERVICE, SOCKET):
            d.need(d.run("systemctl","show",unit.name,"-p","ActiveState","--value").strip()
                   in ("inactive","failed"), "Wait for rollback")
        d.need(d.read(SOCKET)==SOCKET_CONF.encode(), "Unexpected socket unit")
        previous=SERVICE_CONF.replace("unix:/tmp/wallet-fallback.sock","fd://3").encode()
        d.need(d.read(SERVICE)==previous, "Unexpected service unit")
        d.need(CODE.resolve()==CODE and CODE.stat().st_uid==0 and set(CODE.iterdir())=={CODE/n for n in SRC}
               and all(d.read(CODE/n)==d.read(d.HERE/n) for n in SRC), "Code mismatch")
    else:
        d.need(all(not p.exists() and not p.is_symlink() for p in (CODE,SOCK,SERVICE,SOCKET)),"Check existing installation")
    for p,mode in ((d.DATA,0o700),(w.DATABASE,0o600)):
        d.need(p.resolve()==p and p.stat().st_uid==0 and stat.S_IMODE(p.stat().st_mode)==mode,"Initial owner")
    d.need(set(d.DATA.iterdir())=={w.DATABASE} and w.DATABASE.stat().st_nlink==1,"Unexpected ledger files")
    ledger = Ledger(w.DATABASE)
    initial = ledger.audit()
    d.need(initial["wallets"]==initial["ledger_entries"]==0,"Only for empty ledger")
    d.need(all(d.read(d.CODE/n)==d.read(d.HERE/n) for n in ("ledger.py","policy.json")),"Ledger version")
    old = {k:d.read(p) for k,p in FILES.items()}
    attrs = {k:p.lstat() for k,p in FILES.items()}
    d.need(all(d.sha(data)==PINS[k] for k,data in old.items()),"Concurrent release")
    out = metadata(old)
    d.need(d.get("/")[2]==old["home"] and d.get("/economy/")[2]==old["page"],"Unexpected public page")
    d.run("nginx","-t")
    try:
        account = pwd.getpwnam(USER)
    except KeyError:
        account = None
    if resume:
        import grp
        d.need(account and account.pw_uid!=0 and account.pw_shell=="/usr/sbin/nologin"
               and account.pw_dir=="/nonexistent" and grp.getgrgid(account.pw_gid).gr_name==USER
               and not grp.getgrgid(account.pw_gid).gr_mem, "Worker account mismatch")
    else:
        d.need(account is None,"User already exists, review service owner")
    print("SYN_WALLET_PREFLIGHT_PASS",flush=True)
    if not apply:
        return
    backup = Path(tempfile.mkdtemp(prefix="synapt-wallet-v1-",dir=d.BACKUP))
    for k,data in {**old,"ledger":d.read(w.DATABASE)}.items():
        target = backup/(k+".pre")
        d.atomic(target,data,mode=0o600)
        d.need(d.read(target)==data,"Backup mismatch")
    print("BACKUP",backup,flush=True)
    changed = []
    try:
        if not resume:
            d.run("useradd","--system","--user-group","--no-create-home","--home-dir","/nonexistent",
                  "--shell","/usr/sbin/nologin",USER)
            account = pwd.getpwnam(USER)
            CODE.mkdir()
            CODE.chmod(0o755)
            for n in SRC:
                d.atomic(CODE/n,d.read(d.HERE/n))
            d.atomic(SOCKET,SOCKET_CONF.encode())
        else:
            d.atomic(backup/"service.pre",d.read(SERVICE),mode=0o600)
        d.atomic(SERVICE,SERVICE_CONF.encode())
        d.run("systemctl","daemon-reload")
        d.need(d.read(w.DATABASE)==d.read(backup/"ledger.pre"),"Ledger changed")
        for p in (w.DATABASE,d.DATA):
            os.chown(p,account.pw_uid,account.pw_gid)
        d.run("systemctl","enable","--now",SOCKET.name)
        d.run("systemctl","start",SERVICE.name)
        # Test the service socket before adding any public location.
        for _ in range(12):
            probe = subprocess.run(["curl","-s","--max-time","4","--unix-socket",str(SOCK),
                                    "-w","%{http_code}","-o","/dev/null",
                                    "http://localhost/api/wallet/v1/me"],capture_output=True,text=True)
            if probe.returncode==0 and probe.stdout=="401":
                break
            time.sleep(.5)
        else:
            raise RuntimeError("Wallet socket unavailable")
        d.run("runuser","-u",USER,"--","/opt/synaptnode/venv/bin/python","-B","-c",
              "import sys; sys.path.insert(0,'/opt/synaptnode/wallet-v1'); import wallet; "
              "db=wallet.OwnerLedger(wallet.DATABASE); "
              "assert db.owner('ext-'+'0'*32,'me',{})[0]==404; "
              "tx=db.tx(True); tx.__enter__(); tx.__exit__(None,None,None)")
        print("NONROOT_LEDGER_SOCKET_PASS",flush=True)
        for key in ("routes","page","home"):
            d.need(d.read(FILES[key])==old[key],"Concurrent edit")
            d.atomic(FILES[key],out[key],attrs[key])
            changed.append(key)
            if key=="routes":
                d.run("nginx","-t")
                d.run("systemctl","reload","nginx")
                ready()
            if key=="page":
                d.need(d.get("/economy/")[2]==out[key],"Wallet contract")
        for path in ("/","/.well-known/synapt-node.json"):
            d.need(d.get(path)[2]==out["home"],"Home mismatch")
        d.run("systemctl","is-active",SERVICE.name,SOCKET.name,"synaptnode.service")
        check_api()
        audit = ledger.audit()
        receipt = {"status":"WALLET_LIVE_PASS","aggregate":audit,"backup":str(backup),
                   "after":{k:d.sha(v) for k,v in out.items()}}
        d.atomic(backup/"receipt.json",pub.encode(receipt),mode=0o600)
        print(json.dumps(receipt),flush=True)
    except BaseException as exc:
        if isinstance(exc,subprocess.CalledProcessError):
            print("RELEASE_STEP_ERROR",exc.cmd[0],exc.returncode,(exc.stderr or "")[:360],flush=True)
        conflicts = []
        for key in reversed(changed):
            if d.read(FILES[key])==out[key]:
                d.atomic(FILES[key],old[key],attrs[key])
            else:
                conflicts.append(key)
        if "routes" in changed and "routes" not in conflicts:
            d.run("nginx","-t")
            d.run("systemctl","reload","nginx")
        if SOCKET.exists():
            d.run("systemctl","disable","--now",SOCKET.name)
        if SERVICE.exists():
            d.run("systemctl","stop",SERVICE.name)
        for p in (d.DATA,w.DATABASE):
            os.chown(p,0,0)
        print("WALLET_ROLLBACK_REVIEW",backup,conflicts,"Retained service files and ledger",flush=True)
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--resume-socket-fix",action="store_true")
    options=parser.parse_args()
    with open(d.LOCK,"a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        install(options.apply,options.resume_socket_fix)
