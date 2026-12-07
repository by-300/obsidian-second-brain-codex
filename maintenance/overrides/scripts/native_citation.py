"""Revision-bound, read-only line citations. Text correspondence is not truth."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import stat

from native_read import excerpt_fields
from vault_paths import inside, legacy_path

MAX_SOURCE_BYTES = 16_000_000
MAX_PASSAGE_CHARS = 20_000
MAX_CONTEXT_CHARS = 2_000  # Each side, independent of the quoted passage.


def _failure(code, message, **details):
    return {'ok': False, 'mode': 'read-only', 'error_code': code, 'error': message,
            'citation': None, 'claim_support_verified': False,
            'current_applicability_verified': False, **details}


def _fragment(text, start, end, revision):
    if start == end:
        return {'content': '', 'offset': start, 'end_offset': end,
                'line_start': None, 'line_end': None}
    fields = excerpt_fields(text, offset=start, limit=end - start, revision=revision)
    return {'content': fields['snippet'], 'offset': start, 'end_offset': end,
            'line_start': fields['line_start'], 'line_end': fields['line_end']}


def _link(path, first_line):
    # Angle brackets retain spaces and parentheses in real local paths. Escape
    # fragment/percent/control characters without converting to a file:// URI.
    target = path.as_posix() + ':' + str(first_line)
    encoded = ''.join('%%%02X' % ord(c) if c in '%#<>\r\n\t' else c for c in target)
    label = re.sub(r'([\\`*_{}\[\]<>!|])', r'\\\1', path.name)
    return {'target': target, 'markdown': f'[{label}](<{encoded}>)'}


def cite(vault, rel, *, start_line, end_line, revision, context_lines=2):
    """Return exact complete lines from the requested byte revision or fail.

    Line numbers are 1-based and inclusive. Only normalized LF is a line break;
    Unicode line separators within a paragraph remain characters, as in read.
    Neither a path nor a citation grants source authority or business readiness.
    """
    if (type(start_line) is not int or type(end_line) is not int
            or start_line < 1 or end_line < start_line):
        return _failure('INVALID_LINE_RANGE', '行号必须是从 1 开始的整数，结束行不得小于开始行。')
    if type(context_lines) is not int or not 0 <= context_lines <= 5:
        return _failure('INVALID_CONTEXT', '相邻上下文只能指定 0–5 行。')
    if not isinstance(revision, str) or not re.fullmatch(r'[0-9a-f]{64}', revision):
        return _failure('REVISION_REQUIRED', '请使用 lookup 或 read 返回的原文件 SHA-256；不能猜测引用版本。')
    try:
        path = inside(vault, legacy_path(vault, rel))
    except (OSError, ValueError, RuntimeError) as exc:
        return _failure('INVALID_SOURCE_PATH', '文件路径或路径映射无效，尚未生成引用。', detail=str(exc))
    try:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode):
            return _failure('NOT_A_FILE', '指定位置不是普通文件，尚未生成引用。')
        if info.st_size > MAX_SOURCE_BYTES:
            return _failure('SOURCE_TOO_LARGE', '文件超过本工具 16 MB 读取上限；请使用适合该来源的读取方式。')
        with path.open('rb') as stream:
            data = stream.read(MAX_SOURCE_BYTES + 1)
        if len(data) > MAX_SOURCE_BYTES:
            return _failure('SOURCE_TOO_LARGE', '文件读取时超过 16 MB 上限，尚未生成引用。')
    except FileNotFoundError:
        return _failure('SOURCE_MISSING', '该路径的原文件目前不可用；这不等于资料在整个知识库中不存在。')
    except (OSError, ValueError) as exc:
        return _failure('SOURCE_UNREADABLE', '原文件读取失败，不能用旧摘录生成本次引用。', detail=str(exc))
    actual = hashlib.sha256(data).hexdigest()
    if actual != revision:
        return _failure('REVISION_CHANGED', '文件已变化；请重读当前原文，再重新选择段落和引用。', revision=actual)
    try:
        text = data.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
    except UnicodeError:
        return _failure('UNSUPPORTED_ENCODING', '该文件不是可读取的 UTF-8 文本；请按原格式读取并定位。')
    total_lines = text.count('\n') + int(bool(text) and not text.endswith('\n'))
    if end_line > total_lines:
        return _failure('LINE_RANGE_OUT_OF_BOUNDS', '所选行号超出原文件范围；请重新核对定位。',
                        total_lines=total_lines, revision=actual)

    before_line = max(1, start_line - context_lines)
    after_line = min(total_lines + 1, end_line + context_lines + 1)
    wanted = {before_line, start_line, end_line + 1, after_line}
    boundaries = {1: 0, total_lines + 1: len(text)}
    for number, match in enumerate(re.finditer('\n', text), 2):
        if number in wanted:
            boundaries[number] = match.end()
        if number >= max(wanted):
            break
    begin, finish = boundaries[start_line], boundaries[end_line + 1]
    if finish - begin > MAX_PASSAGE_CHARS:
        return _failure('PASSAGE_TOO_LARGE', '所选段落超过 20,000 字符；请缩小行范围，工具不会悄悄截断引用。',
                        passage_chars=finish - begin, revision=actual)
    if not text[begin:finish].strip():
        return _failure('EMPTY_PASSAGE', '所选行只有空白，不能作为事实引用。', revision=actual)

    before_start, after_end = boundaries[before_line], boundaries[after_line]
    clipped_before = max(before_start, begin - MAX_CONTEXT_CHARS)
    clipped_after = min(after_end, finish + MAX_CONTEXT_CHARS)
    passage = _fragment(text, begin, finish, actual)
    before = _fragment(text, clipped_before, begin, actual)
    after = _fragment(text, finish, clipped_after, actual)
    before['truncated'] = clipped_before != before_start
    after['truncated'] = clipped_after != after_end
    context_limited = before['truncated'] or after['truncated']
    return {'ok': True, 'mode': 'read-only', 'path': path.relative_to(Path(vault).resolve()).as_posix(),
            **passage, 'total_lines': total_lines, 'total_chars': len(text),
            'revision': actual, 'revision_kind': 'sha256_original_bytes',
            'requested_revision_matched': True,
            'citation': {**_link(path, start_line), 'line_start': start_line, 'line_end': end_line},
            'context': {'requested_lines_each_side': context_lines, 'before': before, 'after': after,
                        'context_limited': context_limited, 'whole_file_included': clipped_before == 0 and clipped_after == len(text)},
            'claim_support_verified': False, 'current_applicability_verified': False,
            'source_registry_checked': False,
            'note': '已核对选定版本中的原文和定位；上下文分别返回。仍需阅读条件、日期和否定语句，判断是否支持本次结论。'}
