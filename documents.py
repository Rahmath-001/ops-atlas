"""Bounded, transactional local document ingestion with versioned provenance."""
import csv, hashlib, io, json, re, sqlite3, time
from contextlib import closing
from pathlib import Path
ROOT=Path(__file__).resolve().parent
INPUT_ROOT=ROOT/"knowledge_inputs"
ALLOWED={".txt",".md",".csv",".json",".pdf"}
MAX_PDF_PAGES=12
MAX_PDF_TEXT=48_000
MAX_BYTES=256*1024
MAX_CHUNKS=400
MAX_CHARS=1100
def digest(data): return hashlib.sha256(data).hexdigest()
def now(): return time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
def setup(con):
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS knowledge USING fts5(id UNINDEXED,title,section,body,updated UNINDEXED,tokenize='porter unicode61')")
    con.execute("""CREATE TABLE IF NOT EXISTS document_registry (
        document_id TEXT PRIMARY KEY,path TEXT UNIQUE NOT NULL,sha256 TEXT NOT NULL,
        version INTEGER NOT NULL,indexed_at TEXT NOT NULL,format TEXT NOT NULL,bytes INTEGER NOT NULL,chunks INTEGER NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS chunk_provenance (
        chunk_id TEXT PRIMARY KEY,document_id TEXT NOT NULL,ordinal INTEGER NOT NULL,
        line_start INTEGER NOT NULL,line_end INTEGER NOT NULL,sha256 TEXT NOT NULL,
        version INTEGER NOT NULL,content_hash TEXT NOT NULL,
        FOREIGN KEY(document_id) REFERENCES document_registry(document_id))""")
    if "page" not in {r[1] for r in con.execute("PRAGMA table_info(chunk_provenance)")}:
        con.execute("ALTER TABLE chunk_provenance ADD COLUMN page INTEGER")
    con.execute("""CREATE TABLE IF NOT EXISTS document_audit (id INTEGER PRIMARY KEY,event_at TEXT NOT NULL,event TEXT NOT NULL,
        document_id TEXT,version INTEGER,file_name TEXT NOT NULL,digest TEXT NOT NULL,count INTEGER NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS query_trace (id INTEGER PRIMARY KEY,event_at TEXT NOT NULL,question_hash TEXT NOT NULL,
        chars INTEGER NOT NULL,outcome TEXT NOT NULL,provider TEXT NOT NULL,retrieval TEXT NOT NULL,source_count INTEGER NOT NULL,
        elapsed_ms REAL NOT NULL,model_available INTEGER NOT NULL)""")
def _safe_files(directory):
    root=INPUT_ROOT.resolve()
    directory=Path(directory).resolve()
    if not directory.is_relative_to(root) or not directory.is_dir():
        raise ValueError("Use a directory inside the project's knowledge_inputs folder.")
    if INPUT_ROOT.is_symlink() or INPUT_ROOT.is_junction(): raise ValueError("Linked input root rejected.")
    result=[]; total=0
    for p in sorted(directory.rglob("*")):
        if p.is_symlink() or p.is_junction(): raise ValueError("Linked input entry rejected.")
        if p.is_dir(): continue
        if not p.is_file() or not p.resolve().is_relative_to(root): raise ValueError("Unexpected input entry.")
        if p.suffix.lower() not in ALLOWED: continue
        size=p.stat().st_size; total+=size
        if size>MAX_BYTES or total>2*1024*1024 or len(result)>=80: raise ValueError("Import batch limit exceeded.")
        result.append(p)
    return result
def _passages(path,text):
    suffix=path.suffix.lower()
    if suffix==".csv":
        reader=csv.DictReader(io.StringIO(text))
        headers=reader.fieldnames
        if not headers or len(headers)>30 or len(set(headers))!=len(headers) or any(not h.strip() for h in headers):
            raise ValueError("CSV headers must be present, unique and bounded.")
        previous=reader.line_num
        for record in reader:
            start=previous+1; previous=reader.line_num
            if None in record or any(v is None for v in record.values()): raise ValueError("Malformed CSV row.")
            body="; ".join(f"{k}: {v}" for k,v in record.items())
            if len(body)>MAX_CHARS: raise ValueError("CSV row too long.")
            yield f"CSV row ending at line {previous}",body,start,previous
    elif suffix==".json":
        data=json.loads(text)
        if isinstance(data,dict): values=list(data.items())
        elif isinstance(data,list): values=[(f"Record {i+1}",v) for i,v in enumerate(data)]
        else: raise ValueError("JSON must contain an object or array.")
        for key,value in values:
            body=f"{key}: "+json.dumps(value,ensure_ascii=False,separators=(", ",": "))
            if len(body)>MAX_CHARS: raise ValueError("JSON record too long.")
            yield str(key)[:100],body,1,max(1,text.count("\n")+1)
    else:
        section="Document"; buffer=[]; length=0
        def flush():
            return section,"\n".join(s for _,s in buffer),buffer[0][0],buffer[-1][0]
        for number,line in enumerate(text.splitlines(),1):
            if suffix==".md" and re.match(r"^#{1,6}\s+\S",line):
                if buffer: yield flush()
                buffer=[]; length=0; section=line.lstrip("#").strip()[:100]; continue
            if not line.strip():
                if buffer: yield flush()
                buffer=[]; length=0; continue
            if len(line)>MAX_CHARS: raise ValueError("Overlong text line; split into shorter lines.")
            if buffer and length+1+len(line)>MAX_CHARS:
                yield flush(); buffer=[]; length=0
            buffer.append((number,line)); length+=len(line)+1
        if buffer: yield flush()
