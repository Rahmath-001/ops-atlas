"""New evaluation set for imported multi-format docs; no change to historical held-out report."""
import json,tempfile,time
from pathlib import Path
from ops_atlas.retrieval import build
from ops_atlas.rag import ask
from ops_atlas.documents import import_directory
from ops_atlas.paths import BASELINE_CORPUS, LOCAL_RESULTS
from examples.fixtures import copy_demo_documents
from unittest.mock import patch
CASES=[
 ("How many visitors fit the workshop venue capacity?","workshop-operations.md","Venue capacity"),
 ("How long until workshop registration confirmations after payment?","workshop-operations.md","Registration confirmation"),
 ("Where can we reissue lost workshop tickets?","workshop-operations.md","Entry credentials"),
 ("spare filters reorder minimum stock", "inventory-thresholds.csv","CSV row ending at line 2"),
 ("packing labels approved template procedure","inventory-thresholds.csv","CSV row ending at line 3"),
 ("thermal paper rolls minimum stock","inventory-thresholds.csv","CSV row ending at line 4"),
 ("equipment cancellation voucher notice","facility-reference.json","Equipment cancellation"),
 ("visitor temporary badge return departure","facility-reference.json","Visitor access"),
 ("equipment deposits inspection signature","facility-reference.json","Equipment deposits"),
 ("borrowed projector power cable return checklist","maintenance-handbook.txt","Document"),
 ("cooling units asset tag fault description","maintenance-handbook.txt","Document"),
 ("weekly maintenance review Monday repair status","maintenance-handbook.txt","Document"),
 ("what is the exchange rate for Canadian dollars",None,None),
 ("how to transplant a rose bush",None,None),
 ("orbital mechanics transfer calculation",None,None),
 ("retirement pension tax advice",None,None),
]
def run(db):
    outcomes={}
    for mode in ("lexical","hybrid"):
        rows=[]
        for q,path,section in CASES:
            start=time.perf_counter()
            result=ask(db,q,provider="extractive",retrieval=mode)
            sources=result.get("sources",[])
            first=sources[0] if sources else {}
            actual=first.get("provenance",{}).get("path")
            actual_section=first.get("section")
            passed=(actual==path and actual_section==section) if path else result["status"]=="refused"
            rows.append(dict(question=q,expected_path=path,expected_section=section,actual_path=actual,actual_section=actual_section,status=result["status"],passed=passed,elapsed_ms=round((time.perf_counter()-start)*1000,2)))
        outcomes[mode]={"total":len(rows),"passed":sum(r["passed"] for r in rows),"unsupported_refused":sum(r["passed"] for r in rows if r["expected_path"] is None),"rows":rows}
    return {"scope":"New authored synthetic mixed-format retrieval set; no model invoked, not external validation. No tuning on these cases.","modes":outcomes}
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as temp:
        db=Path(temp)/"test.db"; build(db,BASELINE_CORPUS)
        fixture_root=Path(temp)/"input";copy_demo_documents(fixture_root)
        with patch("ops_atlas.documents.INPUT_ROOT",fixture_root):import_directory(db,fixture_root)
        results=run(db)
    LOCAL_RESULTS.mkdir(parents=True,exist_ok=True)
    (LOCAL_RESULTS/"multi-format-eval-results.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    for key,value in results["modes"].items():
        print(key,value["passed"],"/",value["total"],"unsupported refusals",value["unsupported_refused"],"/4")
        for row in value["rows"]:
            if not row["passed"]: print("FAIL",row["question"],row["actual_path"],row["actual_section"],row["status"])
