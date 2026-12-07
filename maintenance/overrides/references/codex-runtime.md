# Codex runtime

Use the vault explicitly selected by the user. The project-local launcher is `@@PACKAGE@@/bin/kb`. Its default vault was set during setup. Supply `--vault "<path>"` before the subcommand to select another one. Read the chosen vault's AGENTS.md and applicable directory instructions.

```sh
@@CALL@@"@@PYTHON@@" -X utf8 -B "@@CORE@@/scripts/codex_vault.py" --vault "<vault>" lookup "<question>"
```

The local Python CLI provides lexical search, scoped reads, revision-bound citations and explicit write plans. `doctor` reports interpreter, package and vault status. `doctor --media` also checks optional media tools. Core queries require no research-provider account. The current Codex service processes the excerpts supplied to the conversation.

| Task | Reference |
| --- | --- |
| Find evidence and explain | retrieval-workflow.md and source-citation.md |
| Change notes | write-completion.md and batch-operations.md |
| Import supplied documents | ingest-state.md |
| Evaluate a question set | retrieval-evaluation.md |
| External research or an index | optional-backends.md |
| Modify the distribution | @@PACKAGE@@/maintenance/MAINTENANCE.md |

Run scripts with the configured interpreter and an explicit vault. Inspect optional helpers before use. Only the parent is needed for discovery. The parent resolves its 46 workflow files by name. The package registers no provider, global launcher or background schedule.
