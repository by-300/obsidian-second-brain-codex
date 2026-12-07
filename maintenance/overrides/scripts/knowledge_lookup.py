"""Read-only FAQ navigation and source-version checks; no generated answers."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from vault_paths import inside, norm
from native_excerpt import search_excerpt_fields
from lookup_metadata import (LookupChecks, registry as metadata_registry, read_json,
                             DATA_ERRORS, MAX_ENTRIES, MAX_LEDGER_FILES,
                             MAX_LEDGER_TOTAL_BYTES, MAX_METADATA_BYTES,
                             path_field, hash_field)


def source_status(vault, ids=None, *, checks=None):
    registry = metadata_registry(vault, 'source_registry', checks)
    if registry is None:
        return {'mode': 'read-only', 'sources': [
            {'id': sid, 'state': 'unknown_metadata', 'read_again_required': True}
            for sid in sorted(set(ids or []))], 'ok': False, 'claim_support_verified': False}
    items, seen = [], set()
    for entry in registry['sources']:
        seen.add(entry['id'])
        if ids is not None and entry['id'] not in ids:
            continue
        try:
            path = inside(vault, entry['path'])
            actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            state = 'missing' if actual is None else 'unchanged' if actual == entry['sha256'] else 'changed_needs_review'
        except DATA_ERRORS as exc:
            if checks is None:
                raise
            checks.fail('source_versions', entry['path'], exc, source_id=entry['id'])
            actual, state = None, 'unknown_unreadable'
        items.append({**entry, 'state': state, 'local_state': state, 'actual_sha256': actual})
    for missing in sorted(set(ids or []) - seen):
        items.append({'id': missing, 'state': 'not_registered'})
    for item in items:
        if item.get('external_evidence_ids'):
            item['external_evidence_support'] = {'state': 'not_checked', 'read_again_required': True}
            if item['state'] == 'unchanged':
                item['state'] = 'external_evidence_needs_review'
    return {'mode': 'read-only', 'sources': items, 'ok': all(s['state'] == 'unchanged' for s in items),
            'claim_support_verified': False, 'note': 'A matching hash verifies the reviewed version, not factual truth or current business state.'}


def processing_status(vault, paths):
    """Keep readable records, but incomplete ledger coverage cannot prove completeness."""
    records = {p: [] for p in paths}
    hashes, errors, output_errors = {}, [], {}
    for rel in records:
        try:
            p = inside(vault, rel)
            hashes[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
        except DATA_ERRORS as exc:
            hashes[rel] = None
            output_errors[rel] = type(exc).__name__
    files = []
    try:
        directory = inside(vault, '_meta/sources')
        try:
            for p in directory.iterdir():
                if p.suffix.lower() != '.json':
                    continue
                if len(files) == MAX_LEDGER_FILES:
                    raise ValueError('processing ledger count exceeds limit')
                files.append(p)
        except FileNotFoundError:
            pass
    except DATA_ERRORS as exc:
        errors.append({'ledger': '_meta/sources', 'error': type(exc).__name__, 'message': str(exc)[:300]})
        files = []
    consumed = 0
    for p in sorted(files):
        relative = '_meta/sources/' + p.name
        try:
            if consumed >= MAX_LEDGER_TOTAL_BYTES:
                raise ValueError('processing metadata total byte limit reached')
            # Reserve a full bounded read on failure; refund unused bytes on success.
            budget = min(MAX_METADATA_BYTES, MAX_LEDGER_TOTAL_BYTES - consumed)
            consumed += budget
            data, size = read_json(vault, relative, max_bytes=budget)
            consumed -= budget - size
            if (not isinstance(data, dict) or not isinstance(data.get('versions'), list)
                    or len(data['versions']) > MAX_ENTRIES):
                raise ValueError('invalid processing ledger')
            pending = []
            for version in data['versions']:
                if (not isinstance(version, dict) or not isinstance(version.get('outputs'), list)
                        or len(version['outputs']) > MAX_ENTRIES):
                    raise ValueError('invalid processing version')
                scoped_fields = {}
                if 'coverage' in version:
                    from coverage_support import stored_coverage
                    scoped_fields['coverage'] = stored_coverage(version)
                for output in version['outputs']:
                    if not isinstance(output, dict):
                        raise ValueError('invalid processing output')
                    path_field(vault, output, 'path'); hash_field(output, 'sha256')
                    rel = output['path']
                    if rel not in records:
                        continue
                    pending.append((rel, {'ledger': relative, 'source_id': data.get('source_id'),
                        'raw_sha256': version.get('raw_sha256'),
                        'completeness': version.get('completeness', 'unknown'),
                        'stage': version.get('stage'), 'failure_reason': version.get('failure_reason'),
                        **scoped_fields,
                        'recorded_output_sha256': output.get('sha256'),
                        'matches_current_output': hashes[rel] is not None and hashes[rel] == output.get('sha256')}))
            # A malformed later entry invalidates the whole ledger, not just its tail.
            for rel, record in pending:
                records[rel].append(record)
        except DATA_ERRORS as exc:
            errors.append({'ledger': relative, 'error': type(exc).__name__, 'message': str(exc)[:300]})
    result = {}
    for rel, items in records.items():
        current = [x for x in items if x['matches_current_output']]
        status = 'unknown_no_processing_record'
        if items and not current:
            status = 'output_changed_since_processing'
        elif any(x['completeness'] == 'partial' for x in current):
            status = 'current_partial_record_present'
        elif current and all(x['completeness'] == 'complete' for x in current):
            goals = {x.get('coverage', {}).get('request', {}).get('goal') for x in current}
            status = ('archive_only_no_content_extraction' if goals == {'archive'} else
                      'recorded_scoped_processing_only' if goals <= {'archive', 'extract'} else
                      'recorded_complete_processing_only')
        elif current:
            status = 'unknown_processing_completeness'
        records_status = status
        if rel in output_errors:
            status = 'unknown_output_version'
        elif errors and status != 'current_partial_record_present':
            status = 'unknown_processing_metadata'
        result[rel] = {'status': status, 'records_status': records_status,
                       'ledger_coverage_complete': not errors, 'actual_output_sha256': hashes[rel], 'records': items,
                       'ledger_read_errors': errors, 'claim_support_verified': False,
                       'note': 'Processing limits apply to claims using the linked source, not automatically every statement on this page. Missing records or changed outputs require review; complete processing does not prove truth.'}
        if errors or rel in output_errors:
            result[rel]['read_again_required'] = True
        if rel in output_errors:
            result[rel]['output_read_error'] = output_errors[rel]
    return result


def _faq_mode(value):
    if value not in ('configured', 'exact-only'):
        raise ValueError('faq_mode must be configured or exact-only')
    return value


def faq(vault, query, *, checks=None, faq_mode='configured'):
    _faq_mode(faq_mode)
    policy = {} if faq_mode == 'configured' else {'matching_policy': {
        'mode': 'exact-only', 'selected_by': 'caller', 'intent_understood_by_helper': False,
        'term_group_promotion': False,
        'note': 'Only complete normalized questions or aliases can navigate. Lexical matches are not filtered; caller must review actual intent.'}}
    registry = metadata_registry(vault, 'faq_routes', checks)
    if registry is None:
        return {'mode': 'read-only', 'query': query, 'routes': [], 'answer_generated': False,
                'navigation_status': 'unknown_metadata', **policy}
    q = norm(query)
    def term_matches(term):
        term = norm(term)
        if not term:
            return False
        if re.fullmatch(r'[a-z0-9_. -]+', term):
            return re.search(r'(?<![a-z0-9_])' + re.escape(term) + r'(?![a-z0-9_])', q) is not None
        return term in q
    hits = []
    for route in registry['routes']:
        exact = q in {norm(route['question']), *(norm(s) for s in route.get('aliases', []))}
        groups = route.get('match_groups', [])
        matched = faq_mode == 'configured' and bool(groups) and all(any(term_matches(t) for t in group) for group in groups)
        if not (exact or matched):
            continue
        status = source_status(vault, route['sources'], checks=checks)
        hits.append({**route, 'match': 'exact' if exact else 'term_groups', 'source_status': status,
                     'usable_for_navigation': status['ok']})
    hits.sort(key=lambda r: (r['match'] != 'exact', -len(r.get('match_groups', [])), r['id']))
    return {'mode': 'read-only', 'query': query, 'routes': hits[:3], 'answer_generated': False, **policy,
            'note': 'Read the canonical passages and their primary evidence before answering; routes contain no new conclusions.'}


def lookup(vault, query, ops, *, variants=None, scopes=None, limit=10, ranking='baseline', faq_mode='configured', clauses=False,
           history=None, history_date=None, history_version=None, history_site=None, prior_batches=()):
    _faq_mode(faq_mode)
    if not history and (history_date or history_version or history_site or prior_batches):
        raise ValueError('historical context requires a history role')
    from native_search import search, query_terms
    # Scope/configuration errors stay strict. Never catch this call to retry broadly.
    lexical = search(vault, query, ops, variants=variants, scopes=scopes, limit=100, ranking=ranking)
    checks = LookupChecks()
    routes = faq(vault, query, checks=checks, faq_mode=faq_mode)
    effective_scopes = lexical['coverage']['scope']
    scope_roots = [Path(vault).resolve()] if effective_scopes == ['.'] else [inside(vault, s) for s in effective_scopes]
    def in_scope(path):
        try:
            target = inside(vault, path)
        except DATA_ERRORS as exc:
            checks.fail('navigation_scope', path, exc)
            return False
        return any(target == root or target.is_relative_to(root) for root in scope_roots)
    ordered, seen = [], set()
    by_path = {r['path']: r for r in lexical['results']}
    mapping = metadata_registry(vault, 'canonical_map', checks)
    view_map = {m['view_path']:m for m in mapping['entries']} if mapping else {}
    def canonical_result(result):
        entry = view_map.get(result['path'])
        if not entry or not in_scope(entry['canonical_path']) or norm(query).removesuffix('.md') == norm(result['path']).removesuffix('.md'):
            return result
        try:
            for path_key, hash_key in [('view_path','view_sha256'),('canonical_path','canonical_sha256')]:
                path = inside(vault,entry[path_key])
                actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
                if actual != entry[hash_key]:
                    return {**result,'canonical_mapping_warning':'source-linked view or canonical version changed; review before grouping'}
        except DATA_ERRORS as exc:
            checks.fail('canonical_versions', result['path'], exc)
            return {**result, 'canonical_mapping_warning': 'mapped version could not be read; grouping disabled',
                    'read_again_required': True}
        path = entry['canonical_path']
        replacement = dict(by_path.get(path,{}))
        if replacement and replacement.get('revision') != entry['canonical_sha256']:
            return {**result, 'canonical_mapping_warning':
                    'canonical search excerpt differs from the mapped version; read again before grouping'}
        if not replacement:
            from native_read import read
            try:
                page=read(vault,path,limit=20000,revision=entry['canonical_sha256'])
            except DATA_ERRORS as exc:
                checks.fail('canonical_versions', path, exc)
                return {**result, 'canonical_mapping_warning': 'canonical excerpt unreadable; grouping disabled',
                        'read_again_required': True}
            if 'error' in page:
                return {**result,'canonical_mapping_warning':page['error']}
            replacement={'path':path,'title':Path(path).stem,
                         **search_excerpt_fields(page['content'], terms=query_terms(query, ops), revision=page['revision'])}
            replacement['snippet_selection']['source_prefix_truncated'] = page['truncated']
            replacement['snippet_selection']['context_limited'] |= page['truncated']
        replacement.update({'canonical_path':path,'matched_via_view':result['path'],
                            'canonical_navigation_reason':'explicit source-library/source-path and declared derived-copy relationship',
                            'view_score':result.get('score')})
        return replacement
    for route in routes['routes']:
        if not route['usable_for_navigation']:
            continue
        sources_by_id = {source['id']: source for source in route['source_status']['sources']}
        # Each FAQ declares its reading order; the global registry is not a priority list.
        for source_id in route['sources']:
            source = sources_by_id[source_id]
            path = source['path']
            if path in seen or not in_scope(path):
                continue
            result = dict(by_path.get(path, {'path': path, 'title': source.get('title', Path(path).stem)}))
            if result.get('revision') and result['revision'] != source['sha256']:
                by_path[path]['navigation_warning'] = 'FAQ source version differs from the search excerpt; read again'
                by_path[path]['read_again_required'] = True
                continue
            result.update({'faq_route': route['id'], 'source_revision': source['sha256'],
                           'navigation_line_start': source.get('line_start', 1),
                           'source_review_date': source.get('reviewed_at'), 'canonical_path': path})
            ordered.append(result);seen.add(path)
    for result in lexical['results']:
        result=canonical_result(result)
        if result['path'] not in seen:
            ordered.append(result);seen.add(result['path'])
    page = ordered[:limit]
    processing = processing_status(vault, [r['path'] for r in page]) if page else {}
    registry = metadata_registry(vault, 'source_registry', checks)
    selected_paths = {r['path'] for r in page}
    source_ids = [e['id'] for e in registry['sources'] if e['path'] in selected_paths] if registry else []
    checked = source_status(vault, source_ids, checks=checks)['sources'] if source_ids else []
    sources_by_path = {}
    for source in checked:
        sources_by_path.setdefault(source['path'], []).append(source)
    for result in page:
        if registry is None or checks.components['source_registry']['state'] == 'absent':
            result['registered_source_support'] = [{'state': 'unknown_metadata' if registry is None else 'unknown_registration',
                                                    'claim_support_verified': False}]
            result['read_again_required'] = True
        if mapping is None:
            result['canonical_mapping_warning'] = 'canonical map is unknown; automatic grouping disabled'
        if result['path'] in sources_by_path:
            result['registered_source_support'] = sources_by_path[result['path']]
            result['read_again_required'] = bool(result.get('read_again_required')) or any(x['state'] != 'unchanged' for x in sources_by_path[result['path']])
        result['processing_support'] = processing[result['path']]
        support = result['processing_support']
        if support.get('read_again_required'):
            result['read_again_required'] = True
        for issue in support['ledger_read_errors']:
            error = {'component': 'processing_ledgers', 'path': issue['ledger'],
                     'error_type': issue['error'], 'message': issue.get('message', '')}
            if error not in checks.errors:
                checks.errors.append(error)
        if support.get('output_read_error'):
            checks.errors.append({'component': 'output_versions', 'path': result['path'],
                                  'error_type': support['output_read_error'], 'message': 'output version unavailable'})
        revision = result.get('revision') or result.get('source_revision')
        if revision and revision != support['actual_output_sha256']:
            result['read_again_required'] = True
            result['processing_support']['read_again_required'] = True
    if clauses and page:
        from native_clauses import SCAN_CHARS, for_result
        terms = query_terms(query, ops)
        caps = {item['path']: item['searched_chars'] for item in lexical['coverage']['truncated_notes']}
        for result in page[:2]:
            result['clause_evidence'] = for_result(
                vault, result, query, terms, caps.get(result['path'], SCAN_CHARS))
    checks.components['processing_ledgers'] = {
        'state': 'unknown' if any(e['component'] == 'processing_ledgers' for e in checks.errors) else 'ok' if page else 'not_checked',
        'path': '_meta/sources'}
    extra = {}
    if history:
        from history_navigation import navigate
        extra['history_navigation'] = navigate(vault, query, page, routes, checks, in_scope, role=history,
            selected_day=history_date, version=history_version, site=history_site, priors=prior_batches, faq_mode=faq_mode)
    return {**extra, 'mode': 'lexical_with_faq_navigation', 'embedding_called': False, 'results': page,
            'metadata_status': checks.report(),
            'faq': routes, 'queries': lexical['queries'], 'coverage': lexical['coverage'],
            'scoring': lexical.get('scoring', {'method': 'native5_lexical'}),
            'answer_status': lexical['answer_status'],
            'note': 'Canonical pages are deduplicated when their map and versions are usable. Read the cited sources to determine whether they answer the question.'}
