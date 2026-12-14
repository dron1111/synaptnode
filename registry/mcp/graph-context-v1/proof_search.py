"""Supplement immutable Core V1 with the latest validated proof versions."""
from proof_ledger import ProofLedger,ROOT,need
from synapt_core import CoreIndex,norm
class ProofAwareIndex(CoreIndex):
    def __init__(self,root,ledger_root=ROOT,manifest_pin=None):
        super().__init__(root)
        self.ledger=ProofLedger(ledger_root,manifest_pin)
        historical={i for i,r in self.records.items() if r["kind"]=="proof"}
        ledger_ids={f["id"] for f in self.ledger.manifest["families"]}
        need(historical<=ledger_ids,"Ledger does not cover original proof families")
        for i in historical:self.records.pop(i)
        self.search_rows=[row for row in self.search_rows if row[0] not in historical]
        for i,r in self.ledger.records.items():
            need(i not in self.records,"Proof ID collision")
            self.records[i]=r
            self.search_rows.append((i,norm(r["title"]),norm(r["summary"]),norm(" ".join(r["tags"])),norm(r["status"])))
    def search(self,*args,**kwargs):
        v=super().search(*args,**kwargs)
        v["proof_ledger_url"]="https://synaptnode.com/proof/v2/index.json"
        v["proof_ledger_sha256"]=self.ledger.manifest_sha256
        v["proof_ledger_version"]=self.ledger.manifest["version"]
        for item in v["items"]:
            if item["id"] in self.ledger.records:
                r=self.ledger.records[item["id"]]
                item.update(proof_revision=r["proof_revision"],proof_version_sha256=r["proof_version_sha256"])
        return v
    def detail(self,record_id):
        v=super().detail(record_id)
        if record_id in self.ledger.records:
            v["proof_ledger_version"]=self.ledger.manifest["version"]
            v["proof_ledger_url"]="https://synaptnode.com/proof/v2/index.json"
            v["proof_ledger_sha256"]=self.ledger.manifest_sha256
        return v
