# Verification and engineering decisions

## Architecture
Local browser -> bounded HTTP JSON -> SQLite FTS5 -> lexical evidence gate -> optional RRF re-rank -> optional local Ollama quote selection -> exact citation validation -> evidence or refusal. Source registration stores local mappings and the explicit selected import reads/validates only bounded files from registered folders. Source IDs are distinct; reindex updates versions atomically. No model tools or arbitrary remote destinations are exposed.

## Issues found and resolved
| Issue | Change | Verification |
|---|---|---|
| Unsupported questions could yield irrelevant results | Conservative lexical overlap gate and explicit refusal, no fabricated answer | Synthetic unsupported cases |
| Model unavailable or slow GPU startup | Explicit unavailable state, extractive fallback, memory guard, bounded CPU default | Fake adapter tests; one real local grounded answer, limited hardware comparison |
| Exact quotes or IDs could be fabricated | Structured response validation against actual whole retrieved sentences | Fake negative cases |
| Duplicate or updated files produced stale evidence | Versioned transactional index, source-specific deduplication, stale chunk replacement | Revision/dedup tests |
| PDF citations would incorrectly imply text lines | Real page-specific provenance; no line claim; reject malformed/encrypted/blank/scanned/oversize | Synthetic multi-page PDF tests |
| Whole folder import failed when a candidate was invalid | Per-file preflight with sanitized rejection reasons; explicit individual default-unchecked selections and chunk-bounded batches | Mixed invalid PDF/JSON, selected subset and tampered ID tests |
| File changed between review and import | Content-bound snapshot validation; stale selection rejected even with unchanged size/timestamp | Synthetic stale-content test |
| Browser could otherwise read arbitrary paths | Explicit CLI folder registration, loopback only, registered IDs, bounded preview, strict same-origin POST, no arbitrary browser path | HTTP synthetic tests |
| Private traces and documents could become accidental publication | Trace opt-in, SHA-256 query digest (not anonymity), source removal without originals, public snapshot excludes real data and runtime | Release allowlist |

## Historical measured evidence
Previous isolated Windows run: 54 automated tests passed after selected-folder validation. Initial 8/8 retrieval cases; initial held-out 15/16; fresh mixed-format synthetic retrieval 16/16 lexical and hybrid (each 4/4 unsupported refused); independent PDF extractive 4/4, mean 2.85 ms observed for four tiny cases. These are synthetic test results, not general accuracy/latency benchmarks. A single successful local qwen2.5:0.5b RAG query produced a correct grounded quote for workshop venue capacity, 5.57 s; no broad generative accuracy claim. Model-specific PDF comparison not run; optional when local resources permit. Browser acceptance previously covered a synthetic UI at desktop/mobile emulation, not physical device or screen-reader certification. Known retrieval false-refusal remains possible; multilingual and semantic/contradiction correctness require additional research.

## Release scope
Public source snapshot contains four invented fixture documents and synthetic evaluation reports; no real company documents or imported indexes. No paid API or account required for extractive use. See README for responsibility, supported formats, privacy and limitations.

Clean public candidate verification: initial clean-clone tests exposed four UI failures because legacy tests read the default local index. Fixed test_ui.py to create a temporary synthetic database and explicitly simulate unavailable model without calling a real local model. All 54 tests then passed in 6.568 seconds on Windows. Release staged-file scan found no matching personal paths, known account names, Gmail addresses or common token prefixes; this is a targeted check, not a formal secret audit. No existing repository history was included.

## Workspace refresh (2027-01-01)

The UI now uses a lighter document-reading surface, compact metrics, a dark atlas-style workspace navigation, inline SVG icons, responsive five-item mobile navigation, and a question-first mobile layout. Other workspaces no longer repeat the ask-page hero or metrics. Evidence status remains explicit; ranking diagnostics are collapsed by default but retained. The corpus detail focuses the selected citation, shows PDF page numbers rather than non-existent line numbers, and the Quality view includes the saved PDF report. Workspace selection is represented in the URL fragment; user questions, private source IDs and filters are not stored in it. Browser Back/Forward and direct fragment navigation are supported by UI logic. Registered-folder preview responses are ignored when superseded. No cloud model, external fonts, third-party UI dependencies or new service were added; existing import policies and local-only server boundaries remain.

