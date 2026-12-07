# Read an exact source passage

`cite` connects a previously found source to complete source lines and a usable
local citation. It is optional for accurate manual reading; it is not a semantic
grader, a new retrieval engine or authority to collect business data.

1. Find the relevant source through the selected vault's existing lookup or a
   known path. Read enough to choose the actual supporting passage.
2. Use its actual byte `revision`, not an old registry bookmark's hash. A
   navigation-only result may supply `source_revision`; read it before claiming
   support. Choose real inclusive start/end lines. Do not guess lines or versions.
3. Run the read-only command and inspect `content` and both separate context
   fragments. Retain negation, date, object and conditions in the answer. The
   helper checks textual correspondence, never whether a claim is true.

```@@SHELL@@
@@CALL@@"@@PYTHON@@" -X utf8 "@@CORE@@/scripts/codex_vault.py" --vault "<vault>" cite "<relative-note.md>" --start-line 12 --end-line 18 --revision "<sha256-from-lookup-or-read>"
```

The result contains exact `content`, inclusive `line_start/line_end`, normalized
Unicode-character `offset/end_offset`, original-byte revision, and a local
`citation.markdown` link pointing to the starting line. Its target is absolute;
it is a navigation link, not a permanently frozen file version. Changes after
the read can move the text, so reuse the revision for further checks.

File text is decoded as UTF-8 with optional BOM; CRLF/CR normalize to LF, matching
`read` and lookup locators. The final newline does not create an extra empty line.
Unicode separators such as U+2028 remain part of their LF-delimited paragraph.
Selected lines are never silently clipped: beyond 20,000 characters the operation
fails and requires a smaller range. Empty/whitespace-only passages are rejected.
Only a file within the selected vault (including its configured legacy path
mapping) is read; the source bound is 16,000,000 bytes. It does not open external
registry files, binary attachments, spreadsheets or web sources for you.

`--context-lines` defaults to 2 and accepts 0..5 lines on each side. Each side is
capped at 2,000 characters; any clipping sets that side's `truncated` and overall
`context_limited`. `whole_file_included=false` means the surrounding document was
not fully returned even if those small context windows were not clipped. Read
more with the same revision when qualifications extend beyond the returned text.
Do not merge context and selected content into a fabricated contiguous quote.

Handle failures according to what actually happened:

| Code | Meaning and next step |
|---|---|
| `REVISION_REQUIRED` | Obtain a real lookup/read byte revision; do not ask the owner to calculate a hash |
| `REVISION_CHANGED` | Reread the new file and reconsider the passage; no quote or citation is returned |
| `SOURCE_MISSING` / `SOURCE_UNREADABLE` | This path could not be read; say which source is unavailable, not that the whole vault lacks evidence |
| `INVALID_SOURCE_PATH` / `NOT_A_FILE` | Correct the selected path or mapping without expanding to arbitrary external files |
| `INVALID_LINE_RANGE` / `LINE_RANGE_OUT_OF_BOUNDS` | Recheck actual line numbers; do not silently clamp or cite another passage |
| `EMPTY_PASSAGE` | The selection has no non-whitespace text; choose real evidence |
| `PASSAGE_TOO_LARGE` / `SOURCE_TOO_LARGE` / `UNSUPPORTED_ENCODING` | Use a smaller passage or the appropriate source reader; preserve the stated limit |
| `INVALID_CONTEXT` | Use a context size of 0..5, then read more separately if needed |

Successful output still has `claim_support_verified=false`,
`current_applicability_verified=false`, and `source_registry_checked=false`.
It does not replace lookup's source/processing warnings, source-role review,
the missing-information policy, or an explicit current business-data request.
Show relevant source links and only material limits to the owner; do not display
hashes, tool codes or require forms for an ordinary knowledge question.
