"""Offline evidence retrieval baseline. No model or network requests."""
import json, re, sqlite3
from .documents import sources_metadata
from contextlib import closing
from pathlib import Path

STOP = set("a an the of to do does is are for our we can may how what when where who please tell me about in on with and or it i my if by this that be from".split())

def tokens(text):
    return {word for word in re.findall(r"[a-z0-9]+", text.lower()) if len(word)>1 and word not in STOP}

def build(db, corpus):
    docs = json.loads(Path(corpus).read_text(encoding="utf-8"))
    if not isinstance(docs, list) or len({d["id"] for d in docs}) != len(docs):
        raise ValueError("Expected a list of uniquely identified documents")
    con = sqlite3.connect(db)
    try:
        with con:
            con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS knowledge USING fts5(id UNINDEXED, title, section, body, updated UNINDEXED, tokenize='porter unicode61')")
            if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chunk_provenance'").fetchone():
                con.execute("DELETE FROM knowledge WHERE id NOT IN (SELECT chunk_id FROM chunk_provenance)")
            else:
                con.execute("DELETE FROM knowledge")
            for d in docs:
                if str(d.get("id","")).startswith("doc-"):
                    raise ValueError("Reserved document ID prefix")
                for key in ("id", "title", "section", "body", "updated"):
                    if not isinstance(d[key], str) or not d[key].strip():
                        raise ValueError("Invalid document field: "+key)
                con.execute("INSERT INTO knowledge VALUES (?,?,?,?,?)", tuple(d[k] for k in ("id","title","section","body","updated")))
        return len(docs)
    finally:
        con.close()

def retrieve(db, question, limit=3):
    terms = tokens(question)
    if not terms:
        return {"status":"refused","reason":"No searchable question terms","sources":[]}
    # FTS query constructed only from alphanumeric tokens; SQL uses bound parameters.
    query = " OR ".join('"'+t+'"' for t in sorted(terms))
    with closing(sqlite3.connect(db)) as con:
        hits = con.execute("SELECT id,title,section,body,updated,bm25(knowledge) AS score FROM knowledge WHERE knowledge MATCH ? ORDER BY score,id LIMIT ?", (query,max(1,min(limit,10)))).fetchall()
        metadata=sources_metadata(con,[h[0] for h in hits])
    sources=[]
    for ident,title,section,body,updated,score in hits:
        overlapping=terms & tokens(" ".join((title,section,body)))
        if len(overlapping)<2 or len(overlapping)/len(terms)<0.4:
            continue
        sources.append({"id":ident,"title":title,"section":section,"excerpt":body,"updated":updated,"bm25":round(score,5),"matched_terms":sorted(overlapping),**({"provenance":metadata[ident]} if ident in metadata else {})})
    if not sources:
        return {"status":"refused","reason":"Insufficient lexical evidence; ask a more specific question or add documentation.","sources":[]}
    return {"status":"evidence","reason":"Extractive retrieval only; review cited passages, not a generated answer.","sources":sources}

def evaluate(db, cases):
    examples=json.loads(Path(cases).read_text(encoding="utf-8"))
    result=[]
    for case in examples:
        answer=retrieve(db,case["q"])
        ids=[s["id"] for s in answer["sources"]]
        expected=case["expected"]
        passed=(bool(ids) and ids[0]==expected) if expected else answer["status"]=="refused"
        result.append({"question":case["q"],"expected_top":expected,"actual":ids,"status":answer["status"],"pass":passed})
    return {"cases":len(result),"passed":sum(x["pass"] for x in result),"accuracy":sum(x["pass"] for x in result)/len(result),"results":result}