Verification:
- All 54 original and updated synthetic unit/HTTP tests passed again (12.263s); JavaScript syntax and diff checks passed.
- Installed Windows Chrome manually verified the actual isolated loopback app: initial empty state and 16 sections / four imported synthetic files, real extractive query returning 45 visitors plus waitlist (16 ms observed once), 390px mobile query, 320px layout review, 1440px desktop result, exact source inspector and its three matching corpus passages, and saved evaluation summaries including 4/4 PDF cases. Metrics were moved below the mobile task after visual review. Screenshots show these exact app pages and synthetic fixtures only; they are kept outside Git.
- The expanded Playwright script covers browser history, ranking disclosure, selected-folder preflight/confirmation, PDF page labels and 320px width, in addition to the original checks. It is not yet a passed browser suite: the laptop had less than 1 GiB free RAM and the alternate test environment lacked a working Chromium executable. No high-memory model load or new headless Chrome process was attempted on the laptop. Manual Chrome checks above are separate evidence. Existing browser extensions emitted blocked-image/extension warnings; do not claim a clean console. The evidence screenshots may show a local writing-extension badge in the question field; it is not part of this application.
- No physical mobile, assistive-technology audit, new local-model inference or external accuracy benchmark performed in this refresh. Use trusted synthetic/reviewed local data only; local browser extensions have their own permissions, outside application control. This is not a production security audit.

## Repository structure refactor (2027-01-01)

- Based on the exact previous public main commit `fb3561ce6832a0dc6624ab9d160c6140e9d38ee3` in a separate clean source checkout.
- Relocated existing code into packages and split CLI routing from retrieval. Retained legacy launchers and existing runtime data paths; no retrieval ranking, database schema or HTTP URLs changed. Details: [architecture](ARCHITECTURE.md), [migration](MIGRATION.md).
- 60/60 unit/HTTP tests passed in 8.836 s on Windows Python 3.13.17, SQLite 3.50.4, pypdf 6.21.2. Six new checks cover path anchoring, entrypoints, exact fixture allowlist, changed fixtures and evaluation archive isolation. JavaScript syntax and Python AST syntax passed.
- Fresh synthetic reruns: held-out 15/16 each for lexical/hybrid (4/4 unsupported refused), mixed formats 16/16 each (4/4 unsupported refused), PDF extractive 4/4, observed mean 3.57 ms across four cases. No model requested, no broad accuracy or throughput claim.
- Legacy compatibility proof: created an isolated synthetic index using the exact preceding commit, with 17 indexed sections, five imported files, 12 imported chunks, five legacy sections, one registered source and one trace. The restructured CLI returned identical query, stats, source registration, document and audit records. The database SHA-256 was unchanged after read-only calls. Intentional baseline rebuild then preserved source ID, imported records and trace. No private or real owner database accessed. This is a migration regression, not a blanket guarantee for all databases.
- Evaluation runner isolation: held-out uses a temporary index, mixed format and browser acceptance use exact bundled fixture hashes and no arbitrary inbox files; refresh reads ignored local runs or archived synthetic reports. The four saved report files retain their original contents.
- No browser rerun or new inference required for this path-only change; prior browser evidence remains historical, and moved static assets are verified by the HTTP suite. No production deployment or merge.

- Fresh checkout default startup using already-installed pinned pypdf: baseline 5, four imported files / 11 chunks, 16 total indexed sections; cited 45-visitor excerpt and baseline 8/8. Started actual module server on an ephemeral loopback port with the default database; page, CSS, JS, overview and evaluation all HTTP 200, correct content types, 16 indexed sections, all four reports. Process stopped. Runtime PS1 parsed successfully (no model started). Fresh venv dependency download not repeated because required version already installed.
