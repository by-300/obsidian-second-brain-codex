# Explicit plans and recoverable writes
Read before multi-file changes, merge/rename/delete, ingestion finalization or
recovery. Faithful single-note capture may still use an existing atomic helper.

Authorization comes from the conversation and owner policy. A plan/hash/CLI flag
is not an approval certificate. Reuse existing authorization; do not repeat
per-bullet confirmations for clearly requested faithful capture. When a concrete
preview is required, show note diffs and auxiliary paths together before apply.
Pending interpretations stay in chat.

1. Stage a changes JSON list outside the vault. Each item has path and exactly
   one of content (UTF-8 text), source_file (original bytes), or delete: true.
   Optional expected_sha256 preserves a previously reviewed target version.
   New files use unique meaningful paths; a same-name file is not permission to
   overwrite. Existing raw sources are immutable: create a new source version.
2. Run the read-only planner; save its returned JSON using current file tools:
   @@CALL@@"@@PYTHON@@" -X utf8 "@@CORE@@/scripts/codex_vault.py" --vault "<vault>" batch plan "<changes.json>"
   The plan contains before/after hashes, exact payload and auxiliary paths.
   It describes _meta/operations/<id>/ receipt/backup files and the shared lock.
   Include these effects in the requested/approved batch scope.
3. Run `batch preview "<plan.json>"` to show the text diffs and auxiliary paths.
   If only selected items were approved, create and preview a new plan containing
   just those items. After applicable authorization, run:
   @@CALL@@"@@PYTHON@@" -X utf8 "@@CORE@@/scripts/codex_vault.py" --vault "<vault>" batch apply "<plan.json>"
   Re-read changed files, validate their relative paths, and verify source support.
4. On a failure inspect batch status "<plan.json>". The receipt distinguishes
   complete, remaining and in-flight files. Reapplying the unchanged plan resumes
   safely if targets still match before/after hashes. Later edits stop replay.
5. For an explicitly requested recovery, preview the affected files and use
   batch rollback "<plan.json>". Recovery preflights the whole batch and refuses
   to overwrite later edits. It restores/deletes only this batch's targets.
   Receipt/backups remain as operation history; it does not delete empty folders.

The lock coordinates cooperating batch helpers and is released by the OS when
the process exits. Other editors can bypass it; hashes are rechecked immediately
before writes, but this is not a cross-file atomic transaction or an OS boundary.
Do not initialize Git, reset a repository, change sync, or delete unrelated files.

Plans reject Unicode-equivalent and case-equivalent target paths, plus aliases
of an existing physical file, before execution. This does not rename notes or
normalize their source bytes. New POSIX plans bind before/after permission modes:
existing modes survive updates and deletion recovery; new files remain private
(0600). Later permission changes stop apply/recovery just like content changes.
Legacy version-1 plans remain readable; plans without mode snapshots cannot
restore an unknown historical mode after deletion. ACLs and extended attributes
are not captured by this mode-only contract.
