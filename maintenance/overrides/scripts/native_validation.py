"""Shared structure validation. Source support remains an explicit reading task."""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path
from urllib.parse import unquote
import re

from vault_paths import inside, frontmatter, FM, VaultIndex, wikilinks, markdown_links, is_raw, vault_config
from link_graph import EDGE_INVERSE

STATES = {
    'project': ['active', 'planning', 'completed', 'archived', 'on-hold', 'paused', 'idea'],
    'idea': ['captured', 'exploring', 'graduated', 'shelved'],
    'task': ['todo', 'in-progress', 'done', 'waiting', 'cancelled'],
    'adr': ['proposed', 'accepted', 'superseded', 'deprecated'],
    'conflict': ['open', 'resolved'],
    'goal': ['active', 'completed', 'paused', 'abandoned'],
}
KNOWN = set(STATES) | set('wiki knowledge daily person decision devlog log review source redirect research research-deep research-notebooklm x-read x-pulse youtube podcast learnings-review brainstorm synthesis emerge connect challenge distillation agenda-snapshot meeting recurring-task architecture-overview architecture-module entity concept finance health content reading-queue permanent-note index faq ontology'.split())
TYPE_TAGS = {'architecture-overview': ['architecture'], 'architecture-module': ['architecture'],
             'agenda-snapshot': ['agenda', 'calendar'], 'devlog': ['dev-log', 'log']}


