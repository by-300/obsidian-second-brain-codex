# Versioned ingestion
Use alongside obsidian-ingest's source preservation and evidence review.

Before processing a selected local source, run the read-only:
@@CALL@@"@@PYTHON@@" -X utf8 "@@CORE@@/scripts/codex_vault.py" --vault "<vault>" ingest-prepare "<source-file>" --source-id "<stable source URL or identifier>"
Omit --source-id for a local-file URI identity. Save the returned descriptor in
the current task workspace, outside the vault. It records the original byte hash,
prior versions and actual output hashes. already_processed means unchanged,
complete outputs still exist; it does not suppress a newly requested analysis.

Acquire remote sources through available authorized tools first. Preserve original
binary bytes, OCR/transcript separately, exact URLs and locators. Text normalization
hashes are distinct from raw byte hashes. Mark incomplete extraction as partial.
Use the selected folder map and references/batch-operations.md to save actual
authorized raw/derived outputs. Do not overwrite an existing raw source.

After actual outputs exist, emit the ledger change plan:
@@CALL@@"@@PYTHON@@" -X utf8 "@@CORE@@/scripts/codex_vault.py" --vault "<vault>" ingest-finalize "<descriptor.json>" "<output-relative-path>" --completeness complete
Use partial when any source content remains unavailable; optional --extracted-text
records a separate LF-normalized text hash. Record the actual processing stage with
--stage and an unresolved problem with --failure-reason for partial processing.
Do not claim complete while a failure reason remains unresolved. The command returns a plan and does not
write. Apply it within the authorized ingestion scope. The ledger lives under
_meta/sources/ and participates in recoverable batch operations.
Finalization checks the source, ledger and outputs; guards recheck source/output
hashes before ledger application. Changed input requires a new preparation.
A complete processing record does not certify factual correctness.

For changed sources use:
@@CALL@@"@@PYTHON@@" -X utf8 "@@CORE@@/scripts/codex_vault.py" --vault "<vault>" impact "<source-relative-path-or-URL>"
The read-only output identifies references that may need review. Compare old/new
conditions and source support before proposing edits; newer sources do not
automatically win. Keep unapproved proposals in chat.

## Local file and folder coverage

Use the same native helper and selected vault. `ingest-prepare FILE --goal archive`
hashes the original and proposes a byte-for-byte destination. `--goal full` reads
the file's supported content. `--goal extract --table 2` selects a Word table;
`--goal extract --sheet "Forecast" --range B2:F7` selects addressed cells;
`--goal extract --pages 1,3-5` selects physical PDF pages. A named worksheet on
its own selects the stored cells in that worksheet. For folders use full or archive
and show the returned file rows/counts. A folder preview never saves its inputs.

The preview exposes the source SHA, request, original/derived target paths, records
with source locators, gaps and matching previous outputs. Choose `--raw-dir` and
`--derived-dir` from the requested filing scope when needed. Default paths are
proposals based on the selected vault's first raw root and project wiki when present.
A partial selection is complete only for that request. Check Word's first physical
row before calling it a header, and check the original unit label before interpreting
spreadsheet values. A formula's saved XML cache is distinct from its text, a blank
cell, zero, or a calculation performed today. Unknown dependencies and scanned
pixels stay open. A legacy record without coverage details has unknown granularity.

For a scoped descriptor saved outside the vault, `ingest-output-plan DESCRIPTOR`
emits an ordinary batch plan with the immutable original and, when there is
readable evidence, a separate source-located Markdown extraction. Inspect exact
paths/content, then use the existing batch apply/status/recovery for authorized
writes. Original-only goals have no derived output. A restricted full file can
be archived and registered partial. Use the existing ingest-finalize on those
actual output paths, matching the scope's complete or partial state. It emits a
separate guarded ledger plan. Save interpretations only under the existing personal
review rules. A changed, missing or stale output needs a new preview; keep later
edits and choose a new destination if the user wants another copy.

Content preview limits are 64 MiB per source, 3,500 evidence rows, about 210,000
serialized record characters, 500 PDF pages and 512 folder entries. Only the
bounded text representation is extracted. No cloud/OCR or workbook recalculation
is invoked. PDF uses pypdf in the native interpreter or the explicit optional
document_python selected at build time. Missing readers leave a visible gap.

An exact successful repeat verifies saved raw and derived hashes, then returns
the prior evidence path and counts. Read that named note for the actual records.
It does not parse the source again. Use --refresh when a fresh extraction is
explicitly requested. Partial goals remain eligible for retry.
