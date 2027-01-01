# Ops Atlas

Local-first document intelligence for evidence retrieval and learning. A lightweight Python application with SQLite FTS5, a responsive browser workspace, explicit import review, and optional local Ollama. All bundled example documents are synthetic. No hosted inference API, credential, company document, live index or model binary is distributed.

## Quick start

Run from a fresh source checkout on Windows with Python 3.13 and SQLite FTS5:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m ops_atlas ingest
.\.venv\Scripts\python.exe -m ops_atlas import-docs
.\.venv\Scripts\python.exe -m ops_atlas.web.server
```

Open http://127.0.0.1:8765/ on the same device. Stop the server with Ctrl+C. Extractive retrieval requires no model or internet. Dependency installation may require internet. Existing users can still run `python app.py` and `python ui_server.py`. **If your checkout already contains private data, read [migration and local storage](docs/MIGRATION.md) before running commands.**

Try:

```powershell
python -m ops_atlas ask "workshop venue capacity" --provider extractive
python -m ops_atlas ask "quantum entanglement" --provider extractive
python -m ops_atlas stats
```

## Capabilities

- BM25 keyword search and lexical-gated character-similarity hybrid retrieval with exact citations and weak-evidence refusal.
- Optional local Ollama structured evidence selection. Exact attribution validation is not a guarantee of semantic correctness.
- TXT, Markdown, CSV, JSON and text PDFs. Explicit local registration, per-file validation and selected batch import. Scans, Office documents and media are not supported.
- Atomic versioned indexing, duplicate detection within a source, source/page or line provenance, opt-in metadata-only traces, and index removal without deleting originals.
- Five responsive workspaces: ask/evidence, corpus, import, evaluation and history/privacy.

## Repository structure

```text
ops-atlas/
  ops_atlas/                 application package
    cli.py                   command routing
    paths.py                 checkout-relative settings and paths
    retrieval.py             SQLite FTS5 index and retrieval
    rag.py                   hybrid ranking and local model adapter
    documents.py             bounded ingestion, provenance and trace schema
    sources.py               explicit folder registration and reviewed import
    web/
      server.py              loopback HTTP API
      static/                HTML, CSS, JavaScript
  examples/                  synthetic baseline corpus and shared fixtures
  knowledge_inputs/          four synthetic input samples + local inbox
  evaluations/
    cases/                   baseline and held-out prompts
    results/                 archived, versioned synthetic reports
    runs/                    generated locally, ignored by Git
    evaluate_*.py            independent evaluation entrypoints
  tests/                     regression suites and browser QA
  scripts/                   optional local Ollama launch script
  docs/                      architecture, migration, verification
  app.py                     compatibility CLI launcher
  ui_server.py               compatibility web launcher
  Start-Ollama.ps1           compatibility runtime launcher
  requirements.txt           application dependency
  requirements-browser.txt   optional browser QA dependency
```

Read [architecture](docs/ARCHITECTURE.md), [local data and migration](docs/MIGRATION.md), [development workflow](docs/DEVELOPMENT.md), and [verification](docs/VERIFICATION.md). The application is run from the source checkout, not installed as a wheel into site-packages.

## Local ingestion

Use a specific folder inside your own user profile, not the whole Desktop/Documents or a system folder:

```powershell
python -m ops_atlas register-source "C:/Users/YourName/Documents/ChosenFolder" --label "Project notes"
```

Open **Import inbox > Registered local folders > Load registered folders > select folder > Validate eligible files locally**. Candidates are parsed locally; file name, chunk count and sanitized validation reason are shown. Review the candidates, check only appropriate ready files, confirm and index. Defaults are unchecked. The registered-folder preview is limited to 80 files, 2 MiB total, 256 KiB per file, 500 entries and four nested levels; text PDF maximum is 12 pages/48,000 extracted characters. Select up to 400 chunks per import. For oversized folders choose smaller subfolders. Sensitive-looking names, links, hidden/system files and unsupported formats are excluded, but this heuristic cannot detect all secrets.

CLI equivalents:

```powershell
python -m ops_atlas list-sources
python -m ops_atlas preview-source SOURCE_ID
python -m ops_atlas import-source SOURCE_ID --snapshot SNAPSHOT --file FILE_ID --confirm
python -m ops_atlas remove-source SOURCE_ID --confirm
```

Repeat `--file` for multiple reviewed IDs. Removal deletes the indexed source and config, not originals; it is not secure erasure.

## Optional local model

Obtain Windows portable Ollama from its [official releases](https://github.com/ollama/ollama/releases), verify the published checksum, and extract it under `runtime/ollama/` so `ollama.exe` is there. No binary or model is included. Use `scripts/Start-Ollama.ps1` in PowerShell when at least 2 GiB RAM is available and port 11434 is free (the original root launcher also works). It configures loopback and no-cloud for that process only. Do not weaken system protections. In a separate terminal use the portable executable to pull a supported local model such as [qwen2.5:0.5b](https://ollama.com/library/qwen2.5) into the configured project model directory. Then:

```powershell
python -m ops_atlas ask "workshop venue capacity" --provider ollama
```

The UI explicitly labels extractive fallback and model-unavailable states. No automatic download, remote model route or proxy.

## Tests and evaluation

```powershell
python -B -m unittest discover -s tests -v
python -B -m evaluations.evaluate_heldout
python -B -m evaluations.evaluate_multi_format
python -B -m evaluations.evaluate_pdf_comparison
```

All evaluation runners use isolated synthetic data, keep archived reports intact, and write to ignored `evaluations/runs/`. The browser Evaluation view prefers local generated reports when available, otherwise the archived ones. The PDF comparison accepts `--include-model` only as explicit opt-in and only if readiness passes. Optional browser smoke: install `requirements-browser.txt`, verify sufficient available RAM, then run `python -B -m tests.browser_acceptance`. Existing screenshots and live private indices are never test inputs.

## Safety and limits

Single-user, localhost-only prototype, not a hardened production service. SQLite is not encrypted; indexed copies may remain after originals disappear. Do not upload the index, runtime, registered source mapping, private documents or screenshots. Pattern-based sensitive-name filtering is not content DLP. Exact citation validation and prompt-injection heuristics are not correctness or security guarantees. Use only documents you are authorized to process, keep the app on a trusted local account and browser, review file selections, and avoid concurrent changes while importing. Text PDF extraction is not OCR or precise layout reconstruction. No guarantee of external retrieval accuracy.

See [verification](docs/VERIFICATION.md) for measured results and limitations, including the retained synthetic held-out failure.


Educational inspiration: https://github.com/jamwithai/production-agentic-rag-course. This project is independently implemented with AI assistance, not a copy of the course or evidence of unaided authorship. Source documents are not sent to a remote model by the application.
