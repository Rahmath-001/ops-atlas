"""Independent synthetic side-by-side eval, local inference is explicit opt-in."""
import argparse,json,tempfile,time,statistics
from pathlib import Path
from unittest.mock import patch
from ops_atlas.retrieval import build
from ops_atlas.rag import ask
from ops_atlas.paths import BASELINE_CORPUS, LOCAL_RESULTS
from ops_atlas.documents import import_directory
from ops_atlas.rag import model_readiness,MODEL
from examples.fixtures import make_pdf
CASES=[
 ("How often should the pressure gauge be inspected?",1,"14 days"),
 ("Where should staff retrieve custody parcels from?",2,"locker seven"),
 ("Which refrigeration temperature for mango desserts?",None,None),
 ("How do I configure a satellite trajectory?",None,None),
]
def measure(db,provider,model):
    rows=[]
    for question,page,answer in CASES:
        t=time.perf_counter()
        r=ask(db,question,provider=provider,model=model)
        elapsed=round((time.perf_counter()-t)*1000,2)
        matches=[s for s in r.get("sources",[]) if s.get("provenance",{}).get("page")==page and s["id"] in r.get("citations",[])]
        passed=(r["status"]=="refused" and not r["citations"]) if page is None else (
            r["status"]==("answered" if provider=="ollama" else "evidence") and bool(matches) and answer in r["answer"])
        rows.append({"question":question,"status":r["status"],"actual_provider":r["provider"],
                     "expected_page":page,"passed":passed,"elapsed_ms":elapsed})
    return {"total":len(rows),"passed":sum(r["passed"] for r in rows),
            "mean_ms":round(statistics.mean(r["elapsed_ms"] for r in rows),2),
            "actual_model_answers":sum(r["actual_provider"]=="ollama" and r["status"]=="answered" for r in rows),
            "rows":rows}
if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--include-model",action="store_true")
    parser.add_argument("--model",default=MODEL);args=parser.parse_args()
    report={"scope":"Four independently authored synthetic PDF cases, two supported/two unsupported. Not external validation; no user documents.","model_requested":args.include_model}
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)/"input";folder.mkdir();db=Path(temp)/"test.db";build(db,BASELINE_CORPUS)
        (folder/"synthetic-procedures.pdf").write_bytes(make_pdf(["Synthetic calibration: inspect the pressure gauge every 14 days.","Synthetic parcel custody: retrieve packages from locker seven."]))
        with patch("ops_atlas.documents.INPUT_ROOT",folder):import_directory(db,folder)
        report["extractive"]=measure(db,"extractive",args.model)
        if args.include_model:
            readiness=model_readiness(args.model);report["readiness"]=readiness
            report["ollama"]=measure(db,"ollama",args.model) if readiness["ready"] else {"status":"skipped","reason":readiness["reason"]}
        else:
            report["ollama"]={"status":"not_requested","reason":"Explicit --include-model required. No inference started."}
    LOCAL_RESULTS.mkdir(parents=True,exist_ok=True)
    (LOCAL_RESULTS/"pdf-comparison-results.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(json.dumps(report,indent=2))
