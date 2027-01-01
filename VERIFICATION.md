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
