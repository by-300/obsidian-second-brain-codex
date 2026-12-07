"""Explicit file plans with hashes, durable receipts, cooperative locking and recovery.

A plan describes effects; it is not proof of human authorization. The caller must
obtain the authorization required by the owner policy before apply/rollback.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
import unicodedata
import uuid
import tempfile

from vault_paths import inside, is_raw


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def file_mode(path):
    return stat.S_IMODE(path.stat().st_mode) if path.is_file() else None


def _claim_target(root, path, names, identities):
    """Reject equivalent spellings and existing aliases before any write."""
    rel = path.relative_to(root).as_posix()
    key = unicodedata.normalize('NFC', rel).casefold()
    if key in names or key.startswith('_meta/operations/') or path.is_dir():
        raise ValueError('duplicate, reserved or directory target: ' + rel)
    names.add(key)
    if path.exists():
        info = path.stat()
        identity = (info.st_dev, info.st_ino)
        if identity in identities:
            raise ValueError('duplicate physical target: ' + rel)
        identities.add(identity)
    return rel


def _matches(path, item, phase):
    if file_hash(path) != item[phase + '_sha256']:
        return False
    # Old version-1 plans have no permission snapshots and remain readable.
    return phase + '_mode' not in item or file_mode(path) == item[phase + '_mode']


def atomic_write(path, data, *, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    keep_mode = file_mode(path) if mode is None else mode
    if keep_mode is None:
        keep_mode = 0o600  # Preserve the existing private-new-file default.
    fd, name = tempfile.mkstemp(dir=str(path.parent), prefix='.sb-', suffix='.tmp')
    temp = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.chmod(temp, keep_mode)
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def make_plan(vault, changes, guards=None):
    root = Path(vault).resolve()
    if not root.is_dir() or not isinstance(changes, list):
        raise ValueError('existing vault and changes list required')
    items, seen, identities = [], set(), set()
    for change in changes:
        if not isinstance(change, dict) or set(change) - {'path', 'content', 'source_file', 'delete', 'expected_sha256'}:
            raise ValueError('unsupported change fields')
        path = inside(root, change['path'])
        rel = _claim_target(root, path, seen, identities)
        before = file_hash(path)
        before_mode = file_mode(path)
        if 'expected_sha256' in change and change['expected_sha256'] != before:
            raise ValueError('target changed before planning: ' + rel)
        modes = int('content' in change) + int('source_file' in change) + int(change.get('delete') is True)
        if modes != 1:
            raise ValueError('choose exactly one of content, source_file or delete')
        if change.get('delete') is True:
            data, after, action = None, None, 'delete'
        else:
            data = Path(change['source_file']).read_bytes() if 'source_file' in change else change['content'].encode('utf-8')
            after, action = digest(data), 'write'
        if before == after:
            continue
        if is_raw(root, rel) and before is not None:
            raise ValueError('raw sources are immutable; create a new source version: ' + rel)
        item = {'path': rel, 'action': action, 'before_sha256': before, 'after_sha256': after,
                'data_base64': base64.b64encode(data).decode('ascii') if data is not None else None}
        if os.name != 'nt':
            item.update(before_mode=before_mode,
                        after_mode=(before_mode if before_mode is not None else 0o600) if action == 'write' else None)
        items.append(item)
    operation_id = uuid.uuid4().hex
    area = '_meta/operations/' + operation_id
    plan = {'version': 1, 'id': operation_id, 'vault': str(root), 'changes': items, 'guards': guards or [],
            'receipt_directory': area, 'auxiliary_paths': ['_meta/operations/.writer.lock', area + '/plan.json', area + '/receipt.json'] + [area + '/before-' + str(i) + '.bin' for i, x in enumerate(items) if x['before_sha256'] is not None]}
    plan['sha256'] = digest(canonical(plan))
    return plan


def validate_plan(plan):
    if not isinstance(plan, dict) or plan.get('version') != 1 or not isinstance(plan.get('id'), str):
        raise ValueError('unsupported plan')
    if len(plan['id']) != 32 or any(c not in '0123456789abcdef' for c in plan['id']):
        raise ValueError('invalid operation id')
    content = {k: v for k, v in plan.items() if k != 'sha256'}
    if digest(canonical(content)) != plan.get('sha256'):
        raise ValueError('plan content changed; prepare/review a new plan')
    root = Path(plan['vault']).resolve()
    if not root.is_dir() or str(root) != plan['vault']:
        raise ValueError('vault identity changed')
    area = '_meta/operations/' + plan['id']
    if plan.get('receipt_directory') != area:
        raise ValueError('invalid receipt directory')
    expected_aux = ['_meta/operations/.writer.lock', area + '/plan.json', area + '/receipt.json']
    seen, identities = set(), set()
    for i, item in enumerate(plan['changes']):
        path = inside(root, item['path'])
        rel = _claim_target(root, path, seen, identities)
        if rel != item['path']:
            raise ValueError('invalid or duplicate target')
        if ('before_mode' in item) != ('after_mode' in item):
            raise ValueError('incomplete permission snapshot')
        if 'before_mode' in item:
            for phase in ('before', 'after'):
                mode = item[phase + '_mode']
                if item[phase + '_sha256'] is None:
                    if mode is not None:
                        raise ValueError('absent target cannot have a permission mode')
                elif type(mode) is not int or not 0 <= mode <= 0o7777:
                    raise ValueError('invalid permission mode')
            expected_mode = item['before_mode'] if item['before_mode'] is not None else 0o600
            if item['action'] == 'write' and item['after_mode'] != expected_mode:
                raise ValueError('batch writes must preserve existing permissions')
        if is_raw(root, rel) and item['before_sha256'] is not None:
            raise ValueError('raw sources are immutable')
        if item['action'] == 'write':
            data = base64.b64decode(item['data_base64'], validate=True)
            if digest(data) != item['after_sha256']:
                raise ValueError('invalid payload hash')
        elif item['action'] != 'delete' or item['data_base64'] is not None or item['after_sha256'] is not None:
            raise ValueError('invalid action')
        if item['before_sha256'] is not None:
            expected_aux.append(area + '/before-' + str(i) + '.bin')
    if plan['auxiliary_paths'] != expected_aux:
        raise ValueError('auxiliary effects do not match plan')
    for rel in expected_aux:
        inside(root, rel)
    for guard in plan.get('guards', []):
        if set(guard) != {'path', 'sha256'} or not Path(guard['path']).is_absolute() or not isinstance(guard['sha256'], str):
            raise ValueError('invalid read precondition')
    return root


def _check_guards(plan):
    for guard in plan.get('guards', []):
        if file_hash(Path(guard['path'])) != guard['sha256']:
            raise ValueError('source or output changed after planning: ' + guard['path'])


@contextmanager
def writer_lock(root):
    path = inside(root, '_meta/operations/.writer.lock')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as stream:
        if path.stat().st_size == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError('another batch writer is active') from exc
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def _receipt(root, plan):
    folder = inside(root, plan['receipt_directory'])
    receipt_path = folder / 'receipt.json'
    if receipt_path.exists():
        saved_plan = json.loads((folder / 'plan.json').read_text(encoding='utf-8'))
        if saved_plan != plan:
            raise ValueError('operation id already belongs to another plan')
        return folder, json.loads(receipt_path.read_text(encoding='utf-8'))
    return folder, None


def _save_receipt(folder, receipt):
    atomic_write(folder / 'receipt.json', canonical(receipt))


def apply(plan):
    root = validate_plan(plan)
    _check_guards(plan)
    if not plan['changes']:
        return {'id': plan['id'], 'state': 'complete', 'completed': [], 'remaining': [], 'no_op': True}
    # Fail stale plans before even creating the operation metadata directory.
    folder, prior = _receipt(root, plan)
    for item in plan['changes']:
        target = inside(root, item['path'])
        if not (_matches(target, item, 'before') or (prior and _matches(target, item, 'after'))):
            raise ValueError('target changed: ' + item['path'])
    with writer_lock(root):
        _check_guards(plan)
        folder, receipt = _receipt(root, plan)
        if receipt and receipt['state'] in {'rolling_back', 'rolled_back'}:
            raise ValueError('operation is being or was rolled back; make a new plan')
        if receipt and receipt['state'] == 'complete':
            if any(not _matches(inside(root, x['path']), x, 'after') for x in plan['changes']):
                raise ValueError('completed operation has later edits; refusing replay')
            return receipt
        if receipt is None:
            for item in plan['changes']:
                if not _matches(inside(root, item['path']), item, 'before'):
                    raise ValueError('target changed while waiting for writer: ' + item['path'])
            folder.mkdir(parents=True, exist_ok=True)
            saved = folder / 'plan.json'
            if saved.exists() and json.loads(saved.read_text(encoding='utf-8')) != plan:
                raise ValueError('operation id collision')
            atomic_write(saved, canonical(plan))
            for i, item in enumerate(plan['changes']):
                if item['before_sha256'] is not None:
                    data = inside(root, item['path']).read_bytes()
                    if digest(data) != item['before_sha256'] or not _matches(inside(root, item['path']), item, 'before'):
                        raise ValueError('target changed during snapshot: ' + item['path'])
                    atomic_write(folder / ('before-' + str(i) + '.bin'), data)
            receipt = {'id': plan['id'], 'plan_sha256': plan['sha256'], 'state': 'prepared', 'completed': [], 'remaining': [x['path'] for x in plan['changes']]}
            _save_receipt(folder, receipt)
        try:
            for item in plan['changes']:
                _check_guards(plan)
                target = inside(root, item['path'])
                if not _matches(target, item, 'after'):
                    if not _matches(target, item, 'before'):
                        raise ValueError('target changed before write: ' + item['path'])
                    receipt['state'] = 'applying'
                    receipt['in_flight'] = item['path']
                    _save_receipt(folder, receipt)
                    if item['action'] == 'delete':
                        target.unlink()
                    else:
                        atomic_write(target, base64.b64decode(item['data_base64'], validate=True))
                    if not _matches(target, item, 'after'):
                        raise ValueError('post-write hash mismatch: ' + item['path'])
                if item['path'] not in receipt['completed']:
                    receipt['completed'].append(item['path'])
                receipt['remaining'] = [x['path'] for x in plan['changes'] if x['path'] not in receipt['completed']]
                receipt.pop('in_flight', None)
                receipt.pop('error', None)
                _save_receipt(folder, receipt)
            receipt['state'] = 'complete'
            _save_receipt(folder, receipt)
            return receipt
        except Exception as exc:
            receipt['state'] = 'partial'
            receipt['error'] = type(exc).__name__ + ': ' + str(exc)
            _save_receipt(folder, receipt)
            raise


def rollback(plan):
    root = validate_plan(plan)
    folder, receipt = _receipt(root, plan)
    if receipt is None:
        raise ValueError('no execution receipt to recover')
    with writer_lock(root):
        folder, receipt = _receipt(root, plan)
        if receipt['state'] == 'rolled_back':
            if any(not _matches(inside(root, x['path']), x, 'before') for x in plan['changes']):
                raise ValueError('rolled-back files have later edits')
            return receipt
        # Check the entire batch before restoring any target.
        for i, item in enumerate(plan['changes']):
            target = inside(root, item['path'])
            if not (_matches(target, item, 'before') or _matches(target, item, 'after')):
                raise ValueError('later edits prevent recovery: ' + item['path'])
            if item['before_sha256'] is not None and file_hash(folder / ('before-' + str(i) + '.bin')) != item['before_sha256']:
                raise ValueError('missing or changed recovery snapshot: ' + item['path'])
        receipt['state'] = 'rolling_back'
        _save_receipt(folder, receipt)
        for i, item in reversed(list(enumerate(plan['changes']))):
            target = inside(root, item['path'])
            if _matches(target, item, 'before'):
                continue
            if not _matches(target, item, 'after'):
                raise ValueError('target changed during recovery: ' + item['path'])
            if item['before_sha256'] is None:
                target.unlink()
            else:
                atomic_write(target, (folder / ('before-' + str(i) + '.bin')).read_bytes(), mode=item.get('before_mode'))
            if not _matches(target, item, 'before'):
                raise ValueError('post-recovery state mismatch: ' + item['path'])
        receipt.update(state='rolled_back', restored=[x['path'] for x in plan['changes']])
        receipt.pop('error', None)
        _save_receipt(folder, receipt)
        return receipt
