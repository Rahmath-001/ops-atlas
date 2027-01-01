# Ops Atlas

Local-first document intelligence for learning and evidence retrieval. A small Python application with SQLite FTS5, a browser workspace, explicit import review and optional local Ollama. All bundled examples are synthetic. No hosted inference API, credentials, company data, live indexes or model binaries are included.

## Quick start (Windows, Python 3.13)

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe app.py ingest
    .\.venv\Scripts\python.exe app.py import-docs
    .\.venv\Scripts\python.exe ui_server.py

Open http://127.0.0.1:8765/ on the same computer. Stop with Ctrl+C. Extractive retrieval needs no model or internet. The PDF dependency is pypdf. Use Windows Python with SQLite FTS5 support. Browser QA is optional and requires the Playwright package and an installed compatible browser. Setup dependencies may require internet.

## What it does
- Keyword BM25 and lexical-gated character-similarity hybrid retrieval with exact source citations and refusal when evidence is weak.
- Optional local Ollama structured evidence selection; exact quote and source ID validation, not a guarantee of semantic correctness.
- TXT, Markdown, CSV, JSON and text PDF. Explicitly register a single local folder, review per-file parse results and select only approved files. Scanned PDFs, Office documents and media are not supported.
- Atomic versioned indexing, duplicate detection within a source, source/page or line provenance, metadata-only query traces (opt-in), and index removal without deleting original files.
- Browser overview, query/evidence, corpus, import, evaluation and privacy workspaces.

## Local ingestion
Use a specific subfolder inside your own user profile, not entire Desktop/Documents or system folders:

    python app.py register-source "C:/Users/YourName/Documents/ChosenFolder" --label "Project notes"

Open Import inbox > Registered local folders > Load registered folders > select folder > Validate eligible files locally. Each candidate is parsed locally; only names, chunk count and sanitized validation reasons are shown. Check only appropriate ready files, confirm and index. Defaults are unchecked. Limit per preview: 80 candidate files, 2 MiB total, 256 KiB per file, 500 scanned entries and four directory levels. PDF max 12 pages and 48,000 extracted characters. Select at most 400 chunks per import. For oversized folders, choose smaller subfolders. Sensitive-looking names, hidden files, system entries, linked paths and unsupported formats are excluded; this is heuristic, not guaranteed detection. Original files are unchanged. CLI alternative: preview-source SOURCE_ID; import-source SOURCE_ID --snapshot SNAPSHOT --file FILE_ID --confirm (repeat --file for each selected file). remove-source SOURCE_ID --confirm removes the index/config, not originals; this is not secure erasure.

## Optional model
Obtain Windows portable Ollama only from its official release: https://github.com/ollama/ollama/releases and verify its published checksum. Extract to runtime/ollama so ollama.exe is there. No binary/model is distributed here. Run Start-Ollama.ps1 from a local PowerShell when at least 2 GiB available RAM and port 11434 is free; it sets loopback-only and no-cloud for that process. Do not weaken system security settings. In a separate terminal use the portable executable to pull a local supported model such as qwen2.5:0.5b from https://ollama.com/library/qwen2.5; use the configured project model directory from the launch script. Test:

    python app.py ask "workshop venue capacity" --provider extractive
    python app.py ask "workshop venue capacity" --provider ollama

Model unavailable is clearly distinguished from a generated answer. No automatic download, cloud route or proxy in the application.

## Tests
    python -B -m unittest test_app test_rag test_documents test_pdf_ingestion test_ui test_workspace_ui test_sources -v
    python -B evaluate_multi_format.py
    python -B evaluate_pdf_comparison.py

Optional real local comparison: python -B evaluate_pdf_comparison.py --include-model (only when readiness passes). See VERIFICATION.md for measured results, limitations and engineering decisions.

## Security / limitations
Single-user, localhost-only learning prototype, not a hardened production service. The SQLite database is not encrypted; imported documents are copied into the index. Do not upload the index, runtime, source mappings, private documents or screenshots. Model prompt-injection detection and exact citation checking reduce errors but do not guarantee correctness. No multi-user access control or hostile-filesystem protection. Pattern-based sensitive names cannot detect secrets in ordinary files. Use only files you are authorized to process, review every file, and avoid simultaneous file changes. PDF extraction is not OCR or reliable layout reconstruction. Source files are never sent to a remote model.

Educational inspiration: https://github.com/jamwithai/production-agentic-rag-course. This project is independently implemented with AI assistance; it is not a copy of the course or evidence of unaided authorship.
