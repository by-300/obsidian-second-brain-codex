# Load personal context (read-only)

Resolve the vault and read its selected manual. Load progressively:

- L0 identity: SOUL.md or About Me.md, CRITICAL_FACTS.md, CORE_VALUES.md or
  Values.md; existing PINNED.md if it belongs to the current task. These are
  filenames to search for, not permission to create them.
- L1 navigation: index.md and the last ten operation entries (today/yesterday's
  Logs files, otherwise legacy log.md). Report stale or missing navigation.
- L2 current state: Home.md/dashboard, today's note, last three daily notes,
  active boards and stored session digests. Distinguish dated status from live fact.
- L3 deep context: only for a specific question, read relevant active projects,
  source notes and recent people interactions. Do not load the whole vault by default.

Briefly summarize identity/preferences, 3-5 priorities, open threads, overdue items
and today's recorded progress, with note references. State missing context; do not
invent yesterday's conversation if it was never saved.

Pinning remains available only as a separately confirmed write. Offer an exact
PINNED.md draft if useful; do not create, refresh or clear it as part of loading.
At task completion, ask before clearing it. If identity files or index are absent,
offer a focused interview or initialization, not automatic creation.
