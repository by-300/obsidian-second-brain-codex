"""Shared, directory-sensitive paths and read-only inventory for native helpers."""
from __future__ import annotations

from collections import defaultdict
import json
import os
from pathlib import Path, PurePosixPath
import re
import unicodedata
import yaml

from vault_scan import BASE_EXCLUDE_DIRS

SKIP = {str(s).casefold() for s in BASE_EXCLUDE_DIRS} | {
    '.git', '.obsidian', '.trash', '.venv', '.agents', '.codex', '.deps',
    '.pnpm-store', '.codex_tmp', '__pycache__', 'node_modules', '_meta',
}
FM = re.compile(r'\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)', re.S)


def norm(value):
    return unicodedata.normalize('NFC', str(value)).casefold().strip()


def inside(vault, rel):
    root = Path(vault).resolve()
    rel = str(rel).replace('\\', '/')
    if not rel or Path(rel).is_absolute() or re.match(r'^[A-Za-z]:', rel):
        raise ValueError('expected a vault-relative path')
    target = (root / rel).resolve()
    if target == root or not target.is_relative_to(root):
        raise ValueError('path is outside the vault or refers to its root')
    return target


def frontmatter(text):
    match = FM.match(text)
    if not match:
        return {}, None
    try:
        data = yaml.load(match.group(1), Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader))
        if not isinstance(data, dict):
            return {}, 'frontmatter must be a mapping'
        return data, None
    except (yaml.YAMLError, ValueError) as exc:
        return {}, 'invalid YAML frontmatter: ' + str(exc).splitlines()[0]


def vault_config(vault):
    path = inside(vault, '_meta/vault-config.json')
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or data.get('version') != 1:
        raise ValueError('invalid vault-config version')
    for field in ('default_search_scopes', 'raw_roots', 'operating_files'):
        values = data.get(field, [])
        if not isinstance(values, list) or not all(isinstance(s, str) and s for s in values):
            raise ValueError('invalid vault-config ' + field)
        for value in values:
            inside(vault, value)
    prefixes = data.get('legacy_path_prefixes', {})
    if not isinstance(prefixes, dict) or not all(isinstance(k,str) and k.endswith('/') and isinstance(v,str) for k,v in prefixes.items()):
        raise ValueError('invalid legacy path prefixes')
    for value in prefixes.values():
        if value:
            inside(vault,value.rstrip('/'))
    return data


def legacy_path(vault, value, config=None):
    config = vault_config(vault) if config is None else config
    original = str(value).replace('\\','/')
    for old,new in sorted(config.get('legacy_path_prefixes',{}).items(),key=lambda x:-len(x[0])):
        if norm(original).startswith(norm(old)):
            result = new + original[len(old):]
            target = inside(vault,result)
            if target.exists() or (target.suffix.lower() != '.md' and Path(str(target)+'.md').exists()):
                return result
    return original


def is_raw(vault, rel):
    roots = ['raw', *vault_config(vault).get('raw_roots', [])]
    # A nested raw directory carries the same source immutability contract.
    return 'raw' in [p.casefold() for p in PurePosixPath(rel).parts[:-1]] or any(
        norm(rel).startswith(norm(r).rstrip('/') + '/') for r in roots)


def mask_code(text):
    """Keep offsets and line numbers while omitting code examples."""
    blank = lambda m: re.sub(r'[^\r\n]', ' ', m.group())
    text = re.sub(r'(?ms)^\s*(`{3,}|~{3,})[^\n]*\n.*?^\s*\1[^\n]*$', blank, text)
    return re.sub(r'(`+)[^\n]*?\1', blank, text)


def markdown_destinations(text):
    """Yield (start,end,destination); inline links and reference definitions.

    Supports angle-bracket spaces, escaped delimiters and balanced parentheses.
    It is a destination scanner, not a full CommonMark renderer.
    """
    source = mask_code(text)
    starts = [m.end() for m in re.finditer(r'!?\[[^\]\n]*\]\([ \t]*', source)]
    starts += [m.end() for m in re.finditer(r'(?m)^[ \t]{0,3}\[[^\]\n]+\]:[ \t]*', source)]
    for start in sorted(set(starts)):
        if start >= len(source):
            continue
        angle = source[start] == '<'
        cursor = start + int(angle)
        begin = cursor
        depth = 0
        while cursor < len(source):
            c = source[cursor]
            if c == '\\' and cursor + 1 < len(source):
                cursor += 2
                continue
            if c in '\r\n' or (angle and c == '>'):
                break
            if not angle:
                if c.isspace() or (c == ')' and depth == 0):
                    break
                if c == '(':
                    depth += 1
                elif c == ')':
                    depth -= 1
            cursor += 1
        if cursor > begin and (not angle or (cursor < len(source) and source[cursor] == '>')):
            yield begin, cursor, text[begin:cursor]


