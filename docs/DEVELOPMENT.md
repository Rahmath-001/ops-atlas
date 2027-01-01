# Development workflow

1. Begin with the current code and tests. Put changes in the owning module rather than duplicating an existing capability.
2. Preserve the CLI interfaces, loopback routes, user-selected import boundary and data paths unless a separately documented migration is required.
3. Use isolated temporary databases and synthetic fixtures. Never read the owner's private index, real company documents or credentials in tests.
4. Run the focused tests, then `python -B -m unittest discover -s tests -v` from the checkout root. UI changes also need actual browser checks when memory allows. Browser evidence stays local and ignored.
5. Run independent evaluation modules; do not tune on the held-out cases and then call those cases independent validation. New generated runs are kept separate from archived results.
6. Check docs and Git diff before opening a PR. Stage explicit source/test/docs paths, never local indices, runtime binaries, user files, logs or screenshots. Keep model/accuracy claims bounded to observed results. Do not merge without owner approval.

## Test layout

- `test_app.py`: index and lexical retrieval
- `test_documents.py`: parsers, transaction, version and trace behavior
- `test_pdf_ingestion.py`: PDF page provenance, limits and invalid documents
- `test_rag.py`: local provider adapter, fallback and citation validation
- `test_sources.py`: registered source selection and import properties
- `test_ui.py`, `test_workspace_ui.py`: loopback assets and API workflows
- `test_repository_layout.py`: paths, launcher compatibility, protected fixture inputs and archived report isolation
- `browser_acceptance.py`: optional real Chromium end-to-end suite; separate from unit discovery
- `examples/fixtures.py`: shared generated synthetic PDFs and allowlisted example documents, checked against original content hashes

Use the installed supported Python version and pypdf pinned in the project. Browser QA is optional; do not open a new browser process when the machine has less than 1 GiB free memory. No dependency download or model launch is needed for the ordinary tests.
