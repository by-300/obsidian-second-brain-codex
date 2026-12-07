"""A page and its revision refer to the same original byte snapshot."""
from __future__ import annotations

import hashlib
from pathlib import Path
from vault_paths import inside, legacy_path


def excerpt_fields(text, *, offset=0, limit=600, revision):
    """Locate an excerpt in normalized text whose original bytes were hashed.

    Offsets count Unicode characters, not bytes or UTF-16 code units. The end
    offset is exclusive; line numbers are one-based and inclusive. A trailing
    newline belongs to its preceding line, not an extra unquoted next line.
    """
    if type(offset) is not int or not 0 <= offset <= len(text) or type(limit) is not int or limit < 1:
        raise ValueError('invalid excerpt offset or limit')
    snippet = text[offset:offset + limit]
    first = text.count('\n', 0, offset) + 1 if snippet else None
    last = first + snippet.count('\n') - int(snippet.endswith('\n')) if snippet else None
    return {'snippet': snippet, 'snippet_offset': offset,
            'snippet_end_offset': offset + len(snippet),
            'line_start': first, 'line_end': last, 'revision': revision,
            'revision_kind': 'sha256_original_bytes'}


def read(vault, rel, *, offset=0, limit=20000, revision=None):
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 20000:
        return {'error': 'offset must be >= 0; limit must be 1..20000'}
    try:
        path = inside(vault, legacy_path(vault,rel))
        data = path.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if revision is not None and revision != sha:
            return {'error': 'read revision changed; restart pagination', 'revision': sha}
        text = data.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
    except (OSError, ValueError, UnicodeError) as exc:
        return {'error': str(exc)}
    content = text[offset:offset + limit]
    end = offset + len(content)
    return {'path': path.relative_to(Path(vault).resolve()).as_posix(), 'content': content,
            'offset': offset, 'limit': limit, 'total_chars': len(text), 'truncated': end < len(text),
            'next_offset': end if end < len(text) else None, 'revision': sha, 'revision_kind': 'sha256_original_bytes'}
