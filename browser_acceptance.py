"""Real-browser acceptance; isolated synthetic index, one headless installed Chrome process."""
import json, threading, tempfile, shutil
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect
import app, documents, rag, ui_server
ROOT=Path(__file__).resolve().parent

def main():
    if (rag.memory_available() or 0) < 1024**3:
        raise SystemExit("Skipped browser launch: free RAM below 1 GiB. Close unnecessary applications yourself, then rerun.")
    out=ROOT/"ui-evidence"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        path=Path(t); inbox=path/"synthetic_inbox";inbox.mkdir()
        (inbox/"browser-test.md").write_text("# Browser evidence\nSynthetic cobalt warehouse lockers require yellow access tags.",encoding="utf-8")
        db=path/"knowledge.db";app.build(db,ROOT/"docs.json")
        for p in documents.INPUT_ROOT.glob("*"):
            if p.is_file() and p.suffix.lower() in documents.ALLOWED:shutil.copy2(p,path/p.name)
        with patch.object(documents,"INPUT_ROOT",path), patch.object(ui_server,"INBOX",inbox),patch.object(rag.Ollama,"generate",side_effect=rag.ModelUnavailable("Synthetic model-unavailable regression condition.")):
            # Import only top-level synthetic training fixtures before acceptance; inbox imports happen via UI.
            initial=path/"initial";initial.mkdir()
            for p in path.iterdir():
                if p.is_file() and p.suffix.lower() in documents.ALLOWED:shutil.copy2(p,initial/p.name)
            documents.import_directory(db,initial)
            server=ui_server.serve(0,db)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base=f"http://127.0.0.1:{server.server_port}"
            checks=[]
            try:
                with sync_playwright() as p:
                    chrome=p.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",headless=True)
                    page=chrome.new_page(viewport={"width":1280,"height":900})
                    errors=[]
                    page.on("pageerror",lambda error:errors.append(str(error)))
                    page.goto(base)
                    expect(page.get_by_role("heading",name="Ready for your question")).to_be_visible()
                    expect(page.locator("#m-sections")).not_to_have_text("—")
                    page.screenshot(path=str(out/"v2-01-desktop.png"),full_page=True);checks.append("desktop empty state and live index metrics")
                    page.get_by_role("button",name="Password reset links expire").click();page.get_by_role("button",name="Find evidence").click()
                    expect(page.locator("#badge")).to_have_text("EVIDENCE ONLY");expect(page.locator("#sources")).to_contain_text("access-01")
                    page.screenshot(path=str(out/"v2-02-evidence.png"),full_page=True);checks.append("query returns cited evidence")
                    page.get_by_role("button",name="Inspect source").first.click()
                    expect(page.locator("#source-detail")).to_contain_text("Citation ID: access-01")
                    checks.append("query citation navigates to exact source")
                    page.locator("#corpus-filter").fill("workshop")
                    expect(page.locator("#corpus-count")).to_contain_text("matching passages")
                    page.locator("#corpus-list").get_by_role("button").first.click()
                    expect(page.locator("#source-detail")).to_contain_text("Document SHA-256")
                    expect(page.locator("#source-detail")).to_contain_text("Version")
                    page.screenshot(path=str(out/"v2-03-corpus.png"),full_page=True);checks.append("filtered corpus and imported provenance")
                    page.get_by_role("button",name="Import inbox").click()
                    expect(page.locator("#inbox-list")).to_contain_text("browser-test.md")
                    expect(page.locator("#ingest")).to_be_disabled();page.locator("#confirm-ingest").check();page.locator("#ingest").click()
                    expect(page.locator("#ingest-results")).to_contain_text("indexed")
                    page.screenshot(path=str(out/"v2-04-inbox.png"),full_page=True);checks.append("reviewed fixed-folder ingestion")
                    page.get_by_role("button",name="Ask & evidence").click()
                    page.locator("#question").fill("cobalt warehouse lockers")
                    page.locator("#save-session").check();page.locator("#save-trace").check()
                    page.get_by_role("button",name="Find evidence").click()
                    expect(page.locator("#sources")).to_contain_text("synthetic_inbox/browser-test.md")
                    checks.append("new synthetic imported document immediately searchable")
                    page.get_by_role("button",name="History & privacy").click()
                    expect(page.locator("#history-list")).to_contain_text("cobalt warehouse lockers")
                    expect(page.locator("#trace-list")).to_contain_text("EVIDENCE ONLY")
                    expect(page.locator("#trace-list")).not_to_contain_text("cobalt warehouse lockers")
                    page.screenshot(path=str(out/"v2-05-history.png"),full_page=True);checks.append("opt-in session history and non-content traces")
                    page.get_by_role("button",name="Clear session").click()
                    expect(page.locator("#history-list")).to_contain_text("No remembered questions")
                    page.once("dialog",lambda d:d.accept())
                    page.get_by_role("button",name="Clear all traces").click()
                    expect(page.locator("#trace-list")).to_contain_text("No saved traces")
                    checks.append("session and trace clear independent")
                    page.get_by_role("button",name="Evaluation").click()
                    expect(page.locator("#eval-summary")).to_contain_text("heldout")
                    expect(page.locator("#model-readiness")).to_contain_text("Memory guard")
                    expect(page.locator("#eval-cases")).to_contain_text("FAIL")
                    page.screenshot(path=str(out/"v2-06-evaluation.png"),full_page=True);checks.append("saved benchmark failures and live model readiness")
                    page.get_by_role("button",name="Ask & evidence").click()
                    page.get_by_role("button",name="Quantum entanglement physics").click();page.get_by_role("button",name="Find evidence").click()
                    expect(page.locator("#badge")).to_have_text("INSUFFICIENT EVIDENCE")
                    expect(page.locator("#sources-title")).to_have_text("No source evidence")
                    checks.append("unsupported refusal")
                    page.locator("#question").fill("password reset links expire")
                    page.locator("#provider").select_option("ollama")
                    page.get_by_role("button",name="Find evidence").click()
                    expect(page.locator("#badge")).to_have_text("MODEL UNAVAILABLE")
                    checks.append("simulated local model failure disclosed")
                    page.locator("#provider").select_option("extractive")
                    page.locator("#question").fill("<img src=x onerror=window.injected=1> password reset links")
                    page.get_by_role("button",name="Find evidence").click()
                    expect(page.get_by_role("button",name="Find evidence")).to_be_enabled()
                    assert page.evaluate("!window.injected");checks.append("XSS payload not executed")
                    page.locator("#question").fill("x"*501);assert len(page.locator("#question").input_value())==500
                    checks.append("textarea character limit")
                    page.close() # reduce RAM before mobile page
                    mobile=chrome.new_page(viewport={"width":360,"height":800},device_scale_factor=1,is_mobile=True,has_touch=True)
                    mobile.on("pageerror",lambda error:errors.append(str(error)))
                    mobile.goto(base)
                    mobile.get_by_role("button",name="Password reset links expire").click();mobile.get_by_role("button",name="Find evidence").click()
                    expect(mobile.locator("#badge")).to_have_text("EVIDENCE ONLY")
                    assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                    mobile.screenshot(path=str(out/"v2-07-mobile.png"),full_page=True)
                    for name in ("Corpus","Import inbox","Evaluation","History & privacy"):
                        mobile.get_by_role("button",name=name,exact=True).click()
                        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                    checks.append("360px mobile all five workspaces no horizontal overflow")
                    assert not errors,errors;checks.append("no browser JS exceptions")
                    chrome.close()
            finally:
                server.shutdown();server.server_close();thread.join(timeout=3)
    report={"passed":len(checks),"checks":checks,"scope":"Headless installed Chrome, isolated synthetic database, loopback. Model-failure response mocked; no physical mobile, assistive technology or live generation verification."}
    (out/"browser-results-v2.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
