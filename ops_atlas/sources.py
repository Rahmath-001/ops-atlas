"""Explicit folder registration, bounded previews and confirmed imports. Local only."""
from pathlib import Path
from contextlib import closing
import hashlib,json,os,re,sqlite3,stat
from . import documents as d

MAX_ENTRIES=500
MAX_DEPTH=4
MAX_SOURCES=8
SENSITIVE=re.compile(r"(^|[_. -])(env|secret[s]?|credential[s]?|password[s]?|token[s]?|key[s]?|private|payroll|bank|identity|passport|aadhaar|aadhar|kyc|backup|financial|salary|patient|medical|legal|msme|udyam|tax|registration|certificate|contract|gst)([_. -]|$)",re.I)
SKIP_DIRS={"node_modules","runtime","__pycache__","appdata","windows","program files","program files (x86)","system volume information","$recycle.bin"}
def schema(con):
    con.execute("CREATE TABLE IF NOT EXISTS selected_sources(id TEXT PRIMARY KEY, label TEXT NOT NULL, root TEXT UNIQUE NOT NULL)")
def _safe_component(p):
    if p.name.startswith(".") or SENSITIVE.search(p.name) or p.name.lower() in SKIP_DIRS:return False
    info=p.lstat()
    attrs=getattr(info,"st_file_attributes",0)
    return not (p.is_symlink() or p.is_junction() or attrs & (stat.FILE_ATTRIBUTE_HIDDEN|stat.FILE_ATTRIBUTE_SYSTEM|stat.FILE_ATTRIBUTE_REPARSE_POINT))
def safe_root(folder):
    p=Path(folder)
    if not p.is_absolute():raise ValueError("Choose one specific absolute folder.")
    if any(part==".." for part in p.parts):raise ValueError("Parent traversal rejected.")
    for a in (p,*p.parents):
        if a.parent==a:continue
        if not _safe_component(a):raise ValueError("Hidden, sensitive or linked folder rejected.")
    p=p.resolve(strict=True)
    home=Path.home().resolve()
    if not p.is_dir() or not p.is_relative_to(home) or p in (home,home/"Desktop",home/"Documents",home/"Downloads"):
        raise ValueError("Choose a specific subfolder under your user profile, not a top-level profile directory.")
    return p
def register(db,folder,label):
    root=safe_root(folder)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,49}",label):raise ValueError("Label must be 1-50 simple characters.")
    with closing(sqlite3.connect(db)) as con:
        with con:
            schema(con)
            existing=con.execute("SELECT id,root FROM selected_sources").fetchall()
            for ident,existing_root in existing:
                other=Path(existing_root)
                if root==other:return {"id":ident,"event":"already_registered"}
                if root.is_relative_to(other) or other.is_relative_to(root):raise ValueError("Overlapping registered source folder rejected.")
            if len(existing)>=MAX_SOURCES:raise ValueError("Maximum registered sources reached.")
            ident=hashlib.sha256(str(root).casefold().encode()).hexdigest()[:16]
            con.execute("INSERT INTO selected_sources VALUES (?,?,?)",(ident,label,str(root)))
    return {"id":ident,"label":label,"event":"registered","note":"No file indexed. Preview then explicitly confirm."}
def get_source(db,ident):
    if not re.fullmatch(r"[a-f0-9]{16}",ident):raise ValueError("Invalid source ID.")
    with closing(sqlite3.connect(db)) as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='selected_sources'").fetchone():raise ValueError("No registered source.")
        row=con.execute("SELECT label,root FROM selected_sources WHERE id=?",(ident,)).fetchone()
    if not row:raise ValueError("Unknown registered source.")
    return row[0],safe_root(row[1])
def list_sources(db):
    with closing(sqlite3.connect(db)) as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='selected_sources'").fetchone():return []
        return [{"id":r[0],"label":r[1]} for r in con.execute("SELECT id,label FROM selected_sources ORDER BY label")]
def scan(root):
    files=[];entries=0;skipped=0;total=0
    def walk(folder,depth):
        nonlocal entries,skipped,total
        with os.scandir(folder) as listing:
            for entry in listing:
                entries+=1
                if entries>MAX_ENTRIES:raise ValueError("Scan entry cap exceeded; choose a smaller folder.")
                p=Path(entry.path)
                if not _safe_component(p):skipped+=1;continue
                info=p.lstat()
                if stat.S_ISDIR(info.st_mode):
                    if depth>=MAX_DEPTH:skipped+=1
                    else:walk(p,depth+1)
                elif stat.S_ISREG(info.st_mode) and p.suffix.lower() in d.ALLOWED:
                    if info.st_size>d.MAX_BYTES:skipped+=1;continue
                    total+=info.st_size
                    if len(files)>=80 or total>2*1024*1024:raise ValueError("File or batch cap exceeded; choose a smaller folder.")
                    files.append({"path":p.relative_to(root).as_posix(),"bytes":info.st_size,"mtime_ns":info.st_mtime_ns,"format":p.suffix.lower()[1:]})
                else:skipped+=1
    walk(root,0)
    return sorted(files,key=lambda f:f["path"]),skipped
def _read(root,f):
    path=root.joinpath(*Path(f["path"]).parts)
    if not all(_safe_component(a) for a in (path,*[a for a in path.parents if a!=root and a.is_relative_to(root)])):raise ValueError("File path changed after preview.")
    info=path.lstat()
    if info.st_size!=f["bytes"] or info.st_mtime_ns!=f["mtime_ns"]:raise ValueError("File changed after preview.")
    with path.open("rb") as stream:raw=stream.read(d.MAX_BYTES+1)
    after=path.lstat()
    if len(raw)!=f["bytes"] or after.st_mtime_ns!=info.st_mtime_ns:raise ValueError("File changed during import.")
    return path,raw
