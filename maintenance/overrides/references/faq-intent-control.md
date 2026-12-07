# Explicit intent review for FAQ navigation

The normal engine finds complete FAQ questions/aliases and configured keyword
groups. It does not understand negation, who is speaking, historical quotations,
software errors or current business intent. Keyword groups can match across
unrelated clauses. More synonyms may improve recall and increase false routes.

Current-session Codex must distinguish the current requested task from mentioned
context. For a question explicitly excluding a mentioned topic, or mentioning it
only as history or an error message, run:

```@@SHELL@@
@@CALL@@"@@PYTHON@@" -X utf8 "@@CORE@@/scripts/codex_vault.py" --vault "<vault>" lookup "<literal original question>" --faq-mode exact-only --limit 5
```

Record the original question, current-task interpretation, chosen mode and brief
reason. The helper returns faq.matching_policy for exact-only; it explicitly
states selected_by=caller and intent_understood_by_helper=false. Direct `faq`
accepts the same option. This is an instruction-based workflow; another caller
can omit the option. It is not an always-on protection or calibrated classifier.

- `configured` is the unchanged default, including complete aliases and keyword
  groups. Genuine method questions may contain “not”, double negatives, “why
  should I not”, or quotations they ask to critique. Those forms alone do not
  justify suppressing method navigation.
- `exact-only` admits only the complete normalized question or complete alias.
  Keywords merely embedded in a longer sentence cannot promote a FAQ. Normal
  lexical retrieval and canonical/source-version checks still run. Unrelated
  lexical matches may remain, and other useful keyword-group routes are also
  withheld. Inspect the actual sources and disclose unresolved evidence needs.
- For mixed intent, identify all requested parts. Do not discard a requested
  method because another part is a data or log question. Preserve uncertainty
  where interpretation is unclear; an omitted FAQ is not proof no answer exists.

Keep the first output. If an evidence gap remains, use at most two explicit
follow-ups targeted at the actual need, such as a registered complete alias.
Show why the follow-up is relevant. Report first-pass navigation and additional
navigation separately; never rewrite the original query to make a test pass.

## Use the chosen mode throughout follow-up retrieval

For a question that needs a multi-pass record, select a fixed FAQ policy when
starting the trace. State why it matches the current requested task:

```@@SHELL@@
@@CALL@@"@@PYTHON@@" -X utf8 "@@CORE@@/scripts/codex_vault.py" --vault "<vault>" retrieval-trace start "<literal question>" --need "<required evidence>" --faq-mode exact-only --faq-reason "<why the mentioned topic is excluded or historical>"
```

This explicit selection returns trace version 2. Its search_contract.faq_policy
contains mode, reason and selected_by=caller. Both follow-ups inherit the mode;
their command syntax is unchanged and accepts no policy override. Each retains
its independent lookup results, original scope, source versions and metadata
warnings. The validator checks policy consistency before continuing a record.
An exact-only pass cannot contain keyword-group FAQ promotion; a complete exact
alias can still navigate. Lexical matches are not suppressed or truth-checked.

When neither policy option is given, the default stays configured trace v1; giving
a reason alone or a mode without a nonempty reason fails before searching.
Existing v1 records can continue unchanged under configured matching. An older
runtime cannot use v2 records; do not downgrade or relabel them by editing JSON.
The checksum detects accidental modification, not forgery or authorization.

The original question and total two-follow-up limit remain fixed. If the chosen
mode was inappropriate, preserve the trace and explain the issue; do not start
new records to replenish this question's session budget. Ordinary one-note
lookup still needs no trace. No query log is saved automatically.

Regression results using hand-selected modes test policy enforcement and source
guards. They do not measure automatic intent accuracy, answer correctness or
future real-question hit rate. No model, embedding backend, database connection,
new dependency or persistent query log is introduced.
