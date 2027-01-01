"""Regression tests for checkout structure and local-data compatibility."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ops_atlas.paths import (
    PROJECT_ROOT, DEFAULT_DB, INPUT_ROOT, RUNTIME_ROOT, WEB_STATIC,
    BASELINE_CORPUS, BASELINE_CASES, SAVED_RESULTS
)
from ops_atlas import retrieval, rag
from ops_atlas.web import server
from examples import fixtures

class RepositoryLayoutTests(unittest.TestCase):
    def test_runtime_paths_unchanged_and_static_assets_present(self):
        self.assertEqual(DEFAULT_DB,PROJECT_ROOT/"knowledge.db")
        self.assertEqual(INPUT_ROOT,PROJECT_ROOT/"knowledge_inputs")
        self.assertEqual(RUNTIME_ROOT,PROJECT_ROOT/"runtime")
        self.assertTrue(BASELINE_CORPUS.is_file())
        self.assertTrue(BASELINE_CASES.is_file())
        self.assertEqual(set(p.name for p in WEB_STATIC.iterdir()),{"ui.html","ui.css","ui.js"})
        self.assertEqual(server.serve.__defaults__[1],DEFAULT_DB)
        self.assertEqual(server.INBOX,INPUT_ROOT/"synthetic_inbox")

    def test_cli_wrapper_and_module_are_same_entrypoint(self):
        with tempfile.TemporaryDirectory() as folder:
            db=Path(folder)/"index.db"
            # Absolute wrapper may be invoked from another working directory.
            output=subprocess.check_output([sys.executable,"-B",str(PROJECT_ROOT/"app.py"),
                "--db",str(db),"ingest"],cwd=folder,text=True)
            self.assertEqual(json.loads(output)["indexed"],5)
            output=subprocess.check_output([sys.executable,"-B","-m","ops_atlas","--db",str(db),
                "ask","password reset links expire","--provider","extractive"],cwd=PROJECT_ROOT,text=True)
            self.assertEqual(json.loads(output)["citations"],["access-01"])

    def test_web_entrypoints_accept_arguments_without_starting_server(self):
        for args in ([str(PROJECT_ROOT/"ui_server.py"),"--help"],["-m","ops_atlas.web.server","--help"]):
            output=subprocess.check_output([sys.executable,"-B",*args],cwd=PROJECT_ROOT,text=True)
            self.assertIn("--port",output)
            self.assertIn("--db",output)

    def test_demo_copy_allowlist_excludes_extra_documents(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/"candidate";source.mkdir()
            for name in fixtures.DEMO_HASHES:
                (source/name).write_bytes((INPUT_ROOT/name).read_bytes())
            (source/"unrelated-private-note.txt").write_text("SYNTHETIC sentinel",encoding="utf8")
            dest=Path(folder)/"evaluated"
            with patch.object(fixtures,"INPUT_ROOT",source):fixtures.copy_demo_documents(dest)
            self.assertEqual({p.name for p in dest.iterdir()},set(fixtures.DEMO_HASHES))

    def test_changed_demo_fixture_rejected_before_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/"candidate";source.mkdir()
            for name in fixtures.DEMO_HASHES:
                (source/name).write_bytes((INPUT_ROOT/name).read_bytes())
            name=next(iter(fixtures.DEMO_HASHES))
            (source/name).write_text("Changed synthetic content",encoding="utf8")
            dest=Path(folder)/"evaluated"
            with patch.object(fixtures,"INPUT_ROOT",source):
                with self.assertRaisesRegex(ValueError,"Synthetic sample changed"):
                    fixtures.copy_demo_documents(dest)
            self.assertEqual(list(dest.iterdir()),[])

    def test_evaluation_local_run_does_not_modify_archived_report(self):
        with tempfile.TemporaryDirectory() as folder:
            local=Path(folder)
            archived=SAVED_RESULTS/"heldout-results.json"
            original=archived.read_bytes()
            with patch.object(server,"LOCAL_RESULTS",local):
                self.assertEqual(server.evaluation()["heldout"]["report"],json.loads(original))
                (local/archived.name).write_text(json.dumps({"scope":"synthetic local run"}),encoding="utf8")
                self.assertEqual(server.evaluation()["heldout"]["report"],{"scope":"synthetic local run"})
            self.assertEqual(archived.read_bytes(),original)

if __name__=="__main__":
    unittest.main()
