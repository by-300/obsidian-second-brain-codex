"""Native vault operations. Read commands never write or call an embedding model.

batch apply/rollback are explicit mutations of a reviewed, authorized file plan.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

CORE = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(CORE / 'integrations/obsidian-mcp-server'))
sys.path.insert(0, str(CORE / 'scripts'))


def validate(vault, rel, ops):
    from native_validation import validate as check
    return check(vault, rel, ops)


def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--vault', type=Path, required=True)
    sub = ap.add_subparsers(dest='command', required=True)
    doctor = sub.add_parser('doctor', help='read-only package, interpreter and dependency checks; no setup')
    doctor.add_argument('--media', action='store_true', help='also check optional video/audio binaries on PATH')
    search = sub.add_parser('search', help='ranked lexical search; no embeddings')
    search.add_argument('query')
    search.add_argument('--ranking', choices=['baseline', 'title-aware', 'passage-aware'], default='baseline')
    search.add_argument('--limit', type=int, default=10)
    search.add_argument('--offset', type=int, default=0)
    search.add_argument('--variant', action='append', default=[])
    search.add_argument('--scope', action='append')
    search.add_argument('--snapshot')
    search.add_argument('--max-files', type=int)
    search.add_argument('--max-chars', type=int, default=4_000_000)
    sub.add_parser('index-status', help='read existing semantic coverage, never build')
    lookup = sub.add_parser('lookup', help='lexical plus source-version-checked FAQ navigation')
    lookup.add_argument('query')
    lookup.add_argument('--history', choices=['report', 'execution'], help='inspect dated sources for the indicated evidence role')
    lookup.add_argument('--history-date', help='full business date established by the question or conversation')
    lookup.add_argument('--history-version', help='explicit report edition')
    lookup.add_argument('--history-site', help='explicit marketplace or site as named by the source')
    lookup.add_argument('--prior-batch', action='append', default=[], help='previously established batch JSON with date and optional version/site')
    lookup.add_argument('--clauses', action='store_true', help='locate up to two revision-bound passages in each of the first two documents')
    lookup.add_argument('--faq-mode', choices=['configured', 'exact-only'], default='configured', help='caller-selected navigation; no automatic intent classification')
    lookup.add_argument('--ranking', choices=['baseline', 'title-aware', 'passage-aware'], default='baseline')
    lookup.add_argument('--variant', action='append')
    lookup.add_argument('--scope', action='append')
    lookup.add_argument('--limit', type=int, choices=range(1,101), default=10)
    trace = sub.add_parser('retrieval-trace', help='read-only first lookup plus at most two explicit follow-ups; no answer grading')
    trace_sub = trace.add_subparsers(dest='trace_action', required=True)
    trace_start = trace_sub.add_parser('start')
    trace_start.add_argument('query')
    trace_start.add_argument('--need', action='append', required=True)
    trace_start.add_argument('--scope', action='append')
    trace_start.add_argument('--limit', type=int, choices=range(1,11), default=5)
    trace_start.add_argument('--faq-mode', choices=['configured', 'exact-only'], help='explicit fixed FAQ policy; creates v2 and requires --faq-reason')
    trace_start.add_argument('--faq-reason', help='why this policy matches the current task; no automatic intent classification')
    trace_follow = trace_sub.add_parser('followup')
    trace_follow.add_argument('query')
    trace_follow.add_argument('--trace', required=True, help='explicit JSON file or - for stdin')
    trace_follow.add_argument('--target', action='append', required=True, help='known need ID, e.g. N1')
    trace_follow.add_argument('--reason', required=True)
    trace_follow.add_argument('--ranking', choices=['baseline', 'title-aware'], default='baseline')
    faq = sub.add_parser('faq', help='read FAQ routes and their canonical source versions')
    faq.add_argument('query')
    faq.add_argument('--faq-mode', choices=['configured', 'exact-only'], default='configured')
    sub.add_parser('sources', help='read source version drift; does not rewrite registry')
    check = sub.add_parser('validate', help='structure and link validation, not truth assessment')
    check.add_argument('paths', nargs='+')
    health = sub.add_parser('health', help='read-only structure report')
    health.add_argument('--scope', action='append')
    read = sub.add_parser('read', help='read a paginated original note')
    read.add_argument('path')
    read.add_argument('--offset', type=int, default=0)
    read.add_argument('--limit', type=int, default=20_000)
    read.add_argument('--revision', help='sha256 returned by the first read page')
    citation = sub.add_parser('cite', help='read exact source lines bound to a known revision; not claim verification')
    citation.add_argument('path')
    citation.add_argument('--start-line', type=int, required=True)
    citation.add_argument('--end-line', type=int, required=True)
    citation.add_argument('--revision', required=True, help='actual sha256 from lookup or read')
    citation.add_argument('--context-lines', type=int, default=2)
    merge = sub.add_parser('merge-plan', help='read-only merge plan including redirect and recovery paths')
    merge.add_argument('canonical')
    merge.add_argument('retire')
    merge.add_argument('body_file')
    batch = sub.add_parser('batch', help='explicit plans, apply, status and recovery')
    batch.add_argument('action', choices=['plan', 'preview', 'apply', 'status', 'rollback'])
    batch.add_argument('file', help='changes JSON for plan; full plan JSON otherwise')
    ingest = sub.add_parser('ingest-prepare', help='read source hash and prior processing state')
    ingest.add_argument('source')
    ingest.add_argument('--source-id')
    ingest.add_argument('--goal',choices=['archive','extract','full'],help='preview raw preservation, selected content, or the whole file/folder')
    ingest.add_argument('--refresh', action='store_true', help='explicitly reread an already verified source for this goal')
    ingest.add_argument('--table',type=int,help='one-based Word table')
    ingest.add_argument('--sheet',help='exact workbook tab name, including hidden tabs')
    ingest.add_argument('--range',dest='area',help='A1 rectangle in the named worksheet')
    ingest.add_argument('--pages',help='physical PDF pages, for example 1,3-5')
    ingest.add_argument('--raw-dir',help='proposed vault-relative raw source directory')
    ingest.add_argument('--derived-dir',help='proposed vault-relative evidence-note directory')
    output_plan = sub.add_parser('ingest-output-plan',help='plan exact copies and scoped evidence notes; read-only')
    output_plan.add_argument('prepared')
    finish = sub.add_parser('ingest-finalize', help='emit ledger plan; does not apply it')
    finish.add_argument('prepared')
    finish.add_argument('outputs', nargs='+')
    finish.add_argument('--completeness', choices=['complete', 'partial'], required=True)
    finish.add_argument('--extracted-text')
    finish.add_argument('--stage', default='processed')
    finish.add_argument('--failure-reason')
    impact = sub.add_parser('impact', help='read-only source-reference impact candidates')
    impact.add_argument('source')
    impact.add_argument('--scope', action='append')
    args = ap.parse_args()
    vault = args.vault.expanduser().resolve()
    try:
        if args.command == 'doctor':
            from runtime_doctor import inspect
            result = inspect(vault, core=CORE, media=args.media)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result['ok'] else 1
        if not vault.is_dir():
            raise ValueError('vault must be an existing directory')
        os.environ['OBSIDIAN_VAULT_PATH'] = str(vault)
        os.environ['OBSIDIAN_VAULT_EXPLICIT'] = '1'
        os.environ['OBSIDIAN_NO_STAR_PROMPT'] = '1'
        import vault_ops as ops
        if args.command in {'faq','lookup','sources'}:
            import knowledge_lookup
            if args.command == 'sources':
                result = knowledge_lookup.source_status(vault)
            elif args.command == 'faq':
                result = knowledge_lookup.faq(vault,args.query,faq_mode=args.faq_mode)
            else:
                result = knowledge_lookup.lookup(vault,args.query,ops,variants=args.variant,scopes=args.scope,limit=args.limit,ranking=args.ranking,faq_mode=args.faq_mode,clauses=args.clauses,
                    history=args.history,history_date=args.history_date,history_version=args.history_version,
                    history_site=args.history_site,prior_batches=args.prior_batch)
        elif args.command == 'retrieval-trace':
            import retrieval_trace
            if args.trace_action == 'start':
                result = retrieval_trace.start(vault, args.query, ops, needs=args.need, scopes=args.scope, limit=args.limit,
                                               faq_mode=args.faq_mode, faq_reason=args.faq_reason)
            else:
                result = retrieval_trace.followup(vault, retrieval_trace.load_trace(args.trace), args.query, ops,
                                                  targets=args.target, reason=args.reason, ranking=args.ranking)
        elif args.command == 'search':
            from native_search import search as run_search
            result = run_search(vault, args.query, ops, limit=args.limit, offset=args.offset,
                                variants=args.variant, scopes=args.scope, snapshot=args.snapshot,
                                max_files=args.max_files, max_chars=args.max_chars, ranking=args.ranking)
        elif args.command == 'index-status':
            result = {'search_mode': 'lexical', 'embedding_called': False, **ops.index_coverage(vault),
                      'note': 'Coverage alone does not verify indexed content freshness or backend availability.'}
        elif args.command in ('validate', 'health'):
            from native_validation import validate as check_note
            from vault_paths import inventory, VaultIndex
            files, excluded = inventory(vault, args.scope if args.command == 'health' else None)
            index = VaultIndex(vault)
            paths = args.paths if args.command == 'validate' else [p for p in files if p.lower().endswith('.md')]
            results = [check_note(vault, p, ops, index=index) for p in sorted(paths)]
            result = {'mode': 'read-only', 'ok': all(r['ok'] for r in results), 'results': results,
                      'excluded': excluded, 'scope': 'Structural checks; source support requires reading.'}
        elif args.command == 'read':
            result = ops.read_note(args.path, offset=args.offset, limit=args.limit, revision=args.revision)
        elif args.command == 'cite':
            import native_citation
            result = native_citation.cite(vault, args.path, start_line=args.start_line,
                end_line=args.end_line, revision=args.revision, context_lines=args.context_lines)
        elif args.command == 'merge-plan':
            import merge_notes
            import vault_batch
            from vault_paths import inside
            targets = [inside(vault, args.canonical), inside(vault, args.retire)]
            guards = [{'path': str(p), 'sha256': vault_batch.file_hash(p)} for p in targets]
            merged = merge_notes.compute_merge(vault, args.canonical, args.retire, Path(args.body_file).read_text(encoding='utf-8-sig'))
            result = vault_batch.make_plan(vault, [
                {'path': merged.canonical_rel, 'content': merged.canonical_text, 'expected_sha256': guards[0]['sha256']},
                {'path': merged.retire_rel, 'content': merged.redirect_text, 'expected_sha256': guards[1]['sha256']}])
            result['merge_information'] = {'conflicts': sorted(merged.conflicts), 'alias_added': merged.alias_added}
            result['sha256'] = vault_batch.digest(vault_batch.canonical({k: v for k, v in result.items() if k != 'sha256'}))
        elif args.command == 'batch':
            import vault_batch
            data = load_json(args.file)
            if args.action == 'plan':
                result = vault_batch.make_plan(vault, data)
            else:
                if Path(data['vault']).resolve() != vault:
                    raise ValueError('plan targets a different vault')
                vault_batch.validate_plan(data)
                if args.action == 'preview':
                    from batch_preview import preview
                    result = preview(vault, data)
                elif args.action == 'apply':
                    result = vault_batch.apply(data)
                elif args.action == 'rollback':
                    result = vault_batch.rollback(data)
                else:
                    _, receipt = vault_batch._receipt(vault, data)
                    result = receipt or {'id': data['id'], 'state': 'not_started'}
        elif args.command == 'ingest-prepare':
            import vault_ingest
            result = vault_ingest.prepare(vault, args.source, args.source_id, goal=args.goal, table=args.table, sheet=args.sheet,
                                          area=args.area, pages=args.pages, raw_dir=args.raw_dir, derived_dir=args.derived_dir, refresh=args.refresh)
        elif args.command == 'ingest-output-plan':
            from ingest_coverage import output_plan
            result = output_plan(vault, load_json(args.prepared))
        elif args.command == 'ingest-finalize':
            import vault_ingest
            result = vault_ingest.finalize_plan(vault, load_json(args.prepared), args.outputs, args.completeness, args.extracted_text, args.stage, args.failure_reason)
        else:
            import vault_ingest
            result = vault_ingest.impact(vault, args.source, args.scope)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get('ok', True) and 'error' not in result else 1
    except (OSError, ValueError, ImportError, KeyError, TypeError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    raise SystemExit(main())
