# Retrieval and answer evaluation
Use native_eval.py with a JSONL question set and explicitly selected vault scope.
Use --mode lookup for the ordinary FAQ/canonical entry, --mode search for lexical
search alone (the compatible CLI default). Record --ranking and --faq-mode when
selected; FAQ policy applies only to lookup. No automatic intent classifier runs.
Each row: id, q, category, split (tune/holdout), gold (alternative correct paths),
optional required (all required evidence paths), variants, scopes, no_answer.
Gold and required paths must exist. No-answer cases have no gold and are assessed
as answer abstention cases, not forced zero-candidate search results.

Bootstrap 40 questions across eight groups (five each): exact lookup, paraphrase,
mixed-language, aliases/acronyms, current/history, same-name ambiguity, multiple
sources/conflicts, and insufficient evidence. Keep three per group for adjustment
and two for holdout; preserve a fixed snapshot. Synthetic fixtures exercise
mechanics; report their scores separately from real-vault questions.
Do not tune on holdout questions or claim statistical generality from this pilot.
Select --split tune during development. Freeze code and navigation policy before
--split holdout. Authored corpus-grounded cases are not collected user queries or
an independent blind human study. Preserve frozen labels; annotate a discovered
alternative supporting source separately instead of silently changing the scores.

Run current and candidate helpers on the same snapshot and question set.
--baseline-core selects the old native runtime in a separate process, using the
same evaluator, cases, API and options. It no longer calls the legacy broad-scope
search API. Changed local Markdown/metadata or mismatched inputs reject comparison.
The tool fingerprints local effective-scope Markdown and _meta JSON; it does not
freeze external file bytes. If navigation depends on external evidence, preserve
and compare those versions separately. Inspect metadata_status and coverage.
Report Recall@1/3/5, MRR, necessary-evidence coverage, failures/regressions, p50/p95
latency and scanned/read scope. Preserve exact critical lookups. Metrics exclude
no-answer cases from answerable-query recall denominators.
Separately read model answers and original passages: check real citation paths/
locators, source support, temporal/entity/unit conditions, and honest uncertainty.
Structural retrieval scores cannot establish factual accuracy. Store real question
sets only where the user requested; query failure queues stay in chat by default.
Keep first-pass scores separate from any explicit follow-up or linked-source read.
The report's top10 paths help diagnose omissions; MRR is bounded by that returned
window. Latency p95 uses nearest rank, and timing includes the selected retrieval
call rather than evaluator setup/fingerprinting. Do not claim latency improvement
from one unrandomized run or a reduced instruction byte count as measured tokens.

Embeddings remain optional. Consider an explicit hybrid experiment only when
paraphrase failures remain after query/alias improvements. Compare equal snapshots
and record backend/model/chunking identity, actual mode, fallback, cost and latency.
Do not change the default or upload/build an index merely to run lexical evaluation.

For excerpt-only changes, compare identical snapshots and literal queries with
document ordering, scores and navigation metadata fixed. Check each main quote
and heading against the original byte revision and normalized character offsets.
Report frontmatter starts and the reviewed source-support examples separately
from navigation recall. Intersection with a labelled span is only a positional
diagnostic; it cannot show that a claim, exception or whole question is covered.
Previously judged negative snippets do not make the rest of that document negative.
A post-result reference pool remains development data, not a fresh blind holdout.
