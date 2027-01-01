"""Checkout-relative application paths. No working-directory-dependent defaults.

The runtime data paths are deliberately unchanged from the original layout.
This project is run from a source checkout; it does not install data into
site-packages.
"""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = PROJECT_ROOT / "knowledge.db"
INPUT_ROOT = PROJECT_ROOT / "knowledge_inputs"
RUNTIME_ROOT = PROJECT_ROOT / "runtime"
WEB_STATIC = Path(__file__).resolve().parent / "web" / "static"
BASELINE_CORPUS = PROJECT_ROOT / "examples" / "baseline-corpus.json"
EVAL_ROOT = PROJECT_ROOT / "evaluations"
BASELINE_CASES = EVAL_ROOT / "cases" / "baseline.json"
HELDOUT_CASES = EVAL_ROOT / "cases" / "heldout.json"
SAVED_RESULTS = EVAL_ROOT / "results"
LOCAL_RESULTS = EVAL_ROOT / "runs"
BROWSER_EVIDENCE = PROJECT_ROOT / "ui-evidence"