def pdf_passages(raw):
    """Text PDFs only; preserve page provenance, never infer PDF line positions."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValueError("PDF import requires the optional local pypdf parser.") from exc
    try:
        reader=PdfReader(io.BytesIO(raw),strict=True)
        if reader.is_encrypted: raise ValueError("Encrypted PDFs are not supported.")
        if not 1<=len(reader.pages)<=MAX_PDF_PAGES: raise ValueError("PDF page limit exceeded.")
        total=0
        for number,page in enumerate(reader.pages,1):
            text=page.extract_text() or ""
            text=" ".join(text.split())
            if not text or not any(c.isalnum() for c in text):
                raise ValueError(f"PDF page {number} has no extractable text; scanned or blank pages are not supported.")
            total+=len(text)
            if total>MAX_PDF_TEXT: raise ValueError("PDF extracted text limit exceeded.")
            chunk=""
            for word in text.split():
                if len(word)>MAX_CHARS: raise ValueError("PDF text token too long.")
                if chunk and len(chunk)+len(word)+1>MAX_CHARS:
                    yield f"PDF page {number}",chunk,0,0,number
                    chunk=""
                chunk=(chunk+" "+word).strip()
            if chunk: yield f"PDF page {number}",chunk,0,0,number
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Invalid or unsupported PDF; no content indexed.") from exc

def _prepare(directory):
    prepared=[]; chunks=0; root=INPUT_ROOT.resolve(); total=0
    for p in _safe_files(directory):
        raw=p.read_bytes(); total+=len(raw)
        if len(raw)>MAX_BYTES or total>2*1024*1024: raise ValueError("Input changed during import and exceeds limit.")
        rel=p.relative_to(root).as_posix()
        if p.suffix.lower()==".pdf":
            sections=list(pdf_passages(raw))
        else:
            text=raw.decode("utf-8-sig",errors="strict")
            if "\x00" in text: raise ValueError("Binary content rejected.")
            sections=[(*row,None) for row in _passages(p,text)]
        if not sections: raise ValueError("Empty document: "+p.name)
        chunks+=len(sections)
        if chunks>MAX_CHUNKS: raise ValueError("Input batch exceeds chunk limit.")
        prepared.append((rel,digest(raw),len(raw),sections,p.stem,p.suffix.lower()[1:]))
    return prepared
def import_directory(db,directory=INPUT_ROOT):
    """All-or-nothing incremental import. Missing files never silently deleted."""
    return import_prepared(db,_prepare(directory))
def import_prepared(db,prepared,source_id=None):
    results=[]
    with closing(sqlite3.connect(db,timeout=10)) as con:
        con.execute("PRAGMA foreign_keys=ON")
        with con:
            setup(con)
            con.execute("BEGIN IMMEDIATE")
            for path,sha,size,sections,title,fmt in prepared:
                prior=con.execute("SELECT document_id,sha256,version FROM document_registry WHERE path=?",(path,)).fetchone()
                duplicate=con.execute("SELECT document_id,version FROM document_registry WHERE sha256=? AND path<>? AND "+("path LIKE ?" if source_id else "path NOT LIKE ?"),(sha,path,"selected:"+source_id+"/%" if source_id else "selected:%")).fetchone()
                at=now()
                if prior and prior[1]==sha: ident,_,version=prior; action="unchanged"
                elif duplicate:
                    ident,version=duplicate
                    action="duplicate_conflict_retained" if prior else "duplicate_skipped"
                else:
                    ident=prior[0] if prior else "doc-"+digest(path.encode())[:20]
                    version=prior[2]+1 if prior else 1
                    action="updated" if prior else "indexed"
                    if prior:
                        ids=con.execute("SELECT chunk_id FROM chunk_provenance WHERE document_id=?",(ident,)).fetchall()
                        con.executemany("DELETE FROM knowledge WHERE id=?",ids)
                        con.execute("DELETE FROM chunk_provenance WHERE document_id=?",(ident,))
                    con.execute("""INSERT INTO document_registry VALUES (?,?,?,?,?,?,?,?)
                        ON CONFLICT(document_id) DO UPDATE SET sha256=excluded.sha256,version=excluded.version,
                        indexed_at=excluded.indexed_at,format=excluded.format,bytes=excluded.bytes,chunks=excluded.chunks""",
                        (ident,path,sha,version,at,fmt,size,len(sections)))
                    for ordinal,(section,body,first,last,page) in enumerate(sections,1):
                        cid=f"{ident}-c{ordinal:04d}"
                        con.execute("INSERT INTO knowledge VALUES (?,?,?,?,?)",(cid,title,section,body,at))
                        con.execute("INSERT INTO chunk_provenance(chunk_id,document_id,ordinal,line_start,line_end,sha256,version,content_hash,page) VALUES (?,?,?,?,?,?,?,?,?)",
                                    (cid,ident,ordinal,first,last,sha,version,digest(body.encode()),page))
                con.execute("INSERT INTO document_audit(event_at,event,document_id,version,file_name,digest,count) VALUES (?,?,?,?,?,?,?)",
                            (at,action,ident,version,path,sha,len(sections)))
                results.append({"path":path,"document_id":ident,"version":version,"event":action,"chunks":len(sections)})
    return {"files":len(results),"results":results}
def sources_metadata(con,ids):
    if not ids or not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chunk_provenance'").fetchone(): return {}
    marks=",".join("?" for _ in ids)
    page_column="p.page" if "page" in {r[1] for r in con.execute("PRAGMA table_info(chunk_provenance)")} else "NULL"
    rows=con.execute(f"""SELECT p.chunk_id,p.document_id,d.path,d.format,p.version,p.ordinal,p.line_start,p.line_end,p.sha256,p.content_hash,{page_column}
        FROM chunk_provenance p JOIN document_registry d ON d.document_id=p.document_id WHERE p.chunk_id IN ({marks})""",ids).fetchall()
    result={r[0]:dict(zip(("document_id","path","format","version","chunk_ordinal","line_start","line_end","document_sha256","chunk_sha256","page"),r[1:])) for r in rows}
    for meta in result.values():
        if meta["page"] is not None: meta["line_start"]=meta["line_end"]=None
        meta["source_kind"]="user-selected" if meta["path"].startswith("selected:") else "synthetic"
    return result
def stats(db):
    with closing(sqlite3.connect(db)) as con:
        setup(con)
        count=con.execute("SELECT count(*) FROM knowledge").fetchone()[0]
        docs=con.execute("SELECT count(*),coalesce(sum(chunks),0) FROM document_registry").fetchone()
        traces=con.execute("SELECT count(*),round(avg(elapsed_ms),2) FROM query_trace").fetchone()
        outcomes=con.execute("SELECT outcome,count(*) FROM query_trace GROUP BY outcome ORDER BY outcome").fetchall()
        return {"indexed_sections":count,"imported_documents":docs[0],"imported_chunks":docs[1],"legacy_sections":count-docs[1],
                "trace_count":traces[0],"mean_trace_ms":traces[1],"outcomes":dict(outcomes)}
def list_documents(db):
    with closing(sqlite3.connect(db)) as con:
        con.row_factory=sqlite3.Row; setup(con)
        return [dict(r) for r in con.execute("SELECT * FROM document_registry ORDER BY path")]
def audit(db,limit=30):
    with closing(sqlite3.connect(db)) as con:
        con.row_factory=sqlite3.Row; setup(con)
        return [dict(r) for r in con.execute("SELECT * FROM document_audit ORDER BY id DESC LIMIT ?",(min(max(int(limit),1),100),))]
def record_trace(db,question,result,elapsed_ms):
    # No raw user question, excerpts, answer, model prompt, or full machine paths.
    with closing(sqlite3.connect(db,timeout=10)) as con:
        with con:
            setup(con)
            con.execute("INSERT INTO query_trace(event_at,question_hash,chars,outcome,provider,retrieval,source_count,elapsed_ms,model_available) VALUES (?,?,?,?,?,?,?,?,?)",
                        (now(),digest(question.encode()),len(question),str(result.get("status","unknown")),str(result.get("provider","none")),
                        str(result.get("retrieval","unknown")),len(result.get("sources",[])),round(elapsed_ms,3),
                        int(result.get("provider")=="ollama" and result.get("status")=="answered")))
