# Source research with the current session
Use for research, research-deep, youtube, podcast, x-read, x-pulse and notebooklm.

Use the current Codex session's available search/fetch/transcript tools. Read
references/retrieval-workflow.md for a vault baseline when the user's question
depends on prior knowledge. Define the question, scope and desired output before
acquisition. Compare actual sources; identify gaps instead of manufacturing
research completeness. Separate source claims from synthesis and uncertainty.

Mode details:
- research: answer a bounded question with relevant primary sources.
- research-deep: establish a vault baseline, list gaps, gather external evidence,
  reconcile conditions and produce a cited synthesis in chat.
- youtube: distinguish metadata, supplied/retrieved transcript and actually
  inspected frames; include timestamps and unavailable segments.
- podcast: identify episode, speakers, transcript provider and timestamp coverage.
- x-read: read the specified post and accessible context; quote precisely and
  distinguish author text, replies and interpretation.
- x-pulse: describe the sampled period/accounts/queries and coverage limits;
  popularity is not independent evidence.
- notebooklm: this package's optional implementation is Gemini File Search,
  not proof of access to the consumer NotebookLM UI. Use current-session source
  research unless that specific backend and upload scope are explicitly selected.

Return the answer in chat by default. A later save request routes to obsidian-save
or obsidian-ingest; preserve source locators and raw material. New interpretations
follow the owner's confirmation rules. Unselected provider APIs and auto-saving
recipes are not executed.

When a particular provider is requested, read optional-backends.md and inspect
that script's actual --help before running it. Use a supported no-save mode.
Legacy research/lib/vault.py autosave/log/daily helpers now fail explicitly;
use native batches with actual folder-map paths for durable writes.
