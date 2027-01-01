"""Compare retrieval evidence against newly authored synthetic held-out queries; no live model."""
import json
import time
import tempfile
from pathlib import Path
from ops_atlas.rag import ask
from ops_atlas.retrieval import build
from ops_atlas.paths import BASELINE_CORPUS, HELDOUT_CASES, LOCAL_RESULTS

def run(db):
    cases = json.loads(HELDOUT_CASES.read_text(encoding="utf-8-sig"))
    rows={}
    for mode in ("lexical","hybrid"):
        results=[]
        for case in cases:
            start=time.perf_counter()
            out=ask(db,case["q"],provider="extractive",retrieval=mode)
            ids=[s["id"] for s in out.get("sources",[])]
            expected=case["expected"]
            passed=(bool(ids) and ids[0]==expected) if expected else out["status"]=="refused"
            results.append({"question":case["q"],"expected_top":expected,"actual_sources":ids,"status":out["status"],"pass":passed,"elapsed_ms":round((time.perf_counter()-start)*1000,2)})
        rows[mode]={"total":len(results),"top1_or_refusal_passed":sum(r["pass"] for r in results),"unsupported_cases":sum(r["expected_top"] is None for r in results),"correct_refusals":sum(r["expected_top"] is None and r["pass"] for r in results),"results":results}
    return {"scope":"16 held-out synthetic prompts against same five documents; retrieval not answer correctness. Not independent external validation. No model invoked.","modes":rows}
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as temp:
        db=Path(temp)/"test.db";build(db,BASELINE_CORPUS);report=run(db)
    LOCAL_RESULTS.mkdir(parents=True,exist_ok=True)
    (LOCAL_RESULTS/"heldout-results.json").write_text(json.dumps(report,indent=2), encoding="utf-8")
    print(json.dumps({k:{a:b for a,b in v.items() if a!="results"} for k,v in report["modes"].items()},indent=2))
