"""Revision-bound navigation for a dated question. It never decides a business outcome."""
from __future__ import annotations

import json
import re
from datetime import date
from difflib import SequenceMatcher
from unicodedata import normalize

from lookup_metadata import registry
from native_read import read

CALENDAR = re.compile(r'(?<![0-9a-z])(?:(?P<year>\d{4})\s*[年./-]\s*(?P<m>\d{1,2})\s*[月./-]\s*(?P<d>\d{1,2})|(?P<month>\d{1,2})\s*月\s*(?P<day>\d{1,2}))\s*日?(?!\d)', re.I)
VERSION = re.compile(r'(?<![a-z0-9])(?:r|v)\d+(?:\.\d+)*(?![a-z0-9])', re.I)
REVIEW = re.compile(r'归档核对|归档日|核验日|复核日|更新时间|最后更新|修改时间|archive check|last updated', re.I)
REPORT = re.compile(r'报告|制度|办法|政策|规程|规则|批次|清单|纪要|report|policy|batch', re.I)
FILLER = re.compile(r'为什么|是什么|怎么|哪个|哪些|一下|那批|那次|什么|查一下|请问')
ORIGIN = {'批次日期', '报告日期', '业务日期', '建议批次日期', 'batch date', 'report date'}
EVENT = {'执行时间', '事件时间', '回读时间', '事件日期', 'event date', 'executed at'}
OBJECT = {'对象', '对象id', '对象编号', 'object', 'object id'}
ACTION = {'动作', '实际动作', '变更字段', 'action'}
STATUS = {'状态', '执行结果', '结果', 'status', 'outcome'}
IDENTITY = {'建议id', '建议编号', 'proposal id', 'recommendation id'}
SITE = {'站点', '适用站点', 'site', 'marketplace'}
EDITION = {'版本', '报告版本', 'version', 'edition'}
MAX_PAGES = 5
MAX_HINTS = 2


def folded(value):
    return normalize('NFKC', value).strip().casefold()


def days(value):
    found = []
    for m in CALENDAR.finditer(value):
        y, month, day = m['year'], int(m['m'] or m['month']), int(m['d'] or m['day'])
        try:
            date(int(y or 2000), month, day)
        except ValueError:
            continue
        found.append(f'{y + "-" if y else ""}{month:02}-{day:02}')
    return list(dict.fromkeys(found))


def check_batch(data):
    if not isinstance(data, dict) or set(data) - {'date', 'version', 'site'}:
        raise ValueError('a prior batch accepts date, version and site')
    day = data.get('date')
    if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
        raise ValueError('batch date must be YYYY-MM-DD')
    for k in ('version', 'site'):
        if k in data and (not isinstance(data[k], str) or not 1 <= len(data[k].strip()) <= 100):
            raise ValueError('invalid batch ' + k)
    return {k: v.strip() for k, v in data.items()}


def resolve(query, selected_day=None, version=None, site=None, priors=()):
    """Only a uniquely identified referent supplies implicit fields."""
    if len(priors) > 8:
        raise ValueError('at most eight prior batches')
    prior = []
    for raw in priors:
        item = check_batch(json.loads(raw) if isinstance(raw, str) else raw)
        if item not in prior:
            prior.append(item)
    literal = days(query)
    if selected_day:
        check_batch({'date': selected_day})
    years = {p['date'][:4] for p in prior}
    full = {d for d in literal if len(d) == 10}
    if selected_day:
        full.add(selected_day)
    for short in (d for d in literal if len(d) == 5):
        compatible = {d for d in full if d.endswith('-' + short)}
        if not compatible and len(years) == 1:
            year = next(iter(years))
            candidate = year + '-' + short
            try:
                date.fromisoformat(candidate)
            except ValueError:
                return {'state': 'needs_clarification', 'reason': 'invalid_inherited_date'}
            full.add(candidate)
        elif not compatible:
            return {'state': 'needs_clarification', 'reason': 'year_or_date_conflict', 'literal_dates': literal}
    if len(full) > 1:
        return {'state': 'needs_clarification', 'reason': 'multiple_dates', 'literal_dates': literal}
    day = next(iter(full), None)
    versions = set(folded(v) for v in VERSION.findall(query))
    if version:
        versions.add(folded(version))
    if len(versions) > 1:
        return {'state': 'needs_clarification', 'reason': 'multiple_versions'}
    ver = next(iter(versions), None)
    matches = [p for p in prior if (day is None or p['date'] == day)
               and (not ver or not p.get('version') or folded(p['version']) == ver)
               and (not site or not p.get('site') or folded(p['site']) == folded(site))]
    if day is None and len(matches) != 1:
        return {'state': 'needs_clarification', 'reason': 'no_unique_previous_batch', 'options': matches}
    if len(matches) > 1:
        return {'state': 'needs_clarification', 'reason': 'several_matching_batches', 'options': matches}
    inherited = matches[0] if matches else {}
    result = check_batch({k: v for k, v in {'date': day or inherited.get('date'),
                          'version': ver or inherited.get('version'), 'site': site or inherited.get('site')}.items() if v})
    return {'state': 'resolved', 'batch': result, 'origin': 'question_or_explicit_context' if literal or selected_day else 'prior_batch'}


