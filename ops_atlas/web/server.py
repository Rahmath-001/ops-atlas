"""Loopback-only document intelligence UI; synthetic corpus only."""
import argparse
import json
import sqlite3
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from .. import retrieval, documents, rag, sources
from ..paths import DEFAULT_DB, WEB_STATIC, SAVED_RESULTS, LOCAL_RESULTS

INBOX = documents.INPUT_ROOT / "synthetic_inbox"
MAX_BODY = 8192
MAX_QUESTION = 500
PROVIDERS = {"auto", "extractive", "ollama"}
RETRIEVALS = {"lexical", "hybrid"}
ASSETS = {"/": ("ui.html", "text/html; charset=utf-8"),
          "/ui.css": ("ui.css", "text/css; charset=utf-8"),
          "/ui.js": ("ui.js", "text/javascript; charset=utf-8")}
REPORTS = {"baseline": "evaluation-results.json", "heldout": "heldout-results.json",
           "mixed": "multi-format-eval-results.json", "pdf": "pdf-comparison-results.json"}
MAX_ROWS = 500

def read_db(db):
    """Read the index without creating files or altering schema."""
    con = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con

def exists(con, table):
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone())

def registry(con):
    if not exists(con, "document_registry"):
        return []
    return [dict(row) for row in con.execute("SELECT * FROM document_registry ORDER BY path LIMIT ?", (MAX_ROWS,))]

def overview(db):
    with closing(read_db(db)) as con:
        docs = registry(con)
        count = con.execute("SELECT count(*) FROM knowledge").fetchone()[0]
        traces = []
        if exists(con, "query_trace"):
            # Do not expose hashes, raw text, or IDs to the browser.
            traces = [dict(row) for row in con.execute(
                "SELECT event_at,chars,outcome,provider,retrieval,source_count,elapsed_ms,model_available FROM query_trace ORDER BY id DESC LIMIT 50")]
        trace_total = con.execute("SELECT count(*) FROM query_trace").fetchone()[0] if exists(con, "query_trace") else 0
        trace_mean = con.execute("SELECT round(avg(elapsed_ms),2) FROM query_trace").fetchone()[0] if trace_total else None
        return {"indexed_sections": count, "imported_documents":len(docs),
                "imported_chunks":sum(d["chunks"] for d in docs),
                "trace_count":trace_total,"mean_trace_ms":trace_mean,"traces":traces}

def corpus(db):
    with closing(read_db(db)) as con:
        rows = [dict(row) for row in con.execute("SELECT id,title,section,updated FROM knowledge ORDER BY title,section,id LIMIT ?",(MAX_ROWS,))]
        meta = documents.sources_metadata(con, [row["id"] for row in rows])
        for row in rows:
            row["provenance"] = meta.get(row["id"])
        return {"documents":registry(con),"sections":rows,"limit":MAX_ROWS}

def source(db, ident):
    with closing(read_db(db)) as con:
        row = con.execute("SELECT id,title,section,body,updated FROM knowledge WHERE id=? LIMIT 1",(ident,)).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["provenance"] = documents.sources_metadata(con,[ident]).get(ident)
        item["versions"] = []
        item["document"] = None
        if item["provenance"] and exists(con,"document_audit"):
            info=con.execute("SELECT * FROM document_registry WHERE document_id=?", (item["provenance"]["document_id"],)).fetchone()
            item["document"]=dict(info) if info is not None else None
            item["versions"] = [dict(row) for row in con.execute(
                "SELECT event_at,event,version,file_name,digest,count FROM document_audit WHERE document_id=? ORDER BY id DESC LIMIT 50",
                (item["provenance"]["document_id"],))]
        return item

