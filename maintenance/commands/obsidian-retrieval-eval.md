# Evaluate retrieval
Read references/retrieval-evaluation.md. Inspect the actual requested question set
and vault scope, keep a baseline snapshot, then use the native evaluator:
```@@SHELL@@
@@CALL@@"@@PYTHON@@" -X utf8 -B "@@CORE@@/scripts/native_eval.py" --vault "<vault>" --cases "<cases.jsonl>" --mode lookup --split tune
```
Use --split holdout only after freezing the candidate and decision policy. For a
paired runtime comparison add --baseline-core "<frozen-old-core>". It uses the
same native API/options in separate processes, checks local corpus drift and
reports rank regressions. External evidence bytes need a separate version freeze.
The CLI default remains --mode search for compatibility; lookup measures the
usual FAQ/canonical navigation. Record actual mode, ranking, scope and FAQ policy.
It returns metrics and per-question paths/coverage in stdout; save a report only
as requested. Use a separate source-support pass for answers. The bundled native
regression tests include Chinese/mixed synthetic cases. They do not represent the
owner's real knowledge-base accuracy. Optional embedding experiments need a
separately selected backend and scope.