def rules(vault):
    config = Path(vault) / '_meta' / 'validation-rules.json'
    result = {'states': dict(STATES), 'types': set(KNOWN), 'type_tags': dict(TYPE_TAGS), 'relations': set(EDGE_INVERSE), 'confidence_values': {'stated','high','medium','speculation'}}
    if not config.exists():
        return result
    if not config.resolve().is_relative_to(Path(vault).resolve()):
        raise ValueError('validation rules outside vault')
    data = json.loads(config.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or set(data) - {'states', 'types', 'type_tags', 'relations', 'confidence_values'}:
        raise ValueError('invalid validation-rules keys')
    for field in ('types', 'relations', 'confidence_values'):
        values = data.get(field, [])
        if not isinstance(values, list) or not all(isinstance(x, str) for x in values):
            raise ValueError(field + ' must be a string list')
        result[field].update(values)
    for field in ('states', 'type_tags'):
        values = data.get(field, {})
        if not isinstance(values, dict):
            raise ValueError(field + ' must be an object')
        for key, extra in values.items():
            if not isinstance(extra, list) or not all(isinstance(x, str) for x in extra):
                raise ValueError(field + ' values must be string lists')
            result[field][key] = list(dict.fromkeys(result[field].get(key, []) + extra))
            result['types'].add(key)
    return result


def validate(vault, rel, ops, index=None):
    root = Path(vault).resolve()
    issues, warnings = [], []
    try:
        target = inside(root, rel)
        rel = target.relative_to(root).as_posix()
        if not target.is_file():
            raise ValueError('file not found')
        if target.suffix.lower() != '.md':
            raise ValueError('only Markdown structure is checked')
        text = target.read_text(encoding='utf-8-sig')
    except (ValueError, OSError, UnicodeError) as exc:
        return {'path': str(rel), 'ok': False, 'issues': [str(exc)], 'warnings': []}
    parts = Path(rel).parts
    first = parts[0].lower()
    fm, error = frontmatter(text)
    try:
        config = vault_config(root)
        raw = is_raw(root, rel)
    except (OSError, ValueError) as exc:
        return {'path': rel, 'ok': False, 'issues': [str(exc)], 'warnings': []}
    if raw:
        return {'path': rel, 'ok': True, 'issues': [], 'warnings': [],
                'exempt': 'immutable original; schema and links not checked', 'source_support_checked': False}
    exempt = set(ops._VALIDATION_EXEMPT_ROOT_FILES) | {'AGENTS.override.md'}
    if ((len(parts) == 1 and target.name in exempt) or first in {'templates', 'boards', '_meta'}
        or ops._is_daily_operation_log(rel) or (not error and fm.get('kanban-plugin') == 'board')
        or rel in config.get('operating_files', [])):
        return {'path': rel, 'ok': True, 'issues': [], 'warnings': [], 'exempt': 'operating surface'}
    if error or not FM.match(text):
        return {'path': rel, 'ok': False, 'issues': [error or 'missing frontmatter'], 'warnings': []}
    try:
        policy = rules(root)
    except (OSError, ValueError) as exc:
        return {'path': rel, 'ok': False, 'issues': ['invalid validation rules: ' + str(exc)], 'warnings': []}
    kind = fm.get('type')
    if not isinstance(kind, str) or not kind.strip():
        issues.append('type must be a nonempty string')
        kind = ''
    elif kind not in policy['types']:
        warnings.append('custom type is not registered: ' + kind)
    for field in ('date', 'created', 'updated', 'due', 'period-start', 'period-end', 'last-interaction'):
        # Existing wiki articles may carry only an updated date; do not invent creation dates.
        if field == 'date' and not fm.get('date') and (fm.get('created') or (kind in {'wiki','index'} and fm.get('updated'))):
            continue
        if field != 'date' and not fm.get(field):
            continue
        value = str(fm.get(field, ''))
        try:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                raise ValueError()
            date.fromisoformat(value)
        except ValueError:
            issues.append(field + ' must be a valid YYYY-MM-DD')
    tags = fm.get('tags')
    if not isinstance(tags, list) or not tags or not all(isinstance(t, str) and t.strip() for t in tags):
        issues.append('tags must be a nonempty list of strings')
    elif kind and not (set(tags) & {kind, *policy['type_tags'].get(kind, [])} or (kind == 'wiki' and any(t.startswith('wiki/') for t in tags))):
        issues.append('tags must include the note type or its documented equivalent: ' + kind)
    if fm.get('ai-first', fm.get('ai_first')) is not True:
        issues.append('ai-first must be true')
    if 'ai-first' in fm and 'ai_first' in fm and fm['ai-first'] != fm['ai_first']:
        issues.append('ai-first and ai_first conflict')
    if kind in policy['states'] and 'status' in fm and fm['status'] not in policy['states'][kind]:
        issues.append('invalid status for ' + kind + ': ' + str(fm['status']))
    if 'confidence' in fm and fm['confidence'] not in policy['confidence_values']:
        issues.append('invalid confidence value')
    capture = kind == 'idea' and fm.get('status') == 'captured'
    if not (raw or capture or kind == 'redirect'):
        preamble = ops._PREAMBLE_RE.search(text)
        if not preamble:
            issues.append('missing future-agent preamble')
        else:
            following = text[preamble.end():].lstrip('\r\n')
            if not following or following.startswith('#') or not following.splitlines()[0].lstrip('>').strip():
                issues.append('future-agent preamble is empty')
    if raw:
        return {'path': rel, 'ok': not issues, 'issues': issues, 'warnings': warnings, 'source_support_checked': False}
    index = index or VaultIndex(root)
    for link in dict.fromkeys(wikilinks(text)):
        hit = index.resolve(link, rel)
        if hit['status'] not in ('resolved', 'directory'):
            issues.append(hit['status'] + ' wikilink: [[' + link + ']]' + (': ' + ', '.join(hit.get('candidates', [])) if hit.get('candidates') else ''))
    # Standard Markdown destinations are relative to the containing note.
    for destination in markdown_links(text):
        destination = unquote(destination.strip('<>').split('#', 1)[0])
        if not destination or re.match(r'^[A-Za-z][A-Za-z0-9+.-]*:', destination):
            continue
        try:
            target = inside(root, (Path(rel).parent / destination).as_posix())
            if not target.exists():
                issues.append('missing Markdown link: ' + destination)
        except ValueError:
            issues.append('outside Markdown link: ' + destination)
    relations = fm.get('relations', {})
    if not isinstance(relations, dict):
        issues.append('relations must be a mapping')
        relations = {}
    for key in ('supersedes', 'superseded_by'):
        if key in fm:
            relations = {**relations, key: fm[key]}
    for relation, targets in relations.items():
        if relation not in policy['relations']:
            issues.append('unknown relation type: ' + str(relation))
        targets = [targets] if isinstance(targets, str) else targets
        if not isinstance(targets, list) or not all(isinstance(t, str) and re.fullmatch(r'\[\[.+\]\]', t) for t in targets):
            issues.append('relation targets must be wikilinks: ' + str(relation))
            continue
        for t in targets:
            if index.resolve(t, rel).get('path') == rel:
                warnings.append('self relation: ' + str(relation))
    if kind == 'redirect':
        redirect = fm.get('redirects_to')
        if not isinstance(redirect, str) or not re.fullmatch(r'\[\[.+\]\]', redirect):
            issues.append('redirects_to must be a wikilink')
        elif index.resolve(redirect, rel).get('path') == rel:
            issues.append('redirect cannot point to itself')
    return {'path': rel, 'ok': not issues, 'issues': list(dict.fromkeys(issues)),
            'warnings': list(dict.fromkeys(warnings)), 'source_support_checked': False}
