"""Read-only native runtime and package diagnostics. No installs or providers."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import sys

MAX_JSON_BYTES = 2_000_000
MAX_FILE_BYTES = 16_000_000
MAX_TOTAL_BYTES = 64_000_000


def _json(path):
    with path.open('rb') as stream:
        data = stream.read(MAX_JSON_BYTES + 1)
    if len(data) > MAX_JSON_BYTES:
        raise ValueError('diagnostic JSON exceeds read limit')
    value = json.loads(data.decode('utf-8-sig'))
    if not isinstance(value, dict):
        raise ValueError('diagnostic JSON must be an object')
    return value


def package_status(package):
    package = Path(package).resolve()
    result = {'path': str(package), 'ok': False, 'checked': 0, 'issues': []}
    try:
        manifest = _json(package / 'CODEX-MANIFEST.json')
        provenance = _json(package / 'UPSTREAM.json')
        files = manifest.get('files')
        if not isinstance(files, dict) or not files or len(files) > 4096:
            raise ValueError('invalid managed-file inventory')
        result['revision'] = manifest.get('revision')
        if result['revision'] != provenance.get('local_revision'):
            result['issues'].append({'state': 'revision_mismatch'})
        total = 0
        for rel, expected in files.items():
            pure = PurePosixPath(rel)
            if (not rel or pure.is_absolute() or '..' in pure.parts or '\\' in rel
                    or ':' in pure.parts[0] or not isinstance(expected, str)
                    or not re.fullmatch(r'[0-9a-f]{64}', expected)):
                result['issues'].append({'path': rel, 'state': 'invalid_entry'})
                continue
            target = package / rel
            if not target.resolve().is_relative_to(package):
                result['issues'].append({'path': rel, 'state': 'outside_package'})
                continue
            try:
                budget = min(MAX_FILE_BYTES, MAX_TOTAL_BYTES - total)
                with target.open('rb') as stream:
                    data = stream.read(budget + 1)
                total += len(data)
                if len(data) > budget:
                    result['issues'].append({'path': rel, 'state': 'read_limit'})
                    break
                result['checked'] += 1
                if hashlib.sha256(data).hexdigest() != expected:
                    result['issues'].append({'path': rel, 'state': 'hash_mismatch'})
            except OSError as exc:
                result['issues'].append({'path': rel, 'state': type(exc).__name__})
        result['expected'] = len(files)
        result['ok'] = not result['issues'] and result['checked'] == len(files)
    except (OSError, ValueError, TypeError, KeyError, IndexError, RuntimeError) as exc:
        result['issues'].append({'state': 'invalid_inventory', 'error_type': type(exc).__name__})
    return result


def inspect(vault, *, core=None, media=False):
    core = Path(core or Path(__file__).resolve().parents[1]).resolve()
    package = core.parents[1]
    inventory = package_status(package)
    dependencies = {name: importlib.util.find_spec(name) is not None for name in ('yaml', 'dotenv')}
    result = {'mode': 'read-only', 'runtime': {'executable': sys.executable,
              'python': platform.python_version(), 'machine': platform.machine(),
              'system': platform.system(), 'core': str(core)},
              'package': inventory, 'dependencies': dependencies,
              'vault': {'path': str(vault), 'exists': Path(vault).is_dir()},
              'optional_media': {'requested': media}, 'launcher': {'state': 'not_configured'},
              'network_called': False, 'contents_returned': False}
    config_ok = True
    try:
        config = _json(package / 'runtime-config.json')
        if config.get('version') != 1:
            raise ValueError('unsupported runtime configuration')
        configured_python = Path(config['python_path'])
        result['runtime']['configured_interpreter'] = str(configured_python)
        result['runtime']['interpreter_available'] = os.access(configured_python, os.X_OK)
        result['runtime']['interpreter_matches'] = (configured_python.exists()
            and Path(sys.executable).exists() and configured_python.samefile(sys.executable))
        config_ok = result['runtime']['interpreter_available'] and result['runtime']['interpreter_matches']
        provenance = _json(package / 'UPSTREAM.json')
        if package != Path(provenance['install_path']).resolve():
            result['launcher'] = {'state': 'candidate_not_installed'}
        elif config.get('launcher_path'):
            launcher = Path(config['launcher_path'])
            expected = (package / 'bin/kb').read_bytes()
            with launcher.open('rb') as stream:
                actual = stream.read(len(expected) + 1)
            ok = actual == expected and os.access(launcher, os.X_OK)
            result['launcher'] = {'path': str(launcher), 'state': 'ok' if ok else 'mismatch_or_not_executable'}
            config_ok = config_ok and ok
    except (OSError, ValueError, TypeError, KeyError) as exc:
        config_ok = False
        result['runtime']['configuration_error'] = type(exc).__name__
    media_ok = True
    if media:
        binaries = {name: shutil.which(name) for name in ('ffmpeg', 'ffprobe', 'yt-dlp')}
        media_ok = all(binaries.values())
        result['optional_media'].update(binaries=binaries, available=media_ok)
    result['ok'] = inventory['ok'] and config_ok and all(dependencies.values()) and result['vault']['exists'] and media_ok
    result['note'] = ('Read-only checks of package bytes, interpreter and selected dependencies. '
                      'No filesystem writes, environment dump, provider calls or automatic setup. '
                      'This does not certify source truth, external services or write permissions.')
    return result
