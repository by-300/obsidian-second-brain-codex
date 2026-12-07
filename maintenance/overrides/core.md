---
name: obsidian-core
description: "Shared references and Python helpers for the Codex obsidian-second-brain workflows. Support skill for vault schema, local search, graph, health, initialization and optional research; use the matching task skill for user work."
---

# Shared Codex core

Read `@@CORE@@/references/codex-runtime.md` and
`@@PACKAGE@@/personal-codex.md` before operating helpers.

- `references/ai-first-rules.md` is the single canonical note-format specification.
  Read it fully before writing notes. Do not fall back to a second embedded copy.
- `references/write-rules.md` defines scoped linking and updates; `folder-map.md`
  resolves existing layouts; `freshness-policy.md` defines dated claims.
- `references/agents-md-template.md` is for explicitly approved initialization.
- `scripts/codex_vault.py` exposes local read-only search, index status and
  explicit post-write validation. It is not a Hook or a write authorization layer.
- Other Python helpers remain available. Inspect their arguments and side effects
  first; a retained script is not permission to run it.
- `integrations/obsidian-mcp-server/vault_ops.py` is a local Python dependency,
  not a configured MCP server. Provider SDKs in the environment do not connect accounts.

Shared core: `@@CORE@@`. Resolve reference and script paths here, not relative to
an arbitrary vault. If a required file or runtime is missing, report the missing
path and pause the affected action. Do not install a different platform.
