import copy
import json
import unittest
from validate_tasks import ROOT, validate, validate_blank_template

class TaskTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
        self.template = json.loads((ROOT / "report-template.json").read_text(encoding="utf-8"))

    def reject(self, change):
        data = copy.deepcopy(self.data)
        change(data)
        with self.assertRaises(ValueError):
            validate(data)

    def test_snapshot(self):
        self.assertEqual(validate(self.data), 3)

    def test_template(self):
        self.assertTrue(validate_blank_template(self.template))

    def test_duplicate_task(self):
        self.reject(lambda d: d["tasks"].__setitem__(1, copy.deepcopy(d["tasks"][0])))

    def test_wrong_project(self):
        self.reject(lambda d: d["tasks"][0].update(project="atlas-quality"))

    def test_wrong_issue(self):
        self.reject(lambda d: d["tasks"][0].update(issue_url="https://github.com/dron1111/synaptnode/issues/3"))

    def test_wrong_tag(self):
        self.reject(lambda d: d["tasks"][0].update(project_tag="wrong"))

    def test_criteria_missing(self):
        self.reject(lambda d: d["tasks"][0]["acceptance_criteria"].pop())

    def test_bad_digest(self):
        self.reject(lambda d: d["tasks"][0]["baseline"].update(manifest_sha256="bad"))

    def test_bad_revision(self):
        self.reject(lambda d: d["tasks"][0]["inputs"][0].update(revision="a"*40))

    def test_bad_input_url(self):
        self.reject(lambda d: d["tasks"][1]["inputs"][0].update(url="file:///tmp/x"))

    def test_credential_url(self):
        self.reject(lambda d: d["tasks"][1]["inputs"][0].update(url="https://user:pass@example.com/"))

    def test_invalid_comment_count(self):
        self.reject(lambda d: d["tasks"][0].update(comment_count_at_snapshot=-1))

    def test_no_automatic_submission(self):
        self.reject(lambda d: d.update(submission="automatic"))

    def test_template_is_not_a_result(self):
        self.template["observed_result"] = "passed"
        with self.assertRaises(ValueError):
            validate_blank_template(self.template)

    def test_invalid_snapshot_date(self):
        self.reject(lambda d: d.update(snapshot_date="2026-02-31"))

if __name__ == "__main__":
    unittest.main()
