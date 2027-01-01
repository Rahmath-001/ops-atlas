"""Compare retrieval evidence against newly authored synthetic held-out queries; no live model."""
import json
import time
from pathlib import Path
import app
ROOT = Path(__file__).resolve().parent

def run():
    cases = json.loads((ROOT/"eval-heldout.json").read_text(encoding="utf-8-sig"))
    rows={}
    for mode in ("lexical","hybrid"):
        results=[]
        for case in cases:
            start=time.perf_counter()
            out=app.ask(ROOT/"knowledge.db",case["q"],provider="extractive",retrieval=mode)
            ids=[s["id"] for s in out.get("sources",[])]
            expected=case["expected"]
            passed=(bool(ids) and ids[0]==expected) if expected else out["status"]=="refused"
            results.append({"question":case["q"],"expected_top":expected,"actual_sources":ids,"status":out["status"],"pass":passed,"elapsed_ms":round((time.perf_counter()-start)*1000,2)})
        rows[mode]={"total":len(results),"top1_or_refusal_passed":sum(r["pass"] for r in results),"unsupported_cases":sum(r["expected_top"] is None for r in results),"correct_refusals":sum(r["expected_top"] is None and r["pass"] for r in results),"results":results}
    return {"scope":"16 held-out synthetic prompts against same five documents; retrieval not answer correctness. Not independent external validation. No model invoked.","modes":rows}
if __name__=="__main__":
    report=run()
    (ROOT/"heldout-results.json").write_text(json.dumps(report,indent=2), encoding="utf-8")
    print(json.dumps({k:{a:b for a,b in v.items() if a!="results"} for k,v in report["modes"].items()},indent=2))