def _parse(path,raw):
    if path.suffix.lower()==".pdf":
        import logging
        logging.getLogger("pypdf").setLevel(logging.CRITICAL)
        sections=list(d.pdf_passages(raw))
    else:
        text=raw.decode("utf-8-sig",errors="strict")
        if "\x00" in text:raise ValueError("Binary content rejected.")
        sections=[(*row,None) for row in d._passages(path,text)]
    if not sections:raise ValueError("Empty document.")
    if len(sections)>d.MAX_CHUNKS:raise ValueError("File chunk limit exceeded.")
    return sections
def _reason(exc):
    # Never return arbitrary exception strings, which may contain document text or absolute paths.
    if isinstance(exc,UnicodeDecodeError):return "Invalid UTF-8 encoding."
    if isinstance(exc,json.JSONDecodeError):return "Malformed JSON."
    if isinstance(exc,OSError):return "File unavailable or unreadable."
    known=("PDF page limit exceeded.","PDF extracted text limit exceeded.","Encrypted PDFs are not supported.",
           "Invalid or unsupported PDF; no content indexed.","PDF text token too long.",
           "CSV headers must be present, unique and bounded.","Malformed CSV row.","CSV row too long.",
           "JSON must contain an object or array.","JSON record too long.","Overlong text line; split into shorter lines.",
           "Binary content rejected.","Empty document.","File chunk limit exceeded.",
           "File path changed after preview.","File changed after preview.","File changed during import.",
           "PDF import requires the optional local pypdf parser.")
    message=str(exc)
    if message in known:return message
    if re.fullmatch(r"PDF page [0-9]+ has no extractable text; scanned or blank pages are not supported\.",message):return message
    return "Invalid or unsupported document structure."
def _preflight(db,ident,selected=None):
    label,root=get_source(db,ident);files,skipped=scan(root)
    rows=[];prepared=[];chunks=0
    for f in files:
        fileid=d.digest((ident+"/"+f["path"]).encode())[:32]
        row={**f,"file_id":fileid,"status":"rejected","chunks":0}
        try:
            path,raw=_read(root,f);row["content_sha256"]=d.digest(raw)
            sections=_parse(path,raw)
            row.update(status="ready",chunks=len(sections))
            if selected is not None and fileid in selected:
                chunks+=len(sections)
                if chunks<=d.MAX_CHUNKS:prepared.append(("selected:"+ident+"/"+f["path"],d.digest(raw),len(raw),sections,path.stem,f["format"]))
        except (ValueError,OSError,TypeError,RecursionError) as exc:row["reason"]=_reason(exc)
        rows.append(row)
    snapshot=d.digest(json.dumps({"source":ident,"files":rows},sort_keys=True).encode())
    # Never disclose file content or its direct hash; only aggregate snapshot authenticates the review.
    public=[{k:v for k,v in row.items() if k!="content_sha256"} for row in rows]
    result={"id":ident,"label":label,"files":public,"skipped_entries":skipped,"snapshot":snapshot,
            "ready_count":sum(r["status"]=="ready" for r in rows),"rejected_count":sum(r["status"]=="rejected" for r in rows),
            "max_chunks":d.MAX_CHUNKS,"note":"Local parsing preflight; no text indexed. Review files and select only non-sensitive items. Select smaller batches if total chunks exceed the cap."}
    return result,prepared,chunks
def preview(db,ident):
    return _preflight(db,ident)[0]
def import_confirmed(db,ident,snapshot,selection):
    if not isinstance(selection,list) or not 1<=len(selection)<=80 or any(not isinstance(v,str) or not re.fullmatch(r"[a-f0-9]{32}",v) for v in selection) or len(set(selection))!=len(selection):
        raise ValueError("Select one or more valid reviewed files.")
    selected=set(selection)
    p,prepared,chunks=_preflight(db,ident,selected)
    if not snapshot or p["snapshot"]!=snapshot:raise ValueError("Preview changed; review again.")
    ready={f["file_id"] for f in p["files"] if f["status"]=="ready"}
    if not selected.issubset(ready):raise ValueError("Selection contains unreviewed or rejected files.")
    if chunks>d.MAX_CHUNKS:raise ValueError("Selected files exceed 400 chunks; choose a smaller batch.")
    if len(prepared)!=len(selected):raise ValueError("Selection changed; review again.")
    return d.import_prepared(db,prepared,source_id=ident)
def remove(db,ident):
    # Index/config only, never delete original files; works even if source folder is missing.
    if not re.fullmatch(r"[a-f0-9]{16}",ident):raise ValueError("Invalid source ID.")
    with closing(sqlite3.connect(db)) as con:
        with con:
            schema(con);d.setup(con)
            if not con.execute("SELECT 1 FROM selected_sources WHERE id=?",(ident,)).fetchone():raise ValueError("Unknown registered source.")
            pattern="selected:"+ident+"/%"
            ids=[r[0] for r in con.execute("SELECT document_id FROM document_registry WHERE path LIKE ?",(pattern,))]
            for doc in ids:
                con.execute("DELETE FROM knowledge WHERE id IN (SELECT chunk_id FROM chunk_provenance WHERE document_id=?)",(doc,))
                con.execute("DELETE FROM chunk_provenance WHERE document_id=?",(doc,))
                con.execute("DELETE FROM document_audit WHERE document_id=?",(doc,))
                con.execute("DELETE FROM document_registry WHERE document_id=?",(doc,))
            con.execute("DELETE FROM selected_sources WHERE id=?",(ident,))
    return {"removed_indexed_documents":len(ids),"original_files_deleted":False,"note":"SQLite file remnants and browser session history may remain; not secure erasure."}
