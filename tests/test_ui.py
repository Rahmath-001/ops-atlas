import http.client
import json
import threading
import tempfile
from ops_atlas import retrieval as app
from ops_atlas.paths import PROJECT_ROOT as ROOT, BASELINE_CORPUS, BASELINE_CASES, WEB_STATIC
import unittest
from pathlib import Path
from unittest.mock import patch
from ops_atlas import rag
from ops_atlas.web.server import serve

class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        db=Path(cls.temp.name)/'test.db'
        app.build(db,BASELINE_CORPUS)
        cls.model_mock=patch.object(rag.Ollama,'generate',side_effect=rag.ModelUnavailable('Synthetic model-unavailable condition.'))
        cls.model_mock.start()
        cls.server=serve(0,db)
        cls.port=cls.server.server_port
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        cls.model_mock.stop()
        cls.temp.cleanup()
    def request(self, method, path, data=None, *, origin=True, headers=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=15)
        head={"Content-Type":"application/json"}
        if origin:head["Origin"]=f"http://127.0.0.1:{self.port}"
        if headers:head.update(headers)
        body=json.dumps(data).encode("utf-8") if data is not None else None
        try:
            conn.request(method,path,body,head)
            res=conn.getresponse()
            return res.status,dict(res.getheaders()),res.read().decode("utf-8")
        finally:conn.close()
    def ask(self,question,provider="extractive",retrieval="lexical"):
        status,_,body=self.request("POST","/api/query",dict(question=question,provider=provider,retrieval=retrieval))
        self.assertEqual(status,200,body)
        return json.loads(body)
    def test_assets_headers(self):
        for url in ("/","/ui.js","/ui.css"):
            code,h,body=self.request("GET",url)
            self.assertEqual(code,200)
            self.assertIn("frame-ancestors 'none'",h["Content-Security-Policy"])
        self.assertEqual(self.request("GET","/app.py")[0],404)
    def test_retrieval(self):
        out=self.ask("password reset links expire")
        self.assertEqual(out["status"],"evidence")
        self.assertEqual(out["sources"][0]["id"],"access-01")
    def test_refusal(self):
        self.assertEqual(self.ask("quantum entanglement experiment")["status"],"refused")
    def test_invalid_inputs(self):
        for q in (""," "*20,"x"*501):
            self.assertEqual(self.request("POST","/api/query",{"question":q})[0],400)
        self.assertEqual(self.request("POST","/api/query",{"question":"refund","provider":[]})[0],400)
    def test_xss_untrusted_strings(self):
        out=self.ask("<script>alert(1)</script> password reset links")
        self.assertIsInstance(out["sources"],list)
        self.assertNotIn("<script>",json.dumps(out))
        js=(WEB_STATIC/"ui.js").read_text()
        self.assertNotIn("innerHTML",js)
    def test_cross_origin_and_host(self):
        self.assertEqual(self.request("POST","/api/query",{"question":"refund"},origin=False)[0],403)
        self.assertEqual(self.request("POST","/api/query",{"question":"refund"},headers={"Origin":"https://evil.invalid"})[0],403)
        self.assertEqual(self.request("GET","/",headers={"Host":"evil.invalid"})[0],403)
    def test_unsupported_content_type(self):
        self.assertEqual(self.request("POST","/api/query",{"question":"refund"},headers={"Content-Type":"text/plain"})[0],415)
    def test_local_model_disclosure(self):
        with patch.object(rag.Ollama,"generate",side_effect=rag.ModelUnavailable("Synthetic unavailable regression")):
            out=self.ask("password reset links expire",provider="ollama")
        self.assertEqual(out["status"],"model_unavailable",out)
        self.assertIn("sources",out)
if __name__=="__main__":unittest.main(verbosity=2)