def words(value):
    return FILLER.sub(' ', re.sub(r'[^\w\u3400-\u9fff]+', ' ', CALENDAR.sub(' ', folded(value))))[:240]


def related(query, phrase):
    # A substantial common run or several runs, measured after dates and prompt filler are removed.
    a, b = words(query), words(phrase)
    spans = [a[m.a:m.a+m.size].strip() for m in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()]
    lengths = sorted((len(s) for s in spans if len(s) >= 2 and not s.isdigit()), reverse=True)
    if not lengths or (lengths[0] < 4 and sum(lengths) < 6):
        return 0
    return lengths[0] * 2 + sum(lengths)


def visible_lines(page):
    lines = page['content'].splitlines()
    if page['truncated'] and lines and not page['content'].endswith('\n'):
        lines.pop()
    front = bool(lines and lines[0].strip() == '---')
    fence = None
    for index, line in enumerate(lines, 1):
        bare = line.strip()
        if front:
            if index > 1 and bare in ('---', '...'):
                front = False
            continue
        marker = re.match(r'^(`{3,}|~{3,})', bare)
        if marker:
            token = marker[1]
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence is None:
            yield index, bare


def unique_version(text):
    versions = {folded(v) for v in VERSION.findall(text)}
    return next(iter(versions)) if len(versions) == 1 else None


def batch_fields(day, version=None, site=None):
    return {'date': day, 'version': version, 'site': site,
            'unconfirmed': [k for k, v in [('date', day), ('version', version), ('site', site)] if not v]}


def registered_hints(vault, query, batch, literal_faq, policy, checks, in_scope):
    from knowledge_lookup import source_status
    sr = registry(vault, 'source_registry', checks)
    fq = registry(vault, 'faq_routes', checks)
    if not sr or not fq:
        return [], [{'reason': 'unavailable_registry'}]
    sources = {s['id']: s for s in sr['sources']}
    direct = {r['id'] for r in literal_faq['routes'] if r.get('usable_for_navigation')}
    choices, gaps = [], []
    phrase_budget = 2048
    for route in fq['routes']:
        exact = route['id'] in direct
        if not exact and (policy == 'exact-only' or re.search(r'不是|不含|不要|排除|除外|别查|不要找|\bexcept\b|\bexclude\b', query, re.I)):
            continue
        eligible = []
        for sid in route['sources']:
            source = sources.get(sid)
            if not source:
                continue
            title = source.get('title') or ''
            if days(title) != [batch['date']] or REVIEW.search(title):
                continue
            if batch.get('version') and folded(batch['version']) != unique_version(title):
                continue
            if batch.get('site') and folded(source.get('site') or '') != folded(batch['site']):
                continue
            if in_scope(source['path']):
                eligible.append(source)
        if not eligible:
            continue
        if exact:
            score, phrase = 10000, route['question']
        else:
            phrases = list(dict.fromkeys([route['question'], *route.get('aliases', [])]))
            if len(phrases) > phrase_budget:
                if {'reason': 'phrase_budget_reached'} not in gaps:
                    gaps.append({'reason': 'phrase_budget_reached'})
                phrases = phrases[:phrase_budget]
            phrase_budget -= len(phrases)
            score, phrase = max(((related(query, p), p) for p in phrases), default=(0, ''))
        if score:
            for src in eligible:
                choices.append((score, route['id'], src, phrase, exact))
    choices.sort(key=lambda x: -x[0])
    hints, seen = [], set()
    if len({entry[2]['id'] for entry in choices}) > MAX_HINTS:
        gaps.append({'reason': 'additional_registered_candidates'})
    for _, route_id, src, phrase, exact in choices[:8]:
        if src['id'] in seen:
            continue
        seen.add(src['id'])
        result = source_status(vault, [src['id']], checks=checks)['sources'][0]
        if result['state'] != 'unchanged':
            gaps.append({'path': src['path'], 'reason': result['state']})
            continue
        page = read(vault, src['path'], revision=src['sha256'])
        loc = src.get('line_start', 1)
        anchors = dict(visible_lines(page)) if 'content' in page else {}
        if not anchors.get(loc):
            gaps.append({'path': src['path'], 'reason': 'registered_line_unavailable'})
            continue
        parents = []
        for index, line in anchors.items():
            if index > loc:
                break
            heading = re.match(r'^(#{1,6})\s+(.+)', line)
            if heading:
                level = len(heading[1])
                parents = [(n, t) for n, t in parents if n < level]
                parents.append((level, heading[2]))
        dated_parent = next((title for _, title in reversed(parents) if days(title)), '')
        if dated_parent and (days(dated_parent) != [batch['date']] or REVIEW.search(dated_parent)):
            gaps.append({'path': src['path'], 'reason': 'registered_section_conflicts'})
            continue
        hints.append({'kind': 'literal_faq' if exact else 'registered_phrase', 'route': route_id,
                      'phrase': phrase, 'title': src.get('title'), 'path': src['path'], 'line': loc,
                      'registered_fields': batch_fields(batch['date'], unique_version(src.get('title') or ''), src.get('site')),
                      'revision': page['revision'], 'text': anchors[loc], 'source_id': src['id']})
        if len(hints) == MAX_HINTS:
            break
    return hints, gaps


