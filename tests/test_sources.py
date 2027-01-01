"""Synthetic user-selected folder workflow tests, no user folder access."""
import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from ops_atlas.retrieval import build,retrieve
from ops_atlas.paths import PROJECT_ROOT as ROOT, BASELINE_CORPUS, BASELINE_CASES
from ops_atlas import sources

class TestSources(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT)
        self.root=Path(self.temp.name);self.folder=self.root/"projectnotes";self.folder.mkdir()
        self.db=self.root/"test.db";build(self.db,BASELINE_CORPUS)
        self.doc=self.folder/"handbook.txt";self.doc.write_text("Synthetic turbine inspection checklist requires two signatures.",encoding="utf8")
    def tearDown(self):self.temp.cleanup()
    def cli(self,*args):
        return json.loads(subprocess.check_output([sys.executable,"-B",str(ROOT/"app.py"),"--db",str(self.db),*args],text=True))
    def commit_all(self,ident):
        p=sources.preview(self.db,ident);return sources.import_confirmed(self.db,ident,p["snapshot"],[f["file_id"] for f in p["files"] if f["status"]=="ready"])
    def test_workflow_cli(self):
        ident=self.cli("register-source",str(self.folder),"--label","Synthetic test")["id"]
        self.assertEqual(retrieve(self.db,"turbine inspection checklist")["status"],"refused")
        (self.folder/"passwords.txt").write_text("Do not index.",encoding="utf8")
        (self.folder/"photo.jpg").write_bytes(b"x")
        (self.folder/".hidden.md").write_text("Hidden",encoding="utf8")
        p=self.cli("preview-source",ident)
        self.assertEqual([f["path"] for f in p["files"]],["handbook.txt"])
        self.assertEqual(p["skipped_entries"],3)
        self.assertEqual(self.cli("import-source",ident,"--snapshot",p["snapshot"],"--file",p["files"][0]["file_id"],"--confirm")["files"],1)
        r=retrieve(self.db,"turbine inspection checklist")["sources"][0]
        self.assertEqual(r["provenance"]["source_kind"],"user-selected")
        self.assertNotIn(str(self.folder),r["provenance"]["path"])
        self.assertEqual(self.cli("remove-source",ident,"--confirm")["removed_indexed_documents"],1)
        self.assertTrue(self.doc.is_file());self.assertEqual(retrieve(self.db,"turbine inspection checklist")["status"],"refused")
        self.assertEqual(self.cli("list-sources"),[])
    def test_snapshot_change(self):
        ident=sources.register(self.db,self.folder,"Test")["id"];p=sources.preview(self.db,ident)
        self.doc.write_text("Synthetic turbine inspection checklist needs three signatures.",encoding="utf8")
        with self.assertRaisesRegex(ValueError,"Preview changed"):sources.import_confirmed(self.db,ident,p["snapshot"],[p["files"][0]["file_id"]])
    def test_reindex_and_overlap(self):
        ident=sources.register(self.db,self.folder,"Test")["id"]
        self.commit_all(ident)
        sub=self.folder/"more";sub.mkdir()
        with self.assertRaises(ValueError):sources.register(self.db,sub,"Overlap")
        self.doc.write_text("Synthetic turbine inspection checklist requires three signatures.",encoding="utf8")
        self.commit_all(ident)
        r=retrieve(self.db,"turbine inspection checklist")["sources"][0]
        self.assertEqual(r["provenance"]["version"],2)
        self.assertIn("three",r["excerpt"])
        self.doc.unlink()
        self.assertEqual(retrieve(self.db,"turbine inspection checklist")["status"],"evidence")
    def test_separate_sources_duplicate_content(self):
        ident=sources.register(self.db,self.folder,"One")["id"]
        other=self.root/"other";other.mkdir();(other/"same.txt").write_bytes(self.doc.read_bytes())
        ident2=sources.register(self.db,other,"Two")["id"]
        for i in (ident,ident2):self.commit_all(i)
        sources.remove(self.db,ident)
        self.assertIn(ident2,retrieve(self.db,"turbine inspection checklist")["sources"][0]["provenance"]["path"])
    def test_loopback_registered_api(self):
        import threading,http.client
        from ops_atlas.web.server import serve
        ident=sources.register(self.db,self.folder,"API test")["id"]
        with serve(0,self.db) as server:
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            address=f"127.0.0.1:{server.server_port}"
            def req(method,path,data=None):
                c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=4)
                try:
                    c.request(method,path,body=json.dumps(data) if data is not None else None,headers={"Host":address,"Origin":"http://"+address,"Content-Type":"application/json"})
                    r=c.getresponse();return r.status,json.loads(r.read())
                finally:c.close()
            try:
                status,result=req("GET","/api/registered-sources")
                self.assertEqual(status,200);self.assertEqual(result,[{"id":ident,"label":"API test"}])
                status,p=req("GET","/api/registered-preview?id="+ident)
                self.assertEqual(status,200);self.assertEqual(p["files"][0]["path"],"handbook.txt")
                self.assertEqual(req("POST","/api/registered-import",{"id":ident,"snapshot":p["snapshot"],"selection":[p["files"][0]["file_id"]],"confirm":False})[0],400)
                self.assertEqual(req("POST","/api/registered-import",{"id":ident,"snapshot":p["snapshot"],"selection":[p["files"][0]["file_id"]],"confirm":True})[0],200)
                self.assertEqual(retrieve(self.db,"turbine inspection checklist")["status"],"evidence")
            finally:server.shutdown();worker.join(2)
    def test_mixed_preflight_and_selected_subset(self):
        from examples.fixtures import make_pdf
        (self.folder/"scan.pdf").write_bytes(make_pdf([None]))
        (self.folder/"long.pdf").write_bytes(make_pdf(["synthetic"]*13))
        (self.folder/"bad.json").write_text("{not valid}",encoding="utf8")
        (self.folder/"other.md").write_text("Synthetic warehouse aisle label code purple.",encoding="utf8")
        (self.folder/"MSME registration.pdf").write_bytes(b"not a pdf")
        ident=sources.register(self.db,self.folder,"Mixed")["id"];p=sources.preview(self.db,ident)
        self.assertEqual(p["ready_count"],2);self.assertEqual(p["rejected_count"],3);self.assertEqual(p["skipped_entries"],1)
        rows={r["path"]:r for r in p["files"]}
        self.assertIn("no extractable text",rows["scan.pdf"]["reason"])
        self.assertIn("page limit",rows["long.pdf"]["reason"])
        self.assertEqual(rows["bad.json"]["reason"],"Malformed JSON.")
        self.assertNotIn("purple",str(p))
        for selection in ([rows["scan.pdf"]["file_id"]],["a"*32],[],[rows["handbook.txt"]["file_id"]]*2):
            with self.assertRaises(ValueError):sources.import_confirmed(self.db,ident,p["snapshot"],selection)
        result=sources.import_confirmed(self.db,ident,p["snapshot"],[rows["handbook.txt"]["file_id"]])
        self.assertEqual(result["files"],1);self.assertEqual(retrieve(self.db,"warehouse aisle label purple")["status"],"refused")
        self.assertEqual(retrieve(self.db,"turbine inspection checklist")["status"],"evidence")
    def test_chunk_batch_limit(self):
        for name in ("many1.md","many2.md"):
            (self.folder/name).write_text("\n\n".join("Synthetic distinct passage "+str(i) for i in range(210)),encoding="utf8")
        ident=sources.register(self.db,self.folder,"Chunks")["id"];p=sources.preview(self.db,ident)
        files=[f for f in p["files"] if f["path"].startswith("many")]
        self.assertEqual(sum(f["chunks"] for f in files),420)
        with self.assertRaisesRegex(ValueError,"400 chunks"):sources.import_confirmed(self.db,ident,p["snapshot"],[f["file_id"] for f in files])
        self.assertEqual(sources.import_confirmed(self.db,ident,p["snapshot"],[files[0]["file_id"]])["files"],1)
    def test_same_mtime_content_change(self):
        import os
        ident=sources.register(self.db,self.folder,"Stale hash")["id"];p=sources.preview(self.db,ident)
        before=self.doc.stat();self.doc.write_bytes(self.doc.read_bytes().replace(b"two",b"six"));os.utime(self.doc,ns=(before.st_atime_ns,before.st_mtime_ns))
        with self.assertRaisesRegex(ValueError,"Preview changed"):sources.import_confirmed(self.db,ident,p["snapshot"],[p["files"][0]["file_id"]])
    def test_block_top_level_and_unknown_id(self):
        with self.assertRaises(ValueError):sources.register(self.db,Path.home(),"Home")
        with self.assertRaises(ValueError):sources.preview(self.db,"x")

if __name__=="__main__":unittest.main()
