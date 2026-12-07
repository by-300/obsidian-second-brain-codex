# Find and explain knowledge
Read references/retrieval-workflow.md and follow its read-only route: keep the
requested scope, navigate, read original evidence, resolve a material gap within
the shared two-follow-up limit, and answer with useful citations and limits.

```@@SHELL@@
@@CALL@@"@@PYTHON@@" -X utf8 -B "@@CORE@@/scripts/codex_vault.py" --vault "<vault>" lookup "<original question>" --limit 10
```

For a question asking how a rule works, its conditions, a formula or an
exception, add `--clauses` to that first lookup. Inspect the returned passages
and their separately located headings/table headers, then use `cite` on the
selected lines and revision. If evidence is partial, read the relevant original.
A location-only request uses ordinary lookup.

Use direct reads for known paths and the workflow's exact-title policy for a
requested note. Use FAQ routes only when they match the question. Select the relevant source links and conditional references.
Keep source revisions during reading; use references/source-citation.md for
exact line links. Searching never authorizes editing notes, logs or indexes.

For a past batch or a follow-up about its execution, use the original question
with `--history report` or `--history execution`. Supply only the date, edition
and site established by the question or earlier turn. For a pronoun pass the
previously established batch(es) using `--prior-batch`. Follow the dated-source
instructions in retrieval-workflow.md before composing the answer.
