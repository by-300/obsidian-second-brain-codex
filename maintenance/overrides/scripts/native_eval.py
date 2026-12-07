"""Evaluate lexical retrieval on an explicit, fixed question set; emits JSON only."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

sys.dont_write_bytecode = True
CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / 'scripts'))
sys.path.insert(0, str(CORE / 'integrations/obsidian-mcp-server'))


def evaluate(vault, rows, search):
    vault = Path(vault).resolve()
    seen = set()
    # Reject the entire contradictory test set before running any search.
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k].strip() for k in ('id', 'q')):
            raise ValueError('case id and q must be nonempty strings')
        if row['id'] in seen:
            raise ValueError('question ids must be unique')
        seen.add(row['id'])
        if 'no_answer' in row and type(row['no_answer']) is not bool:
            raise ValueError('no_answer must be a boolean')
        for field in ('gold', 'required'):
            values = row.get(field, [])
            if not isinstance(values, list) or not all(isinstance(v, str) and v for v in values):
                raise ValueError(field + ' must be a string list')
            if len(set(values)) != len(values):
                raise ValueError('duplicate ' + field + ' paths')
            for rel in values:
                from vault_paths import inside
                if not inside(vault, rel).is_file():
                    raise ValueError('gold/required path does not exist within vault: ' + rel)
        if row.get('no_answer') and (row.get('gold') or row.get('required')):
            raise ValueError('no-answer case contradicts gold/required evidence: ' + row['id'])
        if not row.get('no_answer') and not row.get('gold'):
            raise ValueError('answerable question needs gold alternatives: ' + row['id'])
    details = []
    for row in rows:
        for rel in row.get('gold', []) + row.get('required', []):
            target = (vault / rel).resolve()
            if not target.is_relative_to(vault) or not target.is_file():
                raise ValueError('gold/required path does not exist within vault: ' + rel)
        if not row.get('no_answer') and not row.get('gold'):
            raise ValueError('answerable question needs gold alternatives: ' + row['id'])
        start = time.perf_counter()
        result = search(row)
        elapsed = time.perf_counter() - start
        hits = result['results'] if isinstance(result, dict) else result
        paths = [h['path'] for h in hits]
        rank = next((i for i, p in enumerate(paths, 1) if p in row.get('gold', [])), None)
        required = row.get('required', [])
        details.append({'id': row['id'], 'q': row['q'], 'category': row.get('category'), 'split': row.get('split'),
                        'no_answer': bool(row.get('no_answer')), 'rank': rank, 'top5': paths[:5], 'top10': paths[:10],
                        'required_coverage_at_5': sum(p in paths[:5] for p in required) / len(required) if required else None,
                        'elapsed_seconds': elapsed, 'coverage': result.get('coverage') if isinstance(result, dict) else None,
                        'metadata_status': result.get('metadata_status') if isinstance(result, dict) else None})
    def summarize(items):
        answerable = [r for r in items if not r['no_answer']]
        latencies = sorted(r['elapsed_seconds'] for r in items)
        coverage = [r['required_coverage_at_5'] for r in answerable if r['required_coverage_at_5'] is not None]
        return {'cases': len(items), 'answerable': len(answerable),
                **{'recall_at_' + str(k): sum(r['rank'] is not None and r['rank'] <= k for r in answerable) / len(answerable) if answerable else None for k in (1, 3, 5)},
                'mrr': sum(1 / r['rank'] if r['rank'] else 0 for r in answerable) / len(answerable) if answerable else None,
                'required_coverage_at_5': statistics.mean(coverage) if coverage else None,
                'latency_p50_seconds': statistics.median(latencies) if latencies else None,
                'latency_p95_seconds': latencies[math.ceil(.95 * len(latencies)) - 1] if latencies else None}
    return {'summary': summarize(details), 'splits': {s: summarize([r for r in details if r['split'] == s]) for s in sorted({r['split'] for r in details if r['split']})}, 'details': details,
            'categories': {s: summarize([r for r in details if r['category'] == s]) for s in sorted({r['category'] for r in details if r['category']})},
            'definition': 'Recall@k uses answerable questions with any labelled gold alternative in top k. MRR is bounded by the returned top10. Required evidence is separate. No-answer cases need manual answer/abstention review; related hits may be legitimate. Latency p95 uses nearest rank.',
            'answer_source_support_evaluated': False}


def corpus_state(vault, rows):
    """Fingerprint effective local documents and metadata, without creating an index."""
    from vault_paths import inventory, vault_config
    config = vault_config(vault)
    paths = set()
    scopes_seen = []
    for row in rows:
        scopes = row.get('scopes')
        if scopes is None:
            scopes = config.get('default_search_scopes') or None
        key = json.dumps(scopes, ensure_ascii=False)
        if key in scopes_seen:
            continue
        scopes_seen.append(key)
        files, _ = inventory(vault, scopes)
        paths.update(p for p in files if p.lower().endswith('.md'))
    meta = vault / '_meta'
    if meta.is_dir():
        paths.update(p.relative_to(vault).as_posix() for p in meta.rglob('*.json') if p.is_file())
    digest = hashlib.sha256()
    unreadable = []
    for rel in sorted(paths):
        target = (vault / rel).resolve()
        if not target.is_relative_to(vault):
            raise ValueError('snapshot path leaves vault: ' + rel)
        try:
            h = hashlib.sha256()
            with target.open('rb') as stream:
                for block in iter(lambda: stream.read(262144), b''):
                    h.update(block)
            value = h.hexdigest()
        except OSError as exc:
            value = 'unreadable:' + type(exc).__name__
            unreadable.append(rel)
        digest.update(json.dumps([rel, value], ensure_ascii=False).encode('utf-8'))
    return {'sha256': digest.hexdigest(), 'files': len(paths), 'unreadable': unreadable,
            'scope': 'effective local Markdown plus _meta JSON; external file bytes are not frozen by this tool'}


def compare(candidate, baseline):
    """Reject different query/corpus inputs before presenting a paired comparison."""
    for key in ('cases_sha256', 'retrieval', 'corpus_before'):
        if candidate[key] != baseline[key]:
            raise ValueError('comparison input changed: ' + key)
    if candidate['corpus_before'] != candidate['corpus_after'] or baseline['corpus_before'] != baseline['corpus_after']:
        raise ValueError('local corpus changed during evaluation')
    before = {r['id']: r for r in baseline['candidate']['details']}
    after = {r['id']: r for r in candidate['candidate']['details']}
    if before.keys() != after.keys():
        raise ValueError('comparison case ids differ')
    improved, regressed = [], []
    for qid, row in after.items():
        if row['no_answer']:
            continue
        old, new = before[qid]['rank'] or float('inf'), row['rank'] or float('inf')
        if new < old:
            improved.append(qid)
        elif new > old:
            regressed.append(qid)
    return {'rank_improved': improved, 'rank_regressed': regressed,
            'local_inputs_matched': True, 'external_file_freeze_verified': False,
            'note': 'Separate processes use the same native API, options, selected rows and local snapshot. Verify external evidence separately; ranking is not answer accuracy.'}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--vault', type=Path, required=True)
    ap.add_argument('--cases', type=Path, required=True)
    ap.add_argument('--baseline-core', type=Path)
    ap.add_argument('--core-root', type=Path, default=CORE, help='native runtime to measure; also used by the isolated comparison worker')
    ap.add_argument('--mode', choices=('search', 'lookup'), default='search')
    ap.add_argument('--ranking', choices=('baseline', 'title-aware', 'passage-aware'), default='baseline')
    ap.add_argument('--faq-mode', choices=('configured', 'exact-only'), default='configured')
    ap.add_argument('--split', choices=('all', 'tune', 'holdout'), default='all')
    args = ap.parse_args()
    if args.mode == 'search' and args.faq_mode != 'configured':
        ap.error('--faq-mode applies only to --mode lookup')
    vault = args.vault.resolve()
    core = args.core_root.resolve()
    required = ['scripts/native_search.py', 'scripts/vault_paths.py', 'integrations/obsidian-mcp-server/vault_ops.py']
    if args.mode == 'lookup':
        required.append('scripts/knowledge_lookup.py')
    for rel in required:
        if not (core / rel).is_file():
            ap.error('selected core lacks native API: ' + rel)
    own_paths = {(CORE / 'scripts').resolve(), (CORE / 'integrations/obsidian-mcp-server').resolve()}
    sys.path[:] = [s for s in sys.path if Path(s).resolve() not in own_paths]
    sys.path[:0] = [str(core / 'scripts'), str(core / 'integrations/obsidian-mcp-server')]
    os.environ['OBSIDIAN_VAULT_PATH'] = str(vault)
    os.environ['OBSIDIAN_VAULT_EXPLICIT'] = '1'
    os.environ['OBSIDIAN_NO_STAR_PROMPT'] = '1'
    rows = [json.loads(line) for line in args.cases.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    # Validate the complete case file before filtering so hidden malformed rows
    # cannot produce a misleading partial benchmark. This pass performs no search.
    evaluate(vault, rows, lambda row: {'results': []})
    if args.split != 'all':
        rows = [r for r in rows if r.get('split') == args.split]
    if not rows:
        raise ValueError('no cases selected')
    import vault_ops
    from native_search import search
    if args.mode == 'lookup':
        from knowledge_lookup import lookup
    def retrieve(row):
        options = {'limit': 10, 'ranking': args.ranking, 'variants': row.get('variants'), 'scopes': row.get('scopes')}
        if args.mode == 'lookup':
            return lookup(vault, row['q'], vault_ops, faq_mode=args.faq_mode, **options)
        return search(vault, row['q'], vault_ops, **options)
    before = corpus_state(vault, rows)
    result = {'mode': 'lexical', 'embedding_called': False, 'core': str(core),
              'retrieval': {'mode': args.mode, 'ranking': args.ranking, 'faq_mode': args.faq_mode if args.mode == 'lookup' else None, 'split': args.split, 'limit': 10},
              'cases_sha256': hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest(),
              'corpus_before': before, 'candidate': evaluate(vault, rows, retrieve), 'corpus_after': corpus_state(vault, rows)}
    if result['corpus_before'] != result['corpus_after']:
        raise ValueError('local corpus changed during evaluation; preserve the snapshot and rerun')
    if args.baseline_core:
        command = [sys.executable, '-B', '-X', 'utf8', str(Path(__file__).resolve()), '--vault', str(vault),
                   '--cases', str(args.cases.resolve()), '--core-root', str(args.baseline_core.resolve()),
                   '--mode', args.mode, '--ranking', args.ranking, '--faq-mode', args.faq_mode, '--split', args.split]
        done = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', check=True)
        baseline = json.loads(done.stdout)
        result['comparison'] = compare(result, baseline)
        result['baseline'] = baseline['candidate']
        result['baseline_core'] = baseline['core']
        result['baseline_note'] = 'Measured through the selected baseline native API in a separate process with matching retrieval options and local corpus.'
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
