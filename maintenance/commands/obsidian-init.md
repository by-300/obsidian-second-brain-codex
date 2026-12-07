# Initialize conventions for the requested vault

Read references/knowledge-purpose.md first; derive the purpose and priority questions from available context.

1. Resolve the exact vault and requested scope: a new scaffold, or conventions
   for an existing vault. Read the selected manual and enumerate files first.
   Never bootstrap merely because the user invoked the parent skill.
2. For an existing vault, inspect Home/dashboard, templates, boards, folder names,
   frontmatter conventions and representative note bodies. Enumerate the complete
   file roster; state which bodies were sampled. Do not claim every note was read.
3. For a new scaffold, explain preset options and actual folders. All bundled
   bootstrap presets create Obsidian-style folders, not wiki-style by default.
   After the user selects the path, name and preset, run from the shared core:

```@@SHELL@@
@@CALL@@"@@PYTHON@@" scripts/bootstrap_vault.py --path "<vault>" --name "<owner>" --preset builder
```

   Do not use --force to avoid a conflict. Existing files are preserved. A
   legacy-only `_CLAUDE.md` stops bootstrap without writing: read that manual,
   show a proposed AGENTS.md migration and wait for approval. Never delete it.
4. Create or update AGENTS.md using `references/agents-md-template.md`, filled
   with observed values. Preserve existing AGENTS instructions and AGENTS.override.md;
   show a diff before replacing any manual. Unknown identity facts stay TBD.
5. Build index.md as a folder-grouped catalog with a one-line description and
   wikilink per note. Do not let its presence replace an actual existence check.
   Preview an existing index update as part of the initialization batch.
6. Follow the existing manual's log location (for example wiki/log.md). Do not migrate it during initialization. For a new vault without a convention, root log.md is a pointer/template; entries go into
   Logs/YYYY-MM-DD.md (type: log, date, tags: [log], ai-first: true). Preserve
   existing entries. For a monolithic log, inspect `scripts/migrate_log.py --help`,
   preview the migration and obtain approval before running it.
7. Create missing Bases/ files from `references/bases/`; replace named folder
   placeholders using the actual layout. Skip files that already exist. Only
   create a base when its target folder exists. Do not install Obsidian plugins.
8. Include new catalog/log/Bases files in the planned change list, apply the
   authorized batch, reread files and validate. Bootstrap alone supplies the
   scaffold/manual; this workflow completes index/log setup, so do not claim
   those artifacts exist merely because bootstrap exited successfully.
9. Report exact files. Codex loads project AGENTS instructions according to its
   normal instruction hierarchy; open this vault as a project for later tasks,
   or explicitly read its manual when operating from elsewhere. No restart,
   hook installation or global config change is silently required/performed.
