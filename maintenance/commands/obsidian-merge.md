# Merge duplicate notes
Read both complete notes and their relevant backlinks. Compare source support,
conditions and dates before choosing a canonical note; preserve unresolved
conflicts as attributed claims. A duplicate score is not permission to delete.
Draft the merged body outside the vault. Preserve human-managed sections, metadata
and source locators. Then read references/batch-operations.md and generate a
read-only native merge plan:

```@@SHELL@@
@@CALL@@"@@PYTHON@@" -X utf8 "@@CORE@@/scripts/codex_vault.py" --vault "<vault>" merge-plan "<canonical-relative-path>" "<retire-relative-path>" "<merged-body-file>"
```

Review the exact canonical content, metadata conflicts, retired redirect and
listed operation/backup paths together. Apply only the authorized plan via batch
apply. Targets are hash-checked; a stale preview must be regenerated and reviewed
according to the owner's rules. Verify redirect resolution and validate changed
notes. Reuse the receipt for status/resume or explicitly requested recovery.
Legacy merge_notes.py --apply is disabled; its read-only preparation remains
available. Source originals in raw/ remain immutable.
