"""Bounded optional metadata reads. Only lookup opts into failure isolation."""
from __future__ import annotations

import json
import re
from pathlib import Path
from vault_paths import inside, norm

MAX_METADATA_BYTES = 1_000_000
MAX_ENTRIES = 1024
MAX_LEDGER_FILES = 128
MAX_LEDGER_TOTAL_BYTES = 8_000_000
DATA_ERRORS = (OSError, ValueError, TypeError, RuntimeError)
REGISTRIES = {
    'faq_routes': ('_meta/faq-routes.json', 'routes'),
    'source_registry': ('_meta/source-registry.json', 'sources'),
    'canonical_map': ('_meta/canonical-map.json', 'entries'),
}


def read_json(vault, relative, *, max_bytes=MAX_METADATA_BYTES):
    """No default on unreadable data; caller distinguishes absence from failure."""
    path = inside(vault, relative)
    with path.open('rb') as stream:
        raw = stream.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError('optional metadata exceeds byte limit')
    return json.loads(raw.decode('utf-8-sig')), len(raw)


def strings(value, *, nonempty=False, cap=MAX_ENTRIES):
    if (not isinstance(value, list) or len(value) > cap or (nonempty and not value)
            or any(not isinstance(x, str) or not x.strip() for x in value)):
        raise ValueError('expected a bounded list of nonempty strings')


def path_field(vault, entry, field):
    value = entry.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError('invalid metadata path: ' + field)
    target = inside(vault, value)
    canonical = target.relative_to(Path(vault).resolve()).as_posix()
    if '\\' in value or norm(value) != norm(canonical):
        raise ValueError('metadata path must be canonical and use forward slashes')


def hash_field(entry, field):
    if not isinstance(entry.get(field), str) or not re.fullmatch(r'[0-9a-f]{64}', entry[field]):
        raise ValueError('invalid metadata SHA256: ' + field)


def validate_registry(vault, component, data):
    field = REGISTRIES[component][1]
    if (not isinstance(data, dict) or type(data.get('version')) is not int or data['version'] != 1
            or not isinstance(data.get(field), list) or len(data[field]) > MAX_ENTRIES):
        raise ValueError('invalid or excessive ' + component)
    seen = set()
    # Validate the entire component before using even its first entry.
    for entry in data[field]:
        if not isinstance(entry, dict):
            raise ValueError('metadata entry must be an object')
        key = entry.get('view_path' if component == 'canonical_map' else 'id')
        identity = norm(key) if component == 'canonical_map' else key
        if not isinstance(key, str) or not key.strip() or identity in seen:
            raise ValueError('invalid or duplicate metadata identity')
        seen.add(identity)
        if component == 'source_registry':
            path_field(vault, entry, 'path'); hash_field(entry, 'sha256')
            strings(entry.get('external_evidence_ids', []), cap=64)
            line = entry.get('line_start', 1)
            if type(line) is not int or line < 1:
                raise ValueError('invalid source navigation line')
        elif component == 'faq_routes':
            if not isinstance(entry.get('question'), str) or not entry['question'].strip():
                raise ValueError('invalid FAQ question')
            strings(entry.get('sources'), nonempty=True)
            strings(entry.get('aliases', []))
            groups = entry.get('match_groups', [])
            if not isinstance(groups, list) or len(groups) > MAX_ENTRIES:
                raise ValueError('invalid FAQ match groups')
            for group in groups:
                strings(group, nonempty=True)
        else:
            for prefix in ('view', 'canonical'):
                path_field(vault, entry, prefix + '_path')
                hash_field(entry, prefix + '_sha256')
    return data


def registry(vault, component, checks=None):
    if checks is not None and component in checks.cache:
        return checks.cache[component]
    relative, field = REGISTRIES[component]
    try:
        try:
            data, _ = read_json(vault, relative)
            state = 'ok'
        except FileNotFoundError:
            data, state = {'version': 1, field: []}, 'absent'
        data = validate_registry(vault, component, data)
    except DATA_ERRORS as exc:
        if checks is None:
            raise
        checks.fail(component, relative, exc)
        data = None
    else:
        if checks is not None:
            checks.components[component] = {'state': state, 'path': relative}
    if checks is not None:
        checks.cache[component] = data
    return data


class LookupChecks:
    def __init__(self):
        self.cache, self.components, self.errors = {}, {}, []
        self.components['external_evidence'] = {'state': 'not_checked', 'path': '_meta/external-evidence.json'}

    def fail(self, component, path, exc, **context):
        issue = {'component': component, 'path': path, 'error_type': type(exc).__name__,
                 'message': str(exc)[:300], **context}
        if issue not in self.errors:
            self.errors.append(issue)
        self.components[component] = {'state': 'unknown', 'path': path}

    def report(self):
        return {'state': 'degraded' if self.errors else 'ok', 'components': self.components,
                'errors': self.errors, 'claim_support_verified': False,
                'note': 'Optional metadata failures do not invalidate independently read lexical excerpts. Unknown support is not verified; scope configuration and write validation never use this fallback.'}
