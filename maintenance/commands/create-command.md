# Add a native Codex workflow

This is package maintenance, not a vault-writing workflow. Read
`@@PACKAGE@@/maintenance/MAINTENANCE.md` and UPSTREAM.json. Work on the reviewed
upstream source and native adapter, never create commands inside the personal vault.

Ask one question at a time, using a permitted Codex question tool or normal chat.
Wait for each answer. A complete seed can fast-path to one concrete spec for
confirmation; do not invent unspecified external writes or provider choices.

Resolve these fields, skipping facts already supplied:

1. Intent/problem.
2. Lowercase kebab-case name; validate `^[a-z][a-z0-9-]*$` and check for collisions
   in both source commands and installed skill names.
3. Category: vault, thinking, research or meta.
4. Natural-language triggers, including the owner's language; check overlaps.
5. Three to five behavioral steps and the expected output.
6. Read-only vs vault writes; specify preview/confirmation and validation boundaries.
7. External services, data leaving the vault and cost; no provider is required
   merely to run a new Codex workflow.

Show the completed spec and obtain approval before creating files. Source format:

```text
---
description: One-line purpose and when to use this workflow
category: vault
triggers_en: ["example trigger"]
triggers_zh: ["示例触发语"]
---

Follow this Codex workflow for the requested task.
1. Resolve the vault and read its selected Codex manual.
2. Execute the requested steps using available tools.
3. Apply canonical AI-first/write rules and validate if writing notes.
4. Report actual results, proposals and unavailable capabilities.
```

Write NEW `commands/<name>.md` in the source. For native-only body changes to an
upstream command, use this adapter's `maintenance/commands/<name>.md`. Do not edit
this workflow recursively. Rebuild using maintenance/build_codex.py into a new
candidate path, with the actual install root for generated references.

Validate metadata, roster, links and affected behavior before installing. Do not
run any other platform's installer, rely on symlinks, or overwrite user runtime
configuration. Show the new source path, tested candidate and installed result
separately; a written source file is not yet an installed skill.
