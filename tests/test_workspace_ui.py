"""Integrated HTTP regression tests; isolated synthetic index and intake."""
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from ops_atlas import retrieval as app
from ops_atlas.paths import PROJECT_ROOT as ROOT, BASELINE_CORPUS, BASELINE_CASES, WEB_STATIC
from ops_atlas import documents
from ops_atlas import rag
from ops_atlas.web import server as ui_server


class WorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        cls.inbox=cls.root/"synthetic_inbox"
        cls.inbox.mkdir()
        cls.db=cls.root/"index.db"
        app.build(cls.db, BASELINE_CORPUS)
        cls.patch_root=patch.object(documents,"INPUT_ROOT",cls.root)
        cls.patch_inbox=patch.object(ui_server,"INBOX",cls.inbox)
        cls.patch_root.start();cls.patch_inbox.start()
        cls.server=ui_server.serve(0,cls.db)
        cls.port=cls.server.server_port
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=3)
        cls.patch_inbox.stop();cls.patch_root.stop();cls.tmp.cleanup()
    def request(self,method,path,payload=None,headers=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=10)
        head={"Content-Type":"application/json","Origin":f"http://127.0.0.1:{self.port}"}
        if headers:head.update(headers)
        try:
            conn.request(method,path,None if payload is None else json.dumps(payload),head)
            res=conn.getresponse()
            return res.status,json.loads(res.read().decode("utf-8"))
        finally:conn.close()
    def get(self,path):
        code,data=self.request("GET",path)
        self.assertEqual(code,200,data)
        return data
    def post(self,path,data):
        code,result=self.request("POST",path,data)
        self.assertEqual(code,200,result)
        return result
    def test_overview_and_baseline_corpus(self):
        stats=self.get("/api/overview")
        self.assertGreaterEqual(stats["indexed_sections"],5)
        corpus=self.get("/api/corpus")
        self.assertTrue(any(s["id"]=="access-01" for s in corpus["sections"]))
        source=self.get("/api/source?id=access-01")
        self.assertIn("reset",source["body"].lower())
        self.assertIsNone(source["provenance"])
    def test_ingest_snapshot_version_and_citations(self):
        file=self.inbox/"sample.md"
        file.write_text("# Venue capacity\nSynthetic venue admits 79 sapphire badge participants.",encoding="utf-8")
        preview=self.get("/api/inbox")
        self.assertEqual(preview["files"][0]["name"],"sample.md")
        stale=preview["snapshot"]
        file.write_text("# Venue capacity\nSynthetic venue admits 80 sapphire badge participants.",encoding="utf-8")
        self.assertEqual(self.request("POST","/api/ingest",{"confirm":True,"snapshot":stale})[0],409)
        fresh=self.get("/api/inbox")
        imported=self.post("/api/ingest",{"confirm":True,"snapshot":fresh["snapshot"]})
        self.assertEqual(imported["results"][0]["version"],1)
        self.assertEqual(self.post("/api/ingest",{"confirm":True,"snapshot":fresh["snapshot"]})["results"][0]["event"],"unchanged")
        result=self.post("/api/query",{"question":"sapphire badge participants","provider":"extractive"})
        p=result["sources"][0]["provenance"]
        self.assertEqual(p["path"],"synthetic_inbox/sample.md")
        s=self.get("/api/source?id="+result["sources"][0]["id"])
        self.assertEqual(s["provenance"]["version"],1)
        self.assertEqual(len(s["provenance"]["chunk_sha256"]),64)
        self.assertIn("80 sapphire",s["body"])
        file.write_text("# Venue capacity\nSynthetic venue admits 81 sapphire badge participants.",encoding="utf-8")
        fresh=self.get("/api/inbox")
        self.assertEqual(self.post("/api/ingest",{"confirm":True,"snapshot":fresh["snapshot"]})["results"][0]["version"],2)
        latest=self.get("/api/source?id="+s["id"])
        self.assertEqual(latest["provenance"]["version"],2)
        self.assertIn("81 sapphire",latest["body"])
        self.assertEqual(latest["versions"][0]["event"],"updated")
        self.assertTrue(any(v["version"]==1 for v in latest["versions"]))
    def test_ingest_requires_preview_and_fixed_folder(self):
        self.assertEqual(self.request("POST","/api/ingest",{"confirm":True})[0],400)
        self.assertEqual(self.request("POST","/api/ingest",{"confirm":True,"snapshot":"a"*64,"path":"C:/Users/Hp"})[0],400)
        self.assertEqual(self.request("POST","/api/ingest",{"confirm":1,"snapshot":"a"*64})[0],400)
    def test_optional_trace_and_clear(self):
        before=self.get("/api/overview")["trace_count"]
        q="password reset links expire"
        self.post("/api/query",{"question":q})
        self.assertEqual(self.get("/api/overview")["trace_count"],before)
        out=self.post("/api/query",{"question":q,"trace":True})
        self.assertGreaterEqual(out["elapsed_ms"],0)
        data=self.get("/api/overview")
        self.assertEqual(data["trace_count"],before+1)
        self.assertNotIn(q,json.dumps(data))
        self.assertNotIn("question_hash",json.dumps(data))
        self.assertEqual(self.request("POST","/api/clear-traces",{"confirm":False})[0],400)
        self.assertEqual(self.request("POST","/api/clear-traces",{"confirm":True},headers={"Origin":"https://example.invalid"})[0],403)
        self.assertGreaterEqual(self.post("/api/clear-traces",{"confirm":True})["cleared"],1)
        self.assertEqual(self.get("/api/overview")["trace_count"],0)
        self.assertEqual(self.get("/api/source?id=access-01")["id"],"access-01")
    def test_reports_and_readiness(self):
        reports=self.get("/api/evaluation")
        self.assertIn("mixed",reports)
        self.assertEqual(reports["pdf"]["report"]["extractive"]["passed"],4)
        with patch.object(rag,"model_readiness",return_value={"binary_present":True,"memory_ready":False,"server_ready":False,"model_installed":False,"ready":False,"free_ram_gib":0.8,"reason":"Memory guard"}):
            r=self.get("/api/model")
        self.assertTrue(r["binary_present"]);self.assertFalse(r["ready"])
    def test_source_not_filesystem(self):
        self.assertEqual(self.request("GET","/api/source?id=C%3A%2FUsers%2FHp%2Ffile.txt")[0],404)
        self.assertEqual(self.request("GET","/api/source?id=access-01&id=refund-01")[0],400)
        self.assertEqual(self.request("GET","/api/corpus",headers={"Host":"evil.invalid"})[0],403)
        self.assertEqual(self.request("GET","/api/corpus",headers={"Sec-Fetch-Site":"cross-site"})[0],403)
    def test_query_validation_consistency(self):
        self.assertEqual(self.request("POST","/api/query",{"question":"x"*501})[0],400)
        self.assertEqual(self.request("POST","/api/query",{"question":"valid terms","trace":"true"})[0],400)
        self.assertEqual(self.request("POST","/api/query",{"question":"x"*500})[0],200)
if __name__=="__main__": unittest.main(verbosity=2)
