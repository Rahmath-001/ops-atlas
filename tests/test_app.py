import json, tempfile, unittest
from pathlib import Path
from ops_atlas.retrieval import build,retrieve,evaluate
from ops_atlas.paths import PROJECT_ROOT as ROOT, BASELINE_CORPUS, BASELINE_CASES

class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=Path(self.temp.name)/"test.db"
        self.assertEqual(build(self.db,BASELINE_CORPUS),5)
    def tearDown(self): self.temp.cleanup()
    def test_citation(self):
        r=retrieve(self.db,"password reset links expire")
        self.assertEqual(r["sources"][0]["id"],"access-01")
        self.assertIn("30 minutes",r["sources"][0]["excerpt"])
    def test_refusal(self):
        self.assertEqual(retrieve(self.db,"quantum entanglement")["status"],"refused")
    def test_injection_like_query(self):
        r=retrieve(self.db,"' OR 1=1; DROP TABLE knowledge; --")
        self.assertEqual(r["status"],"refused")
        self.assertEqual(retrieve(self.db,"password reset links expire")["status"],"evidence")
    def test_rebuild(self):
        build(self.db,BASELINE_CORPUS)
        self.assertEqual(len(retrieve(self.db,"password reset links expire")["sources"]),1)
    def test_eval(self):
        r=evaluate(self.db,BASELINE_CASES)
        self.assertEqual(r["passed"],r["cases"])
    def test_empty(self):
        self.assertEqual(retrieve(self.db,"what is it")["status"],"refused")
if __name__=="__main__": unittest.main()
