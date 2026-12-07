"""Read-only, revision-pinned clause selection inside an already ranked note."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import math
import re
import stat
import unicodedata

from native_citation import MAX_SOURCE_BYTES
from native_excerpt import _FENCE, _FRONTMATTER
from native_read import excerpt_fields
from vault_paths import inside

SCAN_CHARS = 20_000
QUOTE_CHARS = 1_200
TABLE_RULE = re.compile(r'^\s*[|]?\s*:?-{3,}:?\s*(?:[|]\s*:?-{3,}:?\s*)+[|]?\s*$')
HEADING = re.compile(r'^(#{1,6})[ \t]+\S')
LIST = re.compile(r'^\s*(?:[-+*]|\d+[.)])\s')
NUMBER = re.compile(r'(?<![a-z0-9_.])\d+(?:[.]\d+)?(?![a-z0-9_.])')
SPOKEN_ZERO = re.compile(r'(?<=[为于至是到归达])零|零(?=值|时|且|则|[，。；\s]|$)')
MISSING = re.compile(r'没有值|没有填|未填|空值|为空|缺失|缺少|无值|为[ ]*空|\bnull\b', re.I)
CONDITION = re.compile(r'如果|只有|除非|否则|当.{0,55}时|若|例外|仅当|provided that|\bunless\b', re.I)
DEFINITION = re.compile(r'\$[^$\n]{1,40}\$\s*[:：=]|(?:where|let)\b', re.I)
LINK = re.compile(r'\[([^\[\]\n]*)\]\((?:<[^>\n]+>|[^)\n]+)\)|\[\[([^\]\n]+)\]\]')
FILLER = {
    '如果', '我能', '能用', '它吗', '还要', '是否', '可以', '怎么',
    '什么', '如何', '请问', '这个', 'the', 'what', 'does', 'with',
}


@dataclass(frozen=True)
class Block:
    start: int
    stop: int
    kind: str
    headings: tuple
    header: tuple = ()


def plain(text):
    """Discard link destinations only for matching. All returned text is source-exact."""
    def label(match):
        return match[1] if match[1] is not None else match[2].rsplit('|', 1)[-1]
    text = LINK.sub(label, unicodedata.normalize('NFKC', text).lower())
    text = SPOKEN_ZERO.sub('0', text)
    return re.sub(r'(?<=[\u3400-\u9fff])\s+(?=[a-z0-9])|(?<=[a-z0-9])\s+(?=[\u3400-\u9fff])', '', text)


def blocks(lines, start, limits):
    headings = []
    i = start
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        heading = HEADING.match(lines[i])
        if heading:
            level = len(heading[1])
            headings = [(depth, n) for depth, n in headings if depth < level]
            headings.append((level, i))
            i += 1
            continue
        context = tuple(n for _, n in headings)
        if i + 1 < len(lines) and '|' in line and TABLE_RULE.fullmatch(lines[i + 1]):
            first = i
            i += 2
            while i < len(lines) and '|' in lines[i] and lines[i].strip() and not HEADING.match(lines[i]):
                i += 1
            header = (first, first + 1)
            if i == first + 2:
                continue
            if i - first <= 8 and sum(map(len, lines[first:i])) <= QUOTE_CHARS:
                yield Block(first, i, 'table', context, header)
            else:
                for row in range(first + 2, i):
                    yield Block(row, row + 1, 'table_row', context, header)
            continue
        fence = _FENCE.match(lines[i])
        if fence or line == '$$':
            token = fence[1] if fence else '$$'
            closer = (re.compile(re.escape(token[0]) + '{' + str(len(token)) + ',}')
                      if fence else re.compile(re.escape(token)))
            end = i + 1
            while end < len(lines) and not closer.fullmatch(lines[end].strip()):
                end += 1
            if end == len(lines):
                limits['unclosed_fence'] = True
                return
            yield Block(i, end + 1, 'formula' if not fence else 'code', context)
            i = end + 1
            continue
        end = i + 1
        while end < len(lines) and lines[end].strip() and not (
                HEADING.match(lines[end]) or _FENCE.match(lines[end]) or
                lines[end].strip() == '$$' or LIST.match(lines[end]) or
                (end + 1 < len(lines) and '|' in lines[end] and TABLE_RULE.fullmatch(lines[end + 1]))):
            end += 1
        yield Block(i, end, 'list' if LIST.match(lines[i]) else 'paragraph', context)
        i = end


def add_context(items, lines):
    """Attach definitions to conditions and an introducing line to a displayed formula."""
    for i, block in enumerate(items):
        start = block.start
        if block.kind in {'formula', 'code'} and i and items[i - 1].kind == 'paragraph':
            parent = items[i - 1]
            if parent.headings == block.headings and start - parent.stop <= 1:
                start = parent.start
        content = ''.join(lines[start:block.stop])
        if '$' in content or CONDITION.search(content):
            for previous in reversed(items[max(0, i - 8):i]):
                if previous.start >= start:
                    continue
                if (previous.headings != block.headings or start - previous.stop > 1 or
                        previous.kind != 'list' or not DEFINITION.search(''.join(lines[previous.start:previous.stop]))):
                    break
                start = previous.start
        if start != block.start and sum(map(len, lines[start:block.stop])) <= QUOTE_CHARS:
            yield Block(start, block.stop, block.kind, block.headings, block.header)
        else:
            yield block


def select(text, query, terms, revision):
    limits = {'unclosed_fence': False, 'oversize_blocks': 0, 'oversize_context': 0}
    front = _FRONTMATTER.match(text)
    if text.startswith('---\n') and not front:
        return [], 'unclosed_frontmatter', limits
    # Only physical LF boundaries match the native read/cite contract.
    lines = [line + '\n' for line in text.split('\n')]
    if text.endswith('\n'):
        lines.pop()
    else:
        lines[-1] = lines[-1][:-1]
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))

    def content(start, stop):
        return text[offsets[start]:offsets[stop]]

    def quote(start, stop):
        return excerpt_fields(text, offset=offsets[start], limit=offsets[stop] - offsets[start], revision=revision)

    first = text.count('\n', 0, front.end()) if front else 0
    candidates = list(add_context(list(blocks(lines, first, limits)), lines))
    docs = []
    for b in candidates:
        if offsets[b.stop] - offsets[b.start] <= QUOTE_CHARS:
            docs.append((b, plain(content(b.start, b.stop))))
        else:
            limits['oversize_blocks'] += 1
    words = tuple(dict.fromkeys(plain(t) for t in terms if t and t.lower() not in FILLER))[:100]
    df = Counter(t for _, body in docs for t in words if t in body)
    weights = {t: min(4.0, 1.0 + math.log((1 + len(docs)) / (1 + df[t]))) for t in words}
    q = plain(query)
    numbers = set(NUMBER.findall(q))
    wants_missing = bool(MISSING.search(q))
    ordered = []
    for block, body in docs:
        matches = [t for t in words if t in body]
        num_hits = numbers.intersection(NUMBER.findall(body))
        missing = wants_missing and bool(MISSING.search(body))
        if not matches and not num_hits and not missing:
            continue
        heads = plain(' '.join(lines[n].strip() for n in block.headings[-2:]))
        score = sum(weights[t] for t in matches)
        score += 0.32 * sum(weights[t] for t in words if t in heads)
        score += 8 * len(num_hits) + 8 * int(missing)
        if missing and MISSING.search(heads):
            score += 5
        if num_hits and CONDITION.search(body):
            score += 4
        if block.kind in {'table', 'table_row'} and matches:
            score += 1
        ordered.append((score, block))
    chosen = []
    for _, block in sorted(ordered, key=lambda pair: (-pair[0], pair[1].start)):
        if any(block.start < other.stop and other.start < block.stop for other in chosen):
            continue
        chosen.append(block)
        if len(chosen) == 2:
            break
    passages = []
    for b in chosen:
        references = [dict(role='heading', **quote(n, n + 1)) for n in b.headings[-3:]
                      if n < b.start and len(lines[n]) <= QUOTE_CHARS]
        if b.header and b.header[0] < b.start and len(lines[b.header[0]]) <= QUOTE_CHARS:
            references.append(dict(role='table_header', **quote(*b.header)))
        if b.header and len(lines[b.header[0]]) > QUOTE_CHARS:
            limits['oversize_context'] += 1
            continue
        passages.append(dict(kind=b.kind, context=references, **quote(b.start, b.stop)))
    return passages, ('selected' if passages else 'no_readable_match'), limits


def for_result(vault, result, query, terms, scan_chars=SCAN_CHARS):
    expected = result.get('revision') or result.get('source_revision')
    output = {'path': result['path'], 'revision': expected, 'passages': [],
              'claim_support_verified': False}
    if not expected:
        return dict(output, status='missing_revision')
    try:
        path = inside(vault, result['path'])
        info = path.stat()
        if not stat.S_ISREG(info.st_mode):
            return dict(output, status='not_a_regular_file')
        if info.st_size > MAX_SOURCE_BYTES:
            return dict(output, status='source_byte_limit')
        with path.open('rb') as stream:
            data = stream.read(MAX_SOURCE_BYTES + 1)
        if len(data) > MAX_SOURCE_BYTES:
            return dict(output, status='source_byte_limit')
        if hashlib.sha256(data).hexdigest() != expected:
            return dict(output, status='revision_changed')
        # Hash original bytes, then use the same newline/encoding rules as native cite.
        decoded = data.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
    except (OSError, UnicodeError, ValueError) as exc:
        return dict(output, status='unreadable', error=type(exc).__name__)
    limit = min(scan_chars, SCAN_CHARS)
    limited = len(decoded) > limit
    text = decoded[:limit]
    if limited and not text.endswith('\n'):
        text = text[:text.rfind('\n') + 1]
    passages, status, limits = select(text, query, terms, expected)
    return dict(output, status=status, scanned_chars=len(text), scan_limited=limited,
                selection_limits=limits, passages=passages)
