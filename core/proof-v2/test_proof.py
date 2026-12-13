"""Offline checks for version integrity, conservative review states and Core V1 compatibility."""
import argparse,copy,json,tempfile,shutil,unittest
from pathlib import Path
from proof_ledger import ProofLedger,canonical,digest,verify_chain,version,build_manifest
from build_proof import build,render
from proof_search import ProofAwareIndex
from synapt_core import CoreIndex
CAT=None
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.families=build(CAT/"proof-000.jsonl",CAT/"manifest.json")
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)/"proof"
        render(cls.families,cls.root)
        cls.ledger=ProofLedger(cls.root)
        cls.core=CoreIndex(CAT)
        cls.integrated=ProofAwareIndex(CAT,cls.root,cls.ledger.manifest_sha256)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_counts(self):
        self.assertEqual(self.ledger.manifest["counts"],{"families":5,"versions":6,"current":5,"accepted_guest_proposals":0})
    def test_v1_byte_preservation(self):
        for line in (CAT/"proof-000.jsonl").read_bytes().splitlines():
            old=json.loads(line);slug=old["proof"]["slug"]
            self.assertEqual(self.families[slug][0]["record"],old)
    def test_superseding_revision(self):
        chain=self.families["reference-docs-candidate-v1"]
        self.assertEqual(len(chain),2)
        self.assertFalse(chain[0]["record"]["proof"]["result"]["live_deployment_confirmed"])
        self.assertTrue(chain[1]["record"]["proof"]["result"]["live_deployment_confirmed"])
        self.assertEqual(chain[1]["previous_sha256"],digest(canonical(chain[0])))
    def test_current_revisions(self):
        self.assertEqual(len(self.ledger.records),5)
        for f in self.ledger.manifest["families"]:
            r=self.ledger.records[f["id"]];self.assertEqual(r["proof_revision"],f["latest_revision"])
            self.assertEqual(r["proof_version_sha256"],f["versions"][-1]["sha256"])
    def test_tampered_previous_rejected(self):
        c=copy.deepcopy(self.families["reference-docs-candidate-v1"]);c[0]["record"]["summary"]="Altered earlier observation."
        with self.assertRaises(ValueError):verify_chain("reference-docs-candidate-v1",c)
    def test_reorder_rejected(self):
        c=list(reversed(self.families["reference-docs-candidate-v1"]))
        with self.assertRaises(ValueError):verify_chain("reference-docs-candidate-v1",c)
    def test_missing_evidence(self):
        slug="citation-integrity-v1";c=copy.deepcopy(self.families[slug]);c[0]["record"]["proof"]["evidence"]=[]
        with self.assertRaises(ValueError):verify_chain(slug,c)
    def test_insecure_evidence_rejected(self):
        slug="citation-integrity-v1";c=copy.deepcopy(self.families[slug]);c[0]["record"]["proof"]["evidence"]=[{"url":"javascript:alert(1)"}]
        with self.assertRaises(ValueError):verify_chain(slug,c)
    def test_missing_limitations(self):
        slug="citation-integrity-v1";c=copy.deepcopy(self.families[slug]);c[0]["record"]["proof"]["limitations"]=[]
        with self.assertRaises(ValueError):verify_chain(slug,c)
    def test_unreviewed_promotion_rejected(self):
        slug="citation-integrity-v1";c=copy.deepcopy(self.families[slug]);c[0]["record"]["status"]="operator_reviewed"
        with self.assertRaises(ValueError):verify_chain(slug,c)
    def test_explicit_review_proposal_shape(self):
        slug="citation-integrity-v1";c=copy.deepcopy(self.families[slug]);r=copy.deepcopy(c[0]["record"])
        r["proof"]["version"]="2";r["status"]="operator_reviewed"
        review={"decision":"operator_reviewed","reviewer_role":"SynaptNode operator","reason":"Synthetic fixture decision, never published.",
          "proposal":{"project":"proof-reproducibility","id":"a"*32,"public_record_sha256":"b"*64,"criteria":["Explicit source and limitation review."]}}
        c.append(version(slug,2,r,digest(canonical(c[0])),review));verify_chain(slug,c)
        self.assertEqual(build_manifest({slug:c})[0]["counts"]["accepted_guest_proposals"],1)
        c[-1]["review"]["proposal"]["criteria"]=[]
        with self.assertRaises(ValueError):verify_chain(slug,c)
    def test_withdrawal_excluded_from_current(self):
        slug="citation-integrity-v1";c=copy.deepcopy(self.families[slug]);r=copy.deepcopy(c[-1]["record"])
        r["proof"]["version"]="2";r["status"]="withdrawn"
        c.append(version(slug,2,r,digest(canonical(c[0])),{"decision":"withdrawn","reviewer_role":"SynaptNode operator","reason":"Synthetic withdrawal fixture.","proposal":None}))
        m,o=build_manifest({slug:c});self.assertEqual(m["counts"]["versions"],2);self.assertEqual(json.loads(o)["records"],[])
    def test_bad_manifest_pin(self):
        with self.assertRaises(ValueError):ProofLedger(self.root,"0"*64)
    def test_overlay_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"p";shutil.copytree(self.root,root);(root/"overlay.json").write_text("{}")
            with self.assertRaises(ValueError):ProofLedger(root)
    def test_revision_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"p";shutil.copytree(self.root,root)
            path=root/"citation-integrity-v1/v1/index.json";copy_path=Path(d)/"copy.json";shutil.copyfile(path,copy_path);path.unlink();path.symlink_to(copy_path)
            with self.assertRaises(ValueError):ProofLedger(root)
    def test_core_frozen_nonproof_unchanged(self):
        for i,r in self.core.records.items():
            if r["kind"]!="proof":self.assertEqual(r,self.integrated.records[i])
        self.assertEqual(self.core.manifest,self.integrated.manifest)
    def test_core_search(self):
        self.assertEqual(self.core.search(kind="proof")["matches"],3)
        self.assertEqual(self.integrated.search(kind="proof")["matches"],5)
        self.assertEqual(self.integrated.search(kind="venue")["matches"],104)
        self.assertEqual(self.integrated.search(kind="service")["matches"],1000)
        self.assertEqual(self.integrated.search()["matches"],1143)
        hit=self.integrated.search("projects deployment","proof")["items"]
        self.assertTrue(hit);self.assertTrue(all(i["proof_revision"]>=1 for i in hit))
    def test_backward_compatible_record_ids(self):
        for i,r in self.core.records.items():
            if r["kind"]=="proof":
                self.assertEqual(self.integrated.detail(i)["record"]["id"],i)
                self.assertTrue(self.integrated.detail(i)["record"]["proof_version_sha256"])
    def test_pages(self):
        files=[p for p in self.root.rglob("*") if p.is_file()]
        self.assertEqual(len(files),15)
        for f in self.ledger.manifest["families"]:
            for v in f["versions"]:
                d=self.root/f["family"]/("v"+str(v["revision"]))
                self.assertEqual(digest((d/"index.json").read_bytes()),v["sha256"])
                self.assertIn(v["sha256"],(d/"index.html").read_text())
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("catalog",type=Path);args=p.parse_args();CAT=args.catalog
    unittest.main(argv=[__file__],verbosity=2)