def inbox_preview():
    if not INBOX.exists():
        return {"folder":"knowledge_inputs/synthetic_inbox","files":[],"snapshot":None}
    # Guard links before resolving any path, including parent roots.
    if INBOX.is_symlink() or INBOX.is_junction() or documents.INPUT_ROOT.is_symlink() or documents.INPUT_ROOT.is_junction():
        raise ValueError("Linked inbox rejected.")
    files=[]
    for p in documents._safe_files(INBOX):
        raw=p.read_bytes()
        if len(raw)>documents.MAX_BYTES:
            raise ValueError("Inbox file exceeds size limit.")
        files.append({"name":p.relative_to(INBOX).as_posix(),"bytes":len(raw),"format":p.suffix.lower()[1:],
                      "sha256":documents.digest(raw)})
    snapshot=documents.digest(json.dumps(files,sort_keys=True).encode())
    return {"folder":"knowledge_inputs/synthetic_inbox","files":files,"snapshot":snapshot}

def evaluation():
    out={}
    for name, filename in REPORTS.items():
        p=LOCAL_RESULTS/filename if (LOCAL_RESULTS/filename).is_file() else SAVED_RESULTS/filename
        if p.is_file() and p.stat().st_size < 1_000_000:
            out[name]={"report":json.loads(p.read_text(encoding="utf-8-sig")),
                       "modified":time.strftime("%Y-%m-%d %H:%M UTC",time.gmtime(p.stat().st_mtime))}
    return out