def markdown_links(text):
    return [re.sub(r'\\([\\()<> ])', r'\1', d) for _, _, d in markdown_destinations(text)]


def inventory(vault, scopes=None):
    root = Path(vault).resolve()
    if not root.is_dir():
        raise ValueError('vault must be an existing directory')
    roots = [inside(root, scope) for scope in scopes] if scopes else [root]
    files, skipped = {}, []

    def add(path):
        rel = path.relative_to(root).as_posix()
        try:
            if not path.resolve().is_relative_to(root) or path.is_symlink():
                skipped.append({'path': rel, 'reason': 'symlink or external path'})
                return
            stat = path.stat()
            files[rel] = (stat.st_mtime_ns, stat.st_size)
        except OSError as exc:
            skipped.append({'path': rel, 'reason': type(exc).__name__})

    for start in roots:
        if not start.exists():
            skipped.append({'path': start.relative_to(root).as_posix(), 'reason': 'scope missing'})
            continue
        if start.is_file():
            add(start)
            continue
        def onerror(exc):
            skipped.append({'path': str(Path(exc.filename).relative_to(root)), 'reason': type(exc).__name__})
        for folder, dirs, names in os.walk(start, followlinks=False, onerror=onerror):
            keep = []
            for name in sorted(dirs):
                d = Path(folder) / name
                if name.casefold() in SKIP or d.is_symlink() or getattr(d, 'is_junction', lambda: False)():
                    skipped.append({'path': d.relative_to(root).as_posix(), 'reason': 'excluded directory'})
                else:
                    keep.append(name)
            dirs[:] = keep
            for name in sorted(names):
                add(Path(folder) / name)
    return files, skipped


def strip_code(text):
    text = re.sub(r'(?ms)^\s*(`{3,}|~{3,})[^\n]*\n.*?^\s*\1[^\n]*$', '', text)
    return re.sub(r'(`+)[^\n]*?\1', '', text)


def wikilinks(text):
    return re.findall(r'\[\[([^\]]+)\]\]', strip_code(text))


class VaultIndex:
    def __init__(self, vault, files=None, aliases=True):
        self.root = Path(vault).resolve()
        self.config = vault_config(self.root)
        self.files = files if files is not None else inventory(self.root)[0]
        self.paths = defaultdict(set)
        self.names = defaultdict(set)
        self.aliases = defaultdict(set)
        for rel in self.files:
            self.paths[norm(rel)].add(rel)
            self.names[norm(PurePosixPath(rel).name)].add(rel)
            if rel.lower().endswith('.md'):
                self.paths[norm(rel[:-3])].add(rel)
                self.names[norm(PurePosixPath(rel).stem)].add(rel)
                if aliases:
                    try:
                        with (self.root / rel).open(encoding='utf-8-sig') as stream:
                            fm, error = frontmatter(stream.read(65536))
                        values = fm.get('aliases', []) if not error else []
                        if isinstance(values, str):
                            values = [values]
                        if isinstance(values, list):
                            for value in values:
                                if isinstance(value, str):
                                    self.aliases[norm(value)].add(rel)
                    except (OSError, UnicodeError):
                        pass

    def resolve(self, raw, source=None):
        raw = str(raw).removeprefix('[[').removesuffix(']]')
        body = raw.split('|', 1)[0].split('#', 1)[0].strip().replace('\\', '/')
        if not body:
            return {'status': 'resolved', 'path': source} if source else {'status': 'missing', 'candidates': []}
        if body.startswith(('./', '../')) and source:
            body = (PurePosixPath(source).parent / body).as_posix()
        try:
            body = legacy_path(self.root, body, self.config)
            canonical = inside(self.root, body).relative_to(self.root).as_posix()
        except ValueError:
            return {'status': 'outside', 'candidates': []}
        qualified = '/' in body
        choices = self.paths.get(norm(canonical), set()) if qualified else (self.paths.get(norm(canonical)) or self.names.get(norm(body)) or self.aliases.get(norm(body), set()))
        # Qualified targets never fall back to another folder's basename.
        if len(choices) == 1:
            return {'status': 'resolved', 'path': next(iter(choices))}
        if len(choices) > 1:
            return {'status': 'ambiguous', 'candidates': sorted(choices)}
        directory = self.root / canonical
        if qualified and directory.is_file():
            return {'status': 'resolved', 'path': canonical}
        if directory.is_dir():
            return {'status': 'directory', 'path': canonical}
        return {'status': 'missing', 'candidates': []}
