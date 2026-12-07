"""Read-only ingest preparation and explicit ledger plans; never fetches a URL."""
from __future__ import annotations

import hashlib
import json
import re
from urllib.parse import unquote
from pathlib import Path

from vault_batch import digest, file_hash, make_plan
from vault_paths import inside, inventory, VaultIndex, wikilinks, markdown_links, mask_code, is_raw


def prepare(vault, source, source_id=None, *, goal=None, table=None, sheet=None, area=None, pages=None, raw_dir=None, derived_dir=None, refresh=False):
    root, source = Path(vault).resolve(), Path(source).resolve()
    options = (table, sheet, area, pages, raw_dir, derived_dir)
    if not goal and (refresh or any(v is not None for v in options)):
        raise ValueError('selected scope or paths require an ingest goal')
    if goal and source.is_dir():
        from ingest_coverage import folder
        if source_id or any(v is not None for v in (table, sheet, area, pages)):
            raise ValueError('folder items use their own identity and a whole-file goal')
        return folder(root, source, goal, raw_dir, derived_dir, refresh)
    if not source.is_file():
        raise ValueError('a local source file is required; acquire remote material first')
    identity = source_id or source.as_uri()
    key = hashlib.sha256(identity.encode()).hexdigest()
    ledger_rel = '_meta/sources/' + key + '.json'
    ledger_path = inside(root, ledger_rel)
    raw_hash = file_hash(source)
    ledger_hash = file_hash(ledger_path)
    ledger = json.loads(ledger_path.read_text(encoding='utf-8')) if ledger_path.exists() else {'source_id': identity, 'versions': []}
    if ledger.get('source_id') != identity or not isinstance(ledger.get('versions'), list):
        raise ValueError('invalid source ledger')
    same = [v for v in ledger['versions'] if v.get('raw_sha256') == raw_hash]
    def covers_default(version):
        if 'coverage' not in version:
            return True
        from coverage_support import stored_coverage
        try:
            return stored_coverage(version)['request']['goal'] == 'full'
        except ValueError:
            return False

    reused = None
    if not goal:
        reused = next((v for v in reversed(same) if v.get('completeness') == 'complete'
                       and covers_default(v)
                       and v.get('outputs') and all(file_hash(inside(root, o['path'])) == o['sha256']
                                                   for o in v['outputs'])), None)
    prepared = {'version': 1, 'source_id': identity, 'source_file': str(source), 'raw_sha256': raw_hash,
            'ledger_path': ledger_rel, 'ledger_sha256': ledger_hash,
            'status': 'already_processed' if reused else ('resume_or_reprocess' if same else 'new_version'),
            'previous_versions': len(ledger['versions']), 'existing_outputs': reused['outputs'] if reused else [],
            'note': 'Processing completeness is not a truth or source-support assessment.'}

    if goal:
        from ingest_coverage import attach, request_for
        request = request_for(goal, source.suffix.lower(), table=table, sheet=sheet, area=area, pages=pages)
        return attach(root, prepared, ledger, request, raw_dir, derived_dir, refresh)
    return prepared