def make_handler(db):
    class Handler(BaseHTTPRequestHandler):
        server_version = "KnowledgeLocal/2.0"
        def setup(self):
            super().setup()
            self.connection.settimeout(10)
        def response(self, code, body, content_type):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)
        def json_response(self, code, value):
            self.response(code, json.dumps(value, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
        def host_ok(self):
            return self.headers.get("Host", "") == f"127.0.0.1:{self.server.server_port}" and self.headers.get("Sec-Fetch-Site","") not in ("cross-site","same-site")
        def do_GET(self):
            if not self.host_ok():
                self.json_response(403, {"error": "Only the loopback host is supported."})
                return
            parsed = urlsplit(self.path)
            route = parsed.path
            if route in ASSETS:
                filename, content_type = ASSETS[route]
                self.response(200, (WEB_STATIC / filename).read_bytes(), content_type)
                return
            try:
                if route == "/api/overview":
                    result=overview(db)
                elif route == "/api/corpus":
                    result=corpus(db)
                elif route == "/api/source":
                    args=parse_qs(parsed.query)
                    ids=args.get("id",[])
                    if set(args)!={"id"} or len(ids)!=1 or not 0<len(ids[0])<=150:
                        self.json_response(400,{"error":"Select an indexed source ID."})
                        return
                    result=source(db,ids[0])
                    if result is None:
                        self.json_response(404,{"error":"Source is not indexed."})
                        return
                elif route == "/api/inbox":
                    result=inbox_preview()
                elif route == "/api/registered-sources":
                    result=sources.list_sources(db)
                elif route == "/api/registered-preview":
                    args=parse_qs(parsed.query)
                    if set(args)!={"id"} or len(args["id"])!=1:raise ValueError("Select a registered folder ID.")
                    result=sources.preview(db,args["id"][0])
                elif route == "/api/evaluation":
                    result=evaluation()
                elif route == "/api/model":
                    result=rag.model_readiness() if hasattr(rag,"model_readiness") else {"ready":False,"reason":"Readiness adapter not installed."}
                else:
                    self.json_response(404, {"error": "Not found."})
                    return
                self.json_response(200,result)
            except (sqlite3.Error, OSError, ValueError):
                self.json_response(503,{"error":"Local corpus or report unavailable. Check the terminal and the selected index."})
        def do_POST(self):
            if not self.host_ok() or self.headers.get("Origin") != f"http://127.0.0.1:{self.server.server_port}":
                self.json_response(403, {"error": "Requests must come from this local page."})
                return
            route=self.path
            if route not in ("/api/query","/api/ingest","/api/clear-traces","/api/registered-import"):
                self.json_response(404, {"error": "Not found."})
                return
            if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                self.json_response(415, {"error": "Expected JSON."})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= MAX_BODY:
                    self.json_response(413, {"error": "Request too large or empty."})
                    return
                data = json.loads(self.rfile.read(size).decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("Expected an object.")
                if route == "/api/query":
                    if set(data) - {"question", "provider", "retrieval", "trace"}:
                        raise ValueError("Unexpected fields.")
                    question = data.get("question")
                    provider = data.get("provider", "extractive")
                    retrieval = data.get("retrieval", "lexical")
                    trace = data.get("trace",False)
                    if not isinstance(question, str) or not question.strip() or len(question) > MAX_QUESTION:
                        raise ValueError("Enter a question of 1-500 characters.")
                    if not isinstance(provider, str) or provider not in PROVIDERS or not isinstance(retrieval, str) or retrieval not in RETRIEVALS or not isinstance(trace,bool):
                        raise ValueError("Select a supported mode.")
                elif route == "/api/ingest":
                    if set(data)!={"confirm","snapshot"} or data.get("confirm") is not True or not isinstance(data.get("snapshot"),str) or len(data["snapshot"])!=64:
                        raise ValueError("Review the inbox before confirming import.")
                elif route=="/api/registered-import":
                    if set(data)!={"id","snapshot","confirm","selection"} or data.get("confirm") is not True or not isinstance(data.get("id"),str) or not isinstance(data.get("snapshot"),str) or len(data["snapshot"])!=64 or not isinstance(data.get("selection"),list):raise ValueError("Review the registered folder before confirming.")
                elif set(data)!={"confirm"} or data.get("confirm") is not True:
                    raise ValueError("Explicit local confirmation required.")
            except (ValueError, UnicodeDecodeError, TimeoutError) as error:
                self.json_response(400, {"error": str(error)[:150]})
                return
            try:
                if route == "/api/ingest":
                    preview=inbox_preview()
                    if not preview["files"]:
                        self.json_response(400,{"error":"Inbox contains no supported files."})
                        return
                    if preview["snapshot"]!=data["snapshot"]:
                        self.json_response(409,{"error":"Inbox changed. Refresh, review and confirm again."})
                        return
                    result=documents.import_directory(db,INBOX)
                elif route == "/api/registered-import":
                    result=sources.import_confirmed(db,data["id"],data["snapshot"],data["selection"])
                elif route == "/api/clear-traces":
                    with closing(sqlite3.connect(db)) as con:
                        with con:
                            result={"cleared":con.execute("DELETE FROM query_trace").rowcount} if exists(con,"query_trace") else {"cleared":0}
                else:
                    start=time.perf_counter()
                    result=rag.ask(db,question,provider=provider,retrieval=retrieval,trace=trace)
                    result["elapsed_ms"]=round((time.perf_counter()-start)*1000,2)
                self.json_response(200,result)
            except ValueError as exc:
                safe={"Select one or more valid reviewed files.","Preview changed; review again.","Selection contains unreviewed or rejected files.","Selected files exceed 400 chunks; choose a smaller batch.","Selection changed; review again."}
                message=str(exc) if route=="/api/registered-import" and str(exc) in safe else "Import rejected: check file format, size, encoding, links and batch limits."
                self.json_response(400,{"error":message})
            except Exception:
                self.json_response(503, {"error": "Knowledge index or local model unavailable. Check the terminal and verify the index exists."})
        def log_message(self, format, *args):
            # No paths, question text, source identifiers or payloads.
            if len(args)>1:
                super().log_message("Request status %s",args[1])
    return Handler

def serve(port=8765, db=DEFAULT_DB):
    return ThreadingHTTPServer(("127.0.0.1", port), make_handler(db))

def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=8765)
    cli.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = cli.parse_args(argv)
    with serve(args.port, args.db) as server:
        print(f"Open http://127.0.0.1:{server.server_port}/ - local synthetic demo", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__ == "__main__":
    main()
