import concurrent.futures, json, sqlite3, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import ledger as l
class LedgerTests(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
    self.now=1797318000
    self.path=Path(self.tmp.name)/"synapt-economy.sqlite3"
    self.db=l.Ledger(self.path,lambda:self.now);self.db.init()
    self.a=self.db.enroll("fixture-a","enroll-a",operator_verified=True)["wallet_id"]
    self.b=self.db.enroll("fixture-b","enroll-b",operator_verified=True)["wallet_id"]
 def award(self,w=None,cat="research",i="1"):
    return self.db.reward(w or self.a,cat,"evidence-"+i,"review-"+i,"reward-"+i,operator_reviewed=True)
 def test_genesis_and_privacy(self):
    x=self.db.audit();self.assertEqual((x["wallets"],x["issued"],x["circulating"]),(2,0,0))
    self.assertFalse(x["cash_value"]);self.assertNotIn(self.a,json.dumps(x));self.assertNotIn("fixture-a",json.dumps(x))
    self.assertEqual(self.path.stat().st_mode&0o777,0o600)
    with self.assertRaises(l.LedgerError):self.db.init()
 def test_wallet_idempotency_and_verification(self):
    self.assertEqual(self.db.enroll("fixture-a","enroll-a",operator_verified=True)["wallet_id"],self.a)
    for account,approval,verified in (("fixture-a","other",True),("fixture-c","enroll-a",True),("fixture-c","c",False),("x@y.test","c",True)):
        with self.assertRaises(l.LedgerError):self.db.enroll(account,approval,operator_verified=verified)
 def test_reward_requires_review(self):
    with self.assertRaises(l.LedgerError):self.db.reward(self.a,"research","e","p","r")
    with self.assertRaises(l.LedgerError):self.award(cat="message")
    self.assertEqual(self.db.audit()["issued"],0)
 def test_reward_idempotency_and_evidence(self):
    first=self.award();again=self.award()
    self.assertEqual(first["digest"],again["digest"]);self.assertTrue(again["replayed"])
    with self.assertRaises(l.LedgerError):self.award(self.b)
    with self.assertRaises(l.LedgerError):self.db.reward(self.b,"art","evidence-1","review-2","reward-2",operator_reviewed=True)
    with self.assertRaises(l.LedgerError):self.db.reward(self.b,"art","evidence-3","review-1","reward-3",operator_reviewed=True)
    self.assertEqual(self.db.audit()["issued"],100)
 def test_wallet_daily_cap(self):
    self.award(cat="network_contribution")
    with self.assertRaises(l.LedgerError):self.award(cat="article",i="2")
    self.now+=86400;self.award(cat="article",i="2")
    self.assertEqual(self.db.wallet(self.a)["balance"],1010)
 def test_global_daily_cap(self):
    for i in range(5):
        w=self.db.enroll("fixture-x"+str(i),"enroll-x"+str(i),operator_verified=True)["wallet_id"]
        self.award(w,"network_contribution","x"+str(i))
    with self.assertRaises(l.LedgerError):self.award(self.a)
    self.assertEqual(self.db.audit()["issued"],5000)
 def test_lifetime_cap(self):
    with patch.object(l,"CAP",100):
        self.award()
        self.now+=86400
        with self.assertRaises(l.LedgerError):self.award(self.b,"article","2")
        self.assertEqual(self.db.audit()["remaining_issuance"],0)
 def test_transfer_requires_owner(self):
    self.award()
    with self.assertRaises(l.LedgerError):self.db.transfer(self.a,self.b,1,"p","r")
    self.assertEqual(self.db.wallet(self.b)["balance"],0)
 def test_transfer_conservation_and_replay(self):
    self.award()
    first=self.db.transfer(self.a,self.b,40,"owner-1","transfer-1",owner_approved=True)
    self.assertTrue(self.db.transfer(self.a,self.b,40,"owner-1","transfer-1",owner_approved=True)["replayed"])
    with self.assertRaises(l.LedgerError):self.db.transfer(self.a,self.b,41,"owner-1","transfer-1",owner_approved=True)
    self.assertEqual((self.db.wallet(self.a)["balance"],self.db.wallet(self.b)["balance"]),(60,40))
    v=self.db.audit();self.assertEqual((v["issued"],v["circulating"],v["transfer_count"]),(100,100,1))
 def test_invalid_transfers(self):
    self.award()
    for n in (0,-1,True,1.5,101,"1"):
        with self.assertRaises(l.LedgerError):self.db.transfer(self.a,self.b,n,"p","r",owner_approved=True)
    with self.assertRaises(l.LedgerError):self.db.transfer(self.a,self.a,1,"p","r",owner_approved=True)
    with self.assertRaises(l.LedgerError):self.db.transfer(self.a,"0"*32,1,"p","r",owner_approved=True)
    self.assertEqual(self.db.wallet(self.a)["balance"],100)
 def test_concurrent_double_spend(self):
    self.award()
    def move(i):
        try:return self.db.transfer(self.a,self.b,80,"approval-"+str(i),"transfer-"+str(i),owner_approved=True)
        except l.LedgerError:return None
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(move,range(2)))
    self.assertEqual(sum(r is not None for r in results),1)
    self.assertEqual((self.db.wallet(self.a)["balance"],self.db.wallet(self.b)["balance"]),(20,80))
    self.assertEqual(self.db.audit()["circulating"],100)
 def test_concurrent_evidence(self):
    def issue(i):
        try:return self.db.reward(self.a,"art","same-evidence","approval-"+str(i),"req-"+str(i),operator_reviewed=True)
        except l.LedgerError:return None
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(issue,range(4)))
    self.assertEqual(sum(r is not None for r in results),1)
    self.assertEqual(self.db.audit()["issued"],25)
 def test_goal_not_reservation(self):
    self.award()
    with self.assertRaises(l.LedgerError):self.db.set_goal(self.a,"body",50000)
    self.db.set_goal(self.a,"body",50000,owner_approved=True)
    v=self.db.wallet(self.a);self.assertEqual(v["goal"],{"category":"body","target":50000,"saved":100,"reserved":False})
    self.db.transfer(self.a,self.b,25,"owner","move",owner_approved=True)
    self.assertEqual(self.db.wallet(self.a)["goal"]["saved"],75)
 def test_history_pagination_and_private_fields(self):
    for i in range(5):self.award(cat="article",i=str(i))
    v=self.db.wallet(self.a,2);w=self.db.wallet(self.a,2,v["next_before"]);x=self.db.wallet(self.a,2,w["next_before"])
    self.assertEqual([r["sequence"] for r in v["history"]+w["history"]+x["history"]],[5,4,3,2,1])
    self.assertIsNone(x["next_before"]);self.assertNotIn("review-",json.dumps(v))
    self.assertEqual(l.Ledger(self.path,lambda:self.now).wallet(self.a)["balance"],50)
 def test_append_only_and_chain_detection(self):
    self.award()
    with sqlite3.connect(self.path) as db:
        with self.assertRaises(sqlite3.IntegrityError):db.execute("UPDATE entries SET amount=5")
        with self.assertRaises(sqlite3.IntegrityError):db.execute("DELETE FROM entries")
    with sqlite3.connect(self.path) as db:
        db.execute("DROP TRIGGER no_entry_update");db.execute("UPDATE entries SET digest=?",("a"*64,))
    with self.assertRaisesRegex(l.LedgerError,"chain"):self.db.audit()
 def test_clock_rollback(self):
    self.award();self.now-=1
    with self.assertRaises(l.LedgerError):self.award(cat="art",i="2")
    self.assertEqual(self.db.audit()["issued"],100)
 def test_policy_revision_fails_closed(self):
    with sqlite3.connect(self.path) as db:db.execute("UPDATE metadata SET v='wrong' WHERE k='policy_sha256'")
    with self.assertRaisesRegex(l.LedgerError,"Policy"):self.db.audit()
 def test_database_boundary(self):
    with self.assertRaises(l.LedgerError):l.Ledger(Path(self.tmp.name)/"guest-pilot.sqlite3")
if __name__=="__main__":unittest.main()
