"""Independent test coverage for imported synthetic documents."""
import json, sqlite3,tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from ops_atlas.retrieval import build,retrieve
from ops_atlas.rag import ask
from ops_atlas.paths import PROJECT_ROOT as ROOT, BASELINE_CORPUS, BASELINE_CASES
from ops_atlas.documents import import_directory,list_documents,stats,audit

class TestDocuments(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)/"input"
        self.root.mkdir()
        self.db=Path(self.temp.name)/"test.db"
        build(self.db,BASELINE_CORPUS)
        self.patch=patch("ops_atlas.documents.INPUT_ROOT",self.root); self.patch.start()
        (self.root/"schedule.md").write_text("# Workshop bookings\nConfirm workshop bookings within 48 hours of payment.\n\n# Lost tickets\nReissue lost workshop tickets through the reception desk.\n",encoding="utf-8")
        (self.root/"stock.csv").write_text("item,threshold,contact\nspare filters,20 units,stock controller\n",encoding="utf-8")
        (self.root/"policy.json").write_text('{"Cancellation policy":{"notice":"72 hours","credit":"voucher"}}',encoding="utf-8")
        (self.root/"manual.txt").write_text("Borrowed projector return checklist requires a power cable and inspection signature.\n",encoding="utf-8")
    def tearDown(self):
        self.patch.stop(); self.temp.cleanup()
    def test_formats_provenance(self):
        r=import_directory(self.db,self.root)
        self.assertEqual(r["files"],4)
        s=stats(self.db)
        self.assertEqual(s["imported_documents"],4)
        self.assertEqual(s["imported_chunks"],5)
        self.assertEqual(s["legacy_sections"],5)
        hit=retrieve(self.db,"workshop bookings payment")["sources"][0]
        self.assertEqual(hit["provenance"]["path"],"schedule.md")
        self.assertEqual(hit["provenance"]["line_start"],2)
        self.assertEqual(hit["provenance"]["version"],1)
        self.assertEqual(retrieve(self.db,"spare filters threshold")["sources"][0]["provenance"]["format"],"csv")
        self.assertEqual(retrieve(self.db,"cancellation policy voucher")["sources"][0]["provenance"]["format"],"json")
        self.assertEqual(retrieve(self.db,"borrowed projector return checklist")["sources"][0]["provenance"]["format"],"txt")
    def test_idempotence_dedupe_versions(self):
        import_directory(self.db,self.root)
        before=stats(self.db)
        again=import_directory(self.db,self.root)
        self.assertTrue(all(x["event"]=="unchanged" for x in again["results"]))
        (self.root/"duplicate.txt").write_bytes((self.root/"manual.txt").read_bytes())
        result=import_directory(self.db,self.root)
        self.assertEqual(next(x for x in result["results"] if x["path"]=="duplicate.txt")["event"],"duplicate_skipped")
        self.assertEqual(stats(self.db)["indexed_sections"],before["indexed_sections"])
        (self.root/"schedule.md").write_text("# Workshop bookings\nConfirm workshop bookings within 96 hours of payment.\n",encoding="utf-8")
        result=import_directory(self.db,self.root)
        updated=next(x for x in result["results"] if x["path"]=="schedule.md")
        self.assertEqual(updated["event"],"updated")
        self.assertEqual(updated["version"],2)
        hit=retrieve(self.db,"workshop bookings payment")["sources"][0]
        self.assertIn("96 hours",hit["excerpt"])
        self.assertNotIn("48 hours",hit["excerpt"])
        self.assertEqual(hit["provenance"]["version"],2)
        self.assertEqual(retrieve(self.db,"lost workshop tickets")["status"],"refused")
    def test_invalid_atomic(self):
        import_directory(self.db,self.root)
        original=stats(self.db)
        (self.root/"bad.json").write_text("{broken",encoding="utf-8")
        (self.root/"new.txt").write_text("New synthetic unrelated passage.",encoding="utf-8")
        with self.assertRaises(ValueError): import_directory(self.db,self.root)
        self.assertEqual(stats(self.db)["indexed_sections"],original["indexed_sections"])
    def test_fixture_rebuild_preserves_imports(self):
        import_directory(self.db,self.root)
        build(self.db,BASELINE_CORPUS)
        self.assertEqual(stats(self.db)["imported_documents"],4)
        self.assertEqual(stats(self.db)["legacy_sections"],5)
        self.assertEqual(retrieve(self.db,"spare filters threshold")["status"],"evidence")
    def test_outside_path_rejected(self):
        with self.assertRaises(ValueError): import_directory(self.db,self.root.parent)
    def test_trace_and_audit(self):
        import_directory(self.db,self.root)
        question="borrowed projector return checklist"
        r=ask(self.db,question,provider="extractive",trace=True)
        self.assertEqual(r["status"],"evidence")
        self.assertEqual(stats(self.db)["trace_count"],1)
        with sqlite3.connect(self.db) as con:
            row=con.execute("SELECT question_hash,outcome,source_count FROM query_trace").fetchone()
            self.assertNotIn(question,str(row))
            self.assertEqual(len(row[0]),64)
            self.assertEqual(row[1],"evidence")
        con.close()
        self.assertEqual(len(audit(self.db)),4)
    def test_limits(self):
        (self.root/"large.txt").write_bytes(b"a"* (256*1024+1))
        with self.assertRaises(ValueError): import_directory(self.db,self.root)
if __name__=="__main__": unittest.main()