def finalize_plan(vault, prepared, outputs, completeness, extracted_text=None, stage='processed', failure_reason=None):
    root = Path(vault).resolve()
    if completeness not in ('complete', 'partial') or not outputs:
        raise ValueError('complete/partial and at least one actual output required')
    if not isinstance(stage, str) or not stage.strip():
        raise ValueError('processing stage must be a nonempty string')
    if completeness == 'complete' and failure_reason:
        raise ValueError('complete processing cannot have an unresolved failure reason')
    source = Path(prepared['source_file'])
    if file_hash(source) != prepared['raw_sha256']:
        raise ValueError('source changed during processing; prepare its new version')
    key = hashlib.sha256(prepared['source_id'].encode()).hexdigest()
    if prepared['ledger_path'] != '_meta/sources/' + key + '.json':
        raise ValueError('source ledger identity mismatch')
    ledger_path = inside(root, prepared['ledger_path'])
    if file_hash(ledger_path) != prepared['ledger_sha256']:
        raise ValueError('source ledger changed; prepare again')
    scoped = prepared.get('version') == 2
    if prepared.get('version', 1) not in (1, 2) or (not scoped and 'coverage_schema' in prepared):
        raise ValueError('unrecognized ingest descriptor')
    expected = {}
    if scoped:
        from ingest_coverage import cover_summary, verify_final
        expected = verify_final(root, prepared, outputs, completeness)
        if stage == 'processed' and prepared['request']['goal'] == 'archive':
            stage = 'archived'
        if completeness == 'partial' and not failure_reason:
            failure_reason = 'scope incomplete: ' + ', '.join(g['reason'] for g in prepared['preview']['gaps'][:4])
    entries, guards = [], [{'path': str(source), 'sha256': prepared['raw_sha256']}]
    for rel in dict.fromkeys(outputs):
        path = inside(root, rel)
        if path == ledger_path or path.relative_to(root).as_posix().startswith('_meta/'):
            raise ValueError('a ledger is not a knowledge output')
        sha = file_hash(path)
        if sha is None:
            raise ValueError('output missing: ' + str(rel))
        relative = path.relative_to(root).as_posix()
        if scoped and expected.get(relative) != sha:
            raise ValueError('output changed during registration: ' + relative)
        entries.append({'path': relative, 'sha256': sha})
        guards.append({'path': str(path), 'sha256': sha})
    ledger = json.loads(ledger_path.read_text(encoding='utf-8')) if ledger_path.exists() else {'source_id': prepared['source_id'], 'versions': []}
    version = {'raw_sha256': prepared['raw_sha256'], 'completeness': completeness, 'stage': stage, 'failure_reason': failure_reason, 'outputs': entries}
    if scoped:
        version['coverage'] = cover_summary(prepared)
    if extracted_text is not None:
        path = Path(extracted_text).resolve()
        text = path.read_text(encoding='utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
        version['text_sha256_lf'] = digest(text.encode('utf-8'))
        guards.append({'path': str(path), 'sha256': file_hash(path)})
    if version not in ledger['versions']:
        ledger['versions'].append(version)
    return make_plan(root, [{'path': prepared['ledger_path'], 'content': json.dumps(ledger, ensure_ascii=False, indent=2) + '\n', 'expected_sha256': prepared['ledger_sha256']}], guards=guards)


def impact(vault, source, scopes=None):
    root = Path(vault).resolve()
    files, skipped = inventory(root, scopes)
    index = VaultIndex(root)
    target = index.resolve(source).get('path')
    hits, unreadable = [], []
    for rel in sorted(files):
        if not rel.lower().endswith('.md') or rel == target or is_raw(root, rel):
            continue
        try:
            text = (root / rel).read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError):
            unreadable.append(rel)
            continue
        for number, line in enumerate(mask_code(text).splitlines(), 1):
            matched = any(index.resolve(link, rel).get('path') == target for link in wikilinks(line)) if target else False
            if target and not matched:
                for destination in markdown_links(line):
                    destination = unquote(destination.strip('<>').split('#', 1)[0])
                    if not destination or re.match(r'^[A-Za-z][A-Za-z0-9+.-]*:', destination):
                        continue
                    try:
                        linked = inside(root, (Path(rel).parent / destination).as_posix())
                        matched = linked.relative_to(root).as_posix().casefold() == target.casefold()
                    except ValueError:
                        continue
                    if matched:
                        break
            if matched or (not target and source in line):
                hits.append({'path': rel, 'line': number, 'excerpt': line[:600], 'reason': 'source reference; requires support review'})
    return {'mode': 'read-only', 'source': source, 'affected_references': hits, 'unreadable': unreadable, 'excluded': skipped,
            'note': 'A reference identifies a review candidate, not proof that its conclusion changed.'}
