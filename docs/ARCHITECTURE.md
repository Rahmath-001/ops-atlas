# Architecture

## Dependency direction

```text
CLI / browser static UI
        |
        v
cli.py / web/server.py
        |
        +--> rag.py --> retrieval.py --> SQLite FTS5
        |       |
        |       +--> optional loopback Ollama (guarded by RAM)
        |       +--> documents.py (opt-in trace)
        |
        +--> sources.py --> documents.py --> SQLite registry, provenance & audit
                              |
                              +--> bounded TXT/MD/CSV/JSON/text PDF extraction
```

All runtime path defaults live in `ops_atlas/paths.py`. Retrieval does not import the CLI. The web layer exposes only the existing loopback routes, fixed static asset map and saved evaluation reports; moving assets does not change URLs. No database schema, clipping/limit, query-ranking rule, API boundary or local model behavior was changed in the repository restructure.

## Module ownership

| Area | Owner | Reason |
|---|---|---|
| CLI | `ops_atlas/cli.py`, `__main__.py` | Command parsing, dispatch; entrypoint only |
| Retrieval | `ops_atlas/retrieval.py` | Baseline index, FTS, evaluation of explicit baseline questions |
| RAG | `ops_atlas/rag.py` | Hybrid ranking, provider routing, validating source selection, local memory guard |
| Documents | `ops_atlas/documents.py` | File parsing, transactions, content deduplication, provenance, audit and traces |
| Sources | `ops_atlas/sources.py` | Explicit local registry, bounded validation, selected-file confirmation |
| Web | `ops_atlas/web/server.py`, `static/` | Existing API contract and presentation |
| Paths | `ops_atlas/paths.py` | Working-directory-independent, checkout-relative data locations |
| Fixtures and verification | `examples/`, `knowledge_inputs/`, `tests/`, `evaluations/` | Synthetic data, reproducible tests and immutable archived results |

The small package is deliberately dependency-light; no web framework, ORM, build step or cloud service is needed.

## Data flow

1. Ingest baseline synthetic sections or explicitly import selected local documents.
2. Parse bounded input and index passages transactionally. Store title, text, stable ID and versioned metadata.
3. Query via lexical BM25 or lexical-gated hybrid ranking. Weak evidence yields a refusal.
4. Optionally run local Ollama on retrieved evidence only; validate the exact quoted passage and source ID. Show fallback or refusal if necessary.
5. Return source cards and exact page/line provenance. Optional trace records contain metadata and query digest, not query text.
6. The Evaluation view reads known report filenames from local runs or versioned synthetic archives. It does not export or run model inference.

See [migration](MIGRATION.md) for unchanged data paths and [verification](VERIFICATION.md) for evidence and limits.