def cell_map(header, row):
    def cells(line):
        return [s.strip() for s in line.strip('|').split('|')]
    keys, values = cells(header), cells(row)
    if len(keys) != len(values) or len(keys) != len(set(map(folded, keys))):
        return {}
    return dict(zip(map(folded, keys), values))


def field(row, names):
    values = [v for k, v in row.items() if k in names and v]
    return values[0] if len(values) == 1 else None


def row_matches(row, batch, role):
    if days(field(row, ORIGIN) or '') != [batch['date']]:
        return False
    for k, names in [('site', SITE), ('version', EDITION)]:
        if batch.get(k) and folded(field(row, names) or '') != folded(batch[k]):
            return False
    if role == 'execution':
        event_days = days(field(row, EVENT) or '')
        return (len(event_days) == 1 and len(event_days[0]) == 10 and event_days[0] >= batch['date']
                and all(field(row, names) for names in (IDENTITY, OBJECT, ACTION, STATUS)))
    return True


def source_anchors(page, batch, role):
    """Only explicit role-labelled sections or table columns can locate a batch."""
    lines = dict(visible_lines(page))
    header = None
    hits = []
    for i, line in lines.items():
        if line.startswith('|') and i - 1 in lines and re.fullmatch(r'\|?(?:\s*:?-{3,}:?\s*\|)+', line):
            header = (i - 1, lines[i - 1])
            continue
        if header and line.startswith('|'):
            row = cell_map(header[1], line)
            if row_matches(row, batch, role):
                hits.append({'kind': 'event_row_to_review' if role == 'execution' else 'batch_row_to_review',
                             'line': i, 'text': line, 'header_line': header[0], 'header': header[1],
                             'source_fields': batch_fields(batch['date'], field(row, EDITION), field(row, SITE))})
        else:
            header = None
            if role != 'report':
                continue
            heading = re.match(r'^#{1,6}\s+(.+)', line)
            labeled = re.match(r'^(?:[-*]\s+)?(?:报告日期|批次日期|业务日期|report date|batch date)\s*[:：]\s*(.+)', line, re.I)
            if not (heading or labeled) or REVIEW.search(line) or days(line) != [batch['date']]:
                continue
            if heading and not REPORT.search(line):
                continue
            if batch.get('version') and folded(batch['version']) != unique_version(line):
                continue
            if batch.get('site'):
                # A title may name multiple markets. Only an explicit scoped column certifies the selected one.
                continue
            hits.append({'kind': 'dated_section_to_review', 'line': i, 'text': line,
                         'source_fields': batch_fields(batch['date'], unique_version(line))})
        if len(hits) >= 4:
            break
    return hits


def navigate(vault, query, results, routes, checks, in_scope, *, role, selected_day=None, version=None, site=None, priors=(), faq_mode='configured'):
    if role not in ('report', 'execution'):
        raise ValueError('history role must be report or execution')
    context = resolve(query, selected_day, version, site, priors)
    response = {'role': role, 'context': context, 'registered_hints': [], 'source_anchors': [],
                'gaps': [], 'claim_support_verified': False, 'inspected_pages': 0}
    if context['state'] != 'resolved':
        return response
    batch = context['batch']
    if role == 'report':
        response['registered_hints'], response['gaps'] = registered_hints(vault, query, batch, routes, faq_mode, checks, in_scope)
    for result in results[:MAX_PAGES]:
        path = result['path']
        rev = result.get('revision') or result.get('source_revision')
        if not rev or result.get('read_again_required') or not in_scope(path):
            response['gaps'].append({'path': path, 'reason': 'scope_or_revision_needs_review'})
            continue
        page = read(vault, path, revision=rev)
        response['inspected_pages'] += 1
        if 'error' in page:
            response['gaps'].append({'path': path, 'reason': 'source_unreadable_or_changed'})
            continue
        local = source_anchors(page, batch, role)
        if not local:
            response['gaps'].append({'path': path, 'reason': 'no_scoped_anchor_in_checked_text'})
        for hit in local:
            response['source_anchors'].append({**hit, 'path': path, 'revision': rev})
        if page['truncated']:
            response['gaps'].append({'path': path, 'reason': 'prefix_only'})
    response['next'] = ('read_same_batch_event_and_match_object_action_as_of' if role == 'execution'
                        else 'read_original_and_check_window_edition_scope')
    return response
