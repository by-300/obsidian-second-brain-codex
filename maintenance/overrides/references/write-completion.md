# Completing an authorized vault write
Read personal-codex.md, ai-first-rules.md and write-rules.md before writing notes.
This reference applies to vault content, not a blanket confirmation requirement
for ordinary package maintenance. The user's current authorization still governs.

## Write completion, not an automatic Hook

1. Read the canonical AI-first rules and write rules; use documented exceptions.
2. Search for duplicates, reread targets and keep the write within the request.
3. Preview/confirm decisions described in personal-codex.md. Separate new grounded
   capture from proposed expansions. Apply only approved changes.
4. Reread every changed file and run the local validator on those relative paths:

```@@SHELL@@
@@CALL@@"@@PYTHON@@" "@@CORE@@/scripts/codex_vault.py" --vault "<vault>" validate "Projects/Example.md"
```

5. Fix formatting mistakes introduced by this change, not unrelated legacy notes.
   For unresolved links, propose the needed real stub; do not invent content to
   make a test green. If validation cannot run, report that limitation explicitly.
6. Verify provenance and meaning by reading the sources; the checker tests note
   structure, not truth. Report actual files, proposals, warnings and incomplete work.

The operation-log exception covers only top-level `Logs/YYYY-MM-DD.md` with a
valid calendar date. Other Markdown in Logs, including dated work-session titles
and nested files, receives normal checks unless another documented exception
applies. Existing nonconforming logs are reported, not silently migrated. This
filename convention does not determine whether their content is authoritative.

No Hook is installed by this package. Codex can support Hooks, but this workflow
calls validation explicitly; other tools/direct edits can bypass it. Checks are
not an ACL boundary, transactional commit, backup system or truth certificate.

## Existing wiki compatibility

Validation recognizes knowledge and wiki types. Existing wiki notes may use a
valid updated date without an invented creation date, and wiki/<domain> tags.
New notes still follow the owner-approved writing format. Custom schema extensions
remain in _meta/validation-rules.json; do not bulk rewrite old notes to pass checks.

Multi-file changes and merge/rename/delete use batch-operations.md: an explicit
plan, version checks, durable receipts and conflict-aware recovery. An operation
id is not approval. Ingest preparation/finalization return read-only proposed
state; read ingest-state.md for the actual selected source and authorized writes.
