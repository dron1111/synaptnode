"""SynaptCoin V1: integer, closed-loop, operator-reviewed points. No network."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re
import sqlite3
import time
import uuid

POLICY=json.loads(Path(__file__).with_name("policy.json").read_text(encoding="utf-8"))
CAP=POLICY["issuance"]["lifetime_cap"]
DAY_CAP=POLICY["issuance"]["global_daily_cap"]
WALLET_DAY_CAP=POLICY["issuance"]["per_wallet_daily_cap"]
REWARDS=POLICY["rewards"]
GOALS=frozenset(POLICY["goals"])
REF=re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")
WALLET=re.compile(r"[0-9a-f]{32}\Z")

class LedgerError(ValueError):pass

def need(ok,message):
    if not ok:raise LedgerError(message)

def ref(value,label):
    need(isinstance(value,str) and REF.fullmatch(value) is not None,"Invalid "+label)
    return value

def wallet_id(value):
    need(isinstance(value,str) and WALLET.fullmatch(value) is not None,"Invalid wallet ID")
    return value

def amount(value):
    need(type(value) is int and 0<value<=CAP,"Expected positive integer SYN")
    return value

def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")

DDL="""
CREATE TABLE IF NOT EXISTS metadata (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS wallets (
 id TEXT PRIMARY KEY, account_ref TEXT UNIQUE NOT NULL, enrollment_ref TEXT UNIQUE NOT NULL,
 created INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS entries (
 seq INTEGER PRIMARY KEY,
 request_id TEXT UNIQUE NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('reward','transfer')),
 src TEXT REFERENCES wallets(id), dst TEXT NOT NULL REFERENCES wallets(id),
 amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount>0),
 category TEXT, evidence TEXT UNIQUE, approval TEXT UNIQUE NOT NULL,
 created INTEGER NOT NULL, utc_day TEXT NOT NULL,
 prev_hash TEXT NOT NULL, digest TEXT UNIQUE NOT NULL,
 CHECK((kind='reward' AND src IS NULL AND category IS NOT NULL AND evidence IS NOT NULL)
    OR (kind='transfer' AND src IS NOT NULL AND src<>dst AND category IS NULL AND evidence IS NULL))
);
CREATE INDEX IF NOT EXISTS entry_source ON entries(src,seq);
CREATE INDEX IF NOT EXISTS entry_destination ON entries(dst,seq);
CREATE INDEX IF NOT EXISTS reward_day ON entries(kind,utc_day,dst);
CREATE TABLE IF NOT EXISTS goals (
 wallet TEXT PRIMARY KEY REFERENCES wallets(id), category TEXT NOT NULL,
 target INTEGER NOT NULL CHECK(typeof(target)='integer' AND target>0), updated INTEGER NOT NULL
);
CREATE TRIGGER IF NOT EXISTS no_entry_update BEFORE UPDATE ON entries BEGIN SELECT RAISE(ABORT,'append-only ledger'); END;
CREATE TRIGGER IF NOT EXISTS no_entry_delete BEFORE DELETE ON entries BEGIN SELECT RAISE(ABORT,'append-only ledger'); END;
CREATE TRIGGER IF NOT EXISTS no_wallet_update BEFORE UPDATE ON wallets BEGIN SELECT RAISE(ABORT,'immutable wallet binding'); END;
CREATE TRIGGER IF NOT EXISTS no_wallet_delete BEFORE DELETE ON wallets BEGIN SELECT RAISE(ABORT,'immutable wallet binding'); END;
"""
class Ledger:
    def __init__(self,path,clock=time.time):
        self.path=Path(path)
        need(self.path.name=="synapt-economy.sqlite3" and not self.path.is_symlink(),"Dedicated ledger file required")
        self.clock=clock
    def connect(self,readonly=False):
        if readonly:
            need(self.path.is_file(),"Ledger not initialized")
            db=sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",uri=True,timeout=5,isolation_level=None)
        else:
            db=sqlite3.connect(str(self.path),timeout=5,isolation_level=None)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=5000")
        if readonly:db.execute("PRAGMA query_only=ON")
        return db
    @contextmanager
    def tx(self,write=False):
        need(self.path.is_file() and not self.path.is_symlink(),"Ledger not initialized")
        db=self.connect(readonly=not write)
        try:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            row=db.execute("SELECT v FROM metadata WHERE k='policy_sha256'").fetchone()
            need(row is not None and row[0]==hashlib.sha256(encode(POLICY)).hexdigest(),"Policy revision mismatch")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:db.close()
    def init(self):
        need(not self.path.exists(),"Ledger already exists")
        import os
        fd=os.open(str(self.path),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        db=self.connect()
        try:
            db.executescript(DDL)
            db.execute("INSERT INTO metadata VALUES('format','synapt-ledger/1')")
            db.execute("INSERT INTO metadata VALUES('policy_sha256',?)",(hashlib.sha256(encode(POLICY)).hexdigest(),))
        finally:db.close()
        return self.audit()
    def now(self):
        now=int(self.clock());need(now>=0,"Invalid clock")
        return now
    @staticmethod
    def day(now):return datetime.fromtimestamp(now,timezone.utc).date().isoformat()
    @staticmethod
    def exists(db,wid):
        wallet_id(wid)
        need(db.execute("SELECT 1 FROM wallets WHERE id=?",(wid,)).fetchone() is not None,"Unknown wallet")
    @staticmethod
    def balance(db,wid):
        return db.execute("SELECT COALESCE((SELECT SUM(amount) FROM entries WHERE dst=?),0)-COALESCE((SELECT SUM(amount) FROM entries WHERE src=?),0)",(wid,wid)).fetchone()[0]
    @staticmethod
    def reserved(db, wid):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='fund_reservations'").fetchone():
            return 0
        return db.execute("SELECT coalesce(sum(points),0) FROM fund_reservations WHERE owner=?", (wid,)).fetchone()[0]

    def enroll(self,account_ref,enrollment_ref,*,operator_verified=False):
        """Operator assertion only; no claim that account ownership was automatically verified."""
        need(operator_verified is True,"Account owner verification required")
        ref(account_ref,"account reference");ref(enrollment_ref,"enrollment approval")
        with self.tx(True) as db:
            existing=db.execute("SELECT * FROM wallets WHERE account_ref=?",(account_ref,)).fetchone()
            if existing is not None:
                need(existing["enrollment_ref"]==enrollment_ref,"Account already enrolled")
                return {"wallet_id":existing["id"],"balance":self.balance(db,existing["id"]),"created":False}
            need(db.execute("SELECT 1 FROM wallets WHERE enrollment_ref=?",(enrollment_ref,)).fetchone() is None,"Enrollment approval used")
            wid=uuid.uuid4().hex
            db.execute("INSERT INTO wallets VALUES(?,?,?,?)",(wid,account_ref,enrollment_ref,self.now()))
            return {"wallet_id":wid,"balance":0,"created":True}
    @staticmethod
    def payload(row):
        return {k:row[k] for k in ("request_id","kind","src","dst","amount","category","evidence","approval","created","utc_day","prev_hash")}
    def append(self,request_id,kind,src,dst,n,category,evidence,approval):
        ref(request_id,"request ID");ref(approval,"approval reference");amount(n);wallet_id(dst)
        if src is not None:wallet_id(src)
        spec={"request_id":request_id,"kind":kind,"src":src,"dst":dst,"amount":n,"category":category,"evidence":evidence,"approval":approval}
        with self.tx(True) as db:
            existing=db.execute("SELECT * FROM entries WHERE request_id=?",(request_id,)).fetchone()
            if existing is not None:
                need(all(existing[k]==v for k,v in spec.items()),"Conflicting request replay")
                return self.receipt(existing,True)
            self.exists(db,dst)
            need(db.execute("SELECT 1 FROM entries WHERE approval=?",(approval,)).fetchone() is None,"Approval already used")
            now=self.now();day=self.day(now)
            last=db.execute("SELECT seq,digest,created FROM entries ORDER BY seq DESC LIMIT 1").fetchone()
            need(last is None or now>=last["created"],"Clock moved backwards")
            if kind=="reward":
                need(src is None and category in REWARDS and n==REWARDS[category],"Invalid reward")
                ref(evidence,"evidence reference")
                need(db.execute("SELECT 1 FROM entries WHERE evidence=?",(evidence,)).fetchone() is None,"Evidence already rewarded")
                issued=db.execute("SELECT COALESCE(SUM(amount),0) FROM entries WHERE kind='reward'").fetchone()[0]
                daily=db.execute("SELECT COALESCE(SUM(amount),0) FROM entries WHERE kind='reward' AND utc_day=?",(day,)).fetchone()[0]
                own=db.execute("SELECT COALESCE(SUM(amount),0) FROM entries WHERE kind='reward' AND utc_day=? AND dst=?",(day,dst)).fetchone()[0]
                need(issued+n<=CAP,"Lifetime issuance cap reached")
                need(daily+n<=DAY_CAP,"Daily issuance cap reached")
                need(own+n<=WALLET_DAY_CAP,"Wallet daily reward cap reached")
            else:
                need(kind=="transfer" and src!=dst and category is None and evidence is None,"Invalid transfer")
                self.exists(db,src)
                need(self.balance(db,src)-self.reserved(db,src)>=n,"Insufficient available SYN")
            row={**spec,"created":now,"utc_day":day,"prev_hash":last["digest"] if last else "0"*64}
            digest=hashlib.sha256(encode(row)).hexdigest()
            keys=list(row)+["digest"];values=list(row.values())+[digest]
            db.execute("INSERT INTO entries("+",".join(keys)+") VALUES("+",".join("?" for _ in keys)+")",values)
            result=db.execute("SELECT * FROM entries WHERE request_id=?",(request_id,)).fetchone()
            return self.receipt(result,False)
    @staticmethod
    def receipt(row,replayed):
        return {"format":"synapt-ledger-receipt/1","request_id":row["request_id"],"sequence":row["seq"],"kind":row["kind"],"amount":row["amount"],"digest":row["digest"],"replayed":replayed}
    def reward(self,wid,category,evidence,approval,request_id,*,operator_reviewed=False):
        need(operator_reviewed is True,"Independent editorial review required")
        need(isinstance(category,str) and category in REWARDS,"Unknown reward category")
        return self.append(request_id,"reward",None,wid,REWARDS[category],category,evidence,approval)
    def transfer(self,src,dst,n,approval,request_id,*,owner_approved=False):
        need(owner_approved is True,"Separate owner approval required")
        return self.append(request_id,"transfer",src,dst,n,None,None,approval)
    def set_goal(self,wid,category,target,*,owner_approved=False):
        need(owner_approved is True,"Owner approval required")
        need(isinstance(category,str) and category in GOALS,"Unknown goal category")
        amount(target)
        with self.tx(True) as db:
            self.exists(db,wid)
            db.execute("INSERT INTO goals VALUES(?,?,?,?) ON CONFLICT(wallet) DO UPDATE SET category=excluded.category,target=excluded.target,updated=excluded.updated",(wid,category,target,self.now()))
    def wallet(self,wid,limit=20,before=None):
        """Private operator view. An HTTP adapter must authenticate and authorize the owner."""
        need(type(limit) is int and 1<=limit<=100,"Invalid history limit")
        need(before is None or (type(before) is int and before>0),"Invalid cursor")
        with self.tx() as db:
            self.exists(db,wid)
            balance=self.balance(db,wid)
            reserved=self.reserved(db,wid)
            goal=db.execute("SELECT category,target FROM goals WHERE wallet=?",(wid,)).fetchone()
            rows=db.execute("SELECT seq,kind,src,dst,amount,category,created,digest FROM entries WHERE (src=? OR dst=?) AND seq<? ORDER BY seq DESC LIMIT ?",(wid,wid,before if before is not None else 2**63-1,limit+1)).fetchall()
            history=[{"sequence":r["seq"],"kind":r["kind"],"direction":"in" if r["dst"]==wid else "out","amount":r["amount"],"category":r["category"],"created":r["created"],"digest":r["digest"]} for r in rows[:limit]]
            return {"format":"synapt-wallet/1","wallet_id":wid,"currency":"SYN","balance":balance,"reserved_syn":reserved,"available_syn":balance-reserved,"history":history,"next_before":history[-1]["sequence"] if len(rows)>limit else None,"goal":None if goal is None else {"category":goal["category"],"target":goal["target"],"saved":min(balance,goal["target"]),"reserved":False}}
    def audit(self):
        """Consistent read snapshot: recompute balances, policy limits and chain."""
        with self.tx() as db:
            need(db.execute("PRAGMA quick_check").fetchone()[0]=="ok","Database integrity")
            need(db.execute("PRAGMA foreign_key_check").fetchone() is None,"Foreign keys")
            balances={r[0]:0 for r in db.execute("SELECT id FROM wallets")}
            total=0;transfers=0;rewards=0;prev="0"*64;last_seq=0;last_time=-1
            by_day={};by_wallet={}
            for r in db.execute("SELECT * FROM entries ORDER BY seq"):
                p=self.payload(r)
                need(r["seq"]==last_seq+1 and r["created"]>=last_time and r["utc_day"]==self.day(r["created"]),"Sequence or clock mismatch")
                need(r["prev_hash"]==prev and r["digest"]==hashlib.sha256(encode(p)).hexdigest(),"Ledger chain mismatch")
                n=amount(r["amount"]);dst=r["dst"]
                if r["kind"]=="reward":
                    need(REWARDS.get(r["category"])==n,"Reward schedule mismatch")
                    total+=n;rewards+=1
                    day=r["utc_day"];k=(day,dst)
                    by_day[day]=by_day.get(day,0)+n;by_wallet[k]=by_wallet.get(k,0)+n
                    need(total<=CAP and by_day[day]<=DAY_CAP and by_wallet[k]<=WALLET_DAY_CAP,"Issuance cap exceeded")
                else:
                    transfers+=1;src=r["src"]
                    need(src!=dst and balances[src]>=n,"Invalid transfer history")
                    balances[src]-=n
                balances[dst]+=n
                prev=r["digest"];last_seq=r["seq"];last_time=r["created"]
            need(sum(balances.values())==total and all(v>=0 for v in balances.values()),"Supply conservation failure")
            reserved=0
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='fund_reservations'").fetchone():
                need(db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='fund_guard'").fetchone(),"Missing reserve guard")
                for wid,n in db.execute("SELECT owner,sum(points) FROM fund_reservations GROUP BY owner"):
                    need(0<=n<=balances[wid],"Over-reserved balance")
                    reserved+=n
                for kind,state,target,n in db.execute("SELECT i.kind,i.state,i.target,sum(r.points) FROM fund_reservations r JOIN fund_items i ON i.id=r.project GROUP BY i.id"):
                    need(kind=="project" and n<=target and (n==0 or state=="open"),"Invalid project reserve")
            return {"reserved_syn":reserved,"format":"synapt-economy-summary/1","currency":"SYN","cash_value":False,"wallets":len(balances),"issued":total,"circulating":total,"lifetime_cap":CAP,"remaining_issuance":CAP-total,"reward_count":rewards,"transfer_count":transfers,"ledger_entries":last_seq,"chain_head":prev,"integrity":"PASS","observed_utc":datetime.fromtimestamp(self.now(),timezone.utc).isoformat()}
