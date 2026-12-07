"""Read-only, caller-held lookup history; no answer grading or automatic queries.

The digest detects accidental changes, not forgery. The two-follow-up budget is
per submitted trace, not a global quota. The caller chooses queries and evidence
needs; matching a need's label never establishes that its evidence is sufficient.
An explicit FAQ policy creates v2 and is inherited by every follow-up; omitted
policy preserves configured v1 behavior. No automatic intent classification.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

from knowledge_lookup import lookup
from vault_paths import inside, vault_config

MAX_BYTES = 2_000_000
MAX_FOLLOWUPS = 2


def _encoded(value):
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if depth > 32:
            raise ValueError('trace JSON nesting exceeds 32 levels')
        if isinstance(item, dict):
            pending.extend((child, depth + 1) for child in item.values())
        elif isinstance(item, (list, tuple)):
            pending.extend((child, depth + 1) for child in item)
    try:
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode('utf-8')
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError('trace must be finite, bounded JSON') from exc
    if len(raw) + 1 > MAX_BYTES:
        raise ValueError('trace exceeds 2,000,000 UTF-8 bytes; retain prior results separately')
    return raw


def _digest(value):
    return hashlib.sha256(_encoded({k: v for k, v in value.items() if k != 'integrity_sha256'})).hexdigest()


def _seal(value):
    value['integrity_sha256'] = _digest(value)
    _encoded(value)
    return value


def _text(value, label, maximum=1000):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(label + ' must be nonempty text within ' + str(maximum) + ' characters')
    return value


def _scope(vault, scopes):
    if scopes == ['.']:
        return scopes
    if not isinstance(scopes, list) or not scopes or len(scopes) > 32:
        raise ValueError('invalid trace search scope')
    for scope in scopes:
        _text(scope, 'scope')
        inside(vault, scope)
    return scopes


def _config_revision(vault):
    # Keep core configuration strict, including in legacy vaults without a file.
    vault_config(vault)
    p = inside(vault, '_meta/vault-config.json')
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def load_trace(path):
    """Read only an explicit file or stdin. Never create a trace file implicitly."""
    if path == '-':
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    else:
        with Path(path).open('rb') as stream:
            raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('trace input exceeds 2,000,000 bytes')
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('duplicate JSON key in trace')
            result[key] = value
        return result
    try:
        value = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=pairs)
        _encoded(value)
        return value
    except (UnicodeError, RecursionError) as exc:
        raise ValueError('trace must be bounded UTF-8 JSON') from exc


def _faq_policy(policy):
    if not isinstance(policy, dict) or set(policy) != {'mode', 'reason', 'selected_by'}:
        raise ValueError('invalid trace FAQ policy')
    if policy['mode'] not in ('configured', 'exact-only') or policy['selected_by'] != 'caller':
        raise ValueError('trace FAQ policy must be explicitly selected by the caller')
    _text(policy['reason'], 'FAQ policy reason')
    return policy


def _lookup_policy(result, mode):
    faq = result.get('faq')
    if not isinstance(faq, dict) or not isinstance(faq.get('routes'), list):
        raise ValueError('trace lookup lacks FAQ policy evidence')
    policy = faq.get('matching_policy')
    if mode == 'exact-only':
        if (not isinstance(policy, dict) or policy.get('mode') != 'exact-only'
                or policy.get('selected_by') != 'caller'
                or policy.get('intent_understood_by_helper') is not False
                or policy.get('term_group_promotion') is not False):
            raise ValueError('lookup policy does not match exact-only trace contract')
        if any(not isinstance(route, dict) or route.get('match') != 'exact' for route in faq['routes']):
            raise ValueError('term-group FAQ navigation is not allowed in an exact-only trace')
    elif policy is not None:
        # Current configured lookup has no marker. Do not relabel an exact-only
        # output or accept an unknown policy as a configured/v1 lookup.
        raise ValueError('configured trace must retain configured lookup output')


def validate(vault, trace):
    _encoded(trace)
    keys = {'version', 'mode', 'vault', 'original_question', 'evidence_needs', 'evidence_review',
            'search_contract', 'passes', 'remaining_followups', 'integrity_sha256'}
    if not isinstance(trace, dict) or set(trace) != keys or type(trace['version']) is not int or trace['version'] not in (1, 2):
        raise ValueError('unsupported trace schema')
    if trace['mode'] != 'bounded_lookup_trace' or trace['evidence_review'] != 'not_performed_by_helper':
        raise ValueError('trace is navigation only, not an evidence review')
    if trace['integrity_sha256'] != _digest(trace):
        raise ValueError('trace integrity mismatch; use the original output')
    if not isinstance(trace['vault'], str) or Path(trace['vault']).resolve() != Path(vault).resolve():
        raise ValueError('trace belongs to a different vault')
    _text(trace['original_question'], 'original question', 4000)
    needs = trace['evidence_needs']
    if not isinstance(needs, list) or not 1 <= len(needs) <= 8:
        raise ValueError('supply 1..8 explicit evidence needs')
    for i, need in enumerate(needs, 1):
        if not isinstance(need, dict) or set(need) != {'id', 'description'} or need['id'] != 'N' + str(i):
            raise ValueError('invalid evidence need')
        _text(need['description'], 'evidence need', 600)
    contract = trace['search_contract']
    contract_keys = {'limit', 'scope', 'config_sha256', 'max_followups'}
    if trace['version'] == 2:
        contract_keys.add('faq_policy')
    if not isinstance(contract, dict) or set(contract) != contract_keys:
        raise ValueError('invalid search contract')
    policy = _faq_policy(contract['faq_policy']) if trace['version'] == 2 else {'mode': 'configured'}
    if type(contract['limit']) is not int or not 1 <= contract['limit'] <= 10 or type(contract['max_followups']) is not int or contract['max_followups'] != MAX_FOLLOWUPS:
        raise ValueError('trace allows Top1..10 and at most two follow-ups')
    _scope(vault, contract['scope'])
    passes = trace['passes']
    if not isinstance(passes, list) or not 1 <= len(passes) <= 1 + MAX_FOLLOWUPS:
        raise ValueError('invalid pass count')
    if type(trace['remaining_followups']) is not int or trace['remaining_followups'] != 1 + MAX_FOLLOWUPS - len(passes):
        raise ValueError('invalid remaining follow-up count')
    seen = set()
    for index, item in enumerate(passes):
        if not isinstance(item, dict) or set(item) != {'index', 'kind', 'query', 'ranking', 'reason', 'targets', 'started_at', 'finished_at', 'lookup'}:
            raise ValueError('invalid pass record')
        if type(item['index']) is not int or item['index'] != index or item['kind'] != ('initial' if index == 0 else 'followup'):
            raise ValueError('passes must remain in execution order')
        _text(item['query'], 'query', 4000)
        if item['ranking'] not in {'baseline', 'title-aware'}:
            raise ValueError('invalid ranking')
        if index == 0:
            if item['query'] != trace['original_question'] or item['ranking'] != 'baseline' or item['reason'] is not None or item['targets'] != []:
                raise ValueError('first pass must preserve the original baseline query')
        else:
            _text(item['reason'], 'follow-up reason')
            _targets(item['targets'], needs)
        for key in ('started_at', 'finished_at'):
            _text(item[key], key, 64)
            if datetime.fromisoformat(item[key]).tzinfo is None:
                raise ValueError('trace timestamps need timezone information')
        identity = (item['query'].strip().casefold(), item['ranking'])
        if identity in seen:
            raise ValueError('duplicate query and ranking is not a purposeful follow-up')
        seen.add(identity)
        result = item['lookup']
        if not isinstance(result, dict) or result.get('mode') != 'lexical_with_faq_navigation' or result.get('embedding_called') is not False:
            raise ValueError('expected original lookup output')
        _lookup_policy(result, policy['mode'])
        if not isinstance(result.get('coverage'), dict) or result['coverage'].get('scope') != contract['scope']:
            raise ValueError('search scope changed between passes')
        if not isinstance(result.get('results'), list) or len(result['results']) > contract['limit']:
            raise ValueError('lookup result limit does not match trace')
    return trace


def _targets(targets, needs):
    if not isinstance(targets, list) or not targets or not all(isinstance(x, str) for x in targets):
        raise ValueError('follow-up must target known evidence need IDs')
    if len(set(targets)) != len(targets) or not set(targets) <= {n['id'] for n in needs}:
        raise ValueError('follow-up targets must be unique, known evidence need IDs')


def _pass(vault, query, ops, contract, index, ranking, reason, targets):
    if _config_revision(vault) != contract['config_sha256']:
        raise ValueError('vault configuration changed; retain this trace and start a new one')
    started = datetime.now(timezone.utc).isoformat()
    scopes = contract['scope']
    options = {'faq_mode': contract['faq_policy']['mode']} if 'faq_policy' in contract else {}
    result = lookup(vault, query, ops, scopes=None if scopes == ['.'] else scopes,
                    limit=contract['limit'], ranking=ranking, **options)
    if _config_revision(vault) != contract['config_sha256'] or result['coverage']['scope'] != scopes:
        raise ValueError('vault configuration or effective search scope changed during lookup; retry explicitly')
    return {'index': index, 'kind': 'initial' if index == 0 else 'followup', 'query': query,
            'ranking': ranking, 'reason': reason, 'targets': list(targets), 'started_at': started,
            'finished_at': datetime.now(timezone.utc).isoformat(), 'lookup': result}


def start(vault, question, ops, *, needs, scopes=None, limit=5, faq_mode=None, faq_reason=None):
    # Omitted options preserve the existing v1 schema and configured behavior.
    # Explicit policy is v2 and remains fixed through all follow-up calls.
    policy = None
    if faq_mode is not None:
        policy = _faq_policy({'mode': faq_mode, 'reason': faq_reason, 'selected_by': 'caller'})
    elif faq_reason is not None:
        raise ValueError('FAQ policy reason requires an explicit FAQ mode')
    _text(question, 'original question', 4000)
    if type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError('trace limit must be 1..10')
    if not isinstance(needs, list) or not 1 <= len(needs) <= 8:
        raise ValueError('supply 1..8 explicit evidence needs')
    for need in needs:
        _text(need, 'evidence need', 600)
    if len(set(needs)) != len(needs):
        raise ValueError('evidence needs must be distinct')
    config_revision = _config_revision(vault)
    scope = _scope(vault, scopes if scopes is not None else vault_config(vault).get('default_search_scopes') or ['.'])
    contract = {'limit': limit, 'scope': copy.deepcopy(scope), 'config_sha256': config_revision, 'max_followups': MAX_FOLLOWUPS}
    if policy is not None:
        contract['faq_policy'] = copy.deepcopy(policy)
    first = _pass(vault, question, ops, contract, 0, 'baseline', None, [])
    trace = _seal({'version': 2 if policy is not None else 1, 'mode': 'bounded_lookup_trace', 'vault': str(Path(vault).resolve()),
                   'original_question': question, 'evidence_needs': [{'id': 'N' + str(i), 'description': n} for i, n in enumerate(needs, 1)],
                   'evidence_review': 'not_performed_by_helper', 'search_contract': contract,
                   'passes': [first], 'remaining_followups': MAX_FOLLOWUPS})
    return validate(vault, trace)


def followup(vault, trace, query, ops, *, targets, reason, ranking='baseline'):
    validate(vault, trace)
    if not trace['remaining_followups']:
        raise ValueError('two follow-ups already used; report unresolved evidence needs')
    _text(query, 'follow-up query', 4000)
    _text(reason, 'follow-up reason')
    _targets(targets, trace['evidence_needs'])
    if ranking not in {'baseline', 'title-aware'}:
        raise ValueError('invalid ranking')
    if any(query.strip().casefold() == p['query'].strip().casefold() and ranking == p['ranking'] for p in trace['passes']):
        raise ValueError('duplicate query and ranking is not a purposeful follow-up')
    # Prior output is copied verbatim; never merge, rescore or mark needs fulfilled.
    result = copy.deepcopy(trace)
    result['passes'].append(_pass(vault, query, ops, trace['search_contract'], len(trace['passes']), ranking, reason, targets))
    result['remaining_followups'] -= 1
    return validate(vault, _seal(result))
