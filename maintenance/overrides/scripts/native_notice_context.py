"""Source-exact context for explicit Markdown warning callouts, never advice.

This deliberately small parser recognizes top-level Obsidian callouts, excluding
fenced examples and HTML comments. It neither resolves warning scope nor finds
qualifications written as ordinary prose. Input is the caller's bounded text.
"""
from __future__ import annotations

import re
from native_read import excerpt_fields

MAX_NOTICES = 3
MAX_NOTICE_CHARS = 600
NOTICE_TYPES = frozenset({'warning', 'caution', 'attention', 'danger', 'error',
                          'failure', 'fail'})
_QUOTE = re.compile(r'^[ \t]{0,3}>[ \t]?(.*?)(?:\n|$)')
_CALLOUT = re.compile(r'^\[!([a-zA-Z][a-zA-Z0-9_-]*)\][+-]?(?:[ \t].*)?$')
_FENCE = re.compile(r'^[ \t]{0,3}(`{3,}|~{3,})(.*)$')


def _fence_state(line, current):
    marker = _FENCE.match(line.rstrip('\n'))
    if not marker:
        return current
    token, rest = marker.groups()
    if current is None:
        return token[0], len(token)
    if token[0] == current[0] and len(token) >= current[1] and not rest.strip():
        return None
    return current


def notice_context_fields(text, *, body, start, end, revision, header_unknown=False):
    """Keep at most three nearest notices outside the main excerpt.

    Entire block offsets are tracked, but long blocks are quoted only as a
    bounded prefix. The main quote is never extended or stitched. Detection
    counts concern only the provided text, not an unread suffix of the file.
    """
    nearest = []
    detected = in_main = 0

    def retain(block):
        nonlocal detected, in_main
        if block is None:
            return
        lo, hi, kind = block
        detected += 1
        if start <= lo and hi <= end:
            in_main += 1
            return
        distance = max(start - hi, lo - end, 0)
        nearest.append((distance, lo, hi, kind))
        nearest.sort()
        del nearest[MAX_NOTICES:]

    offset, active, fence, quote_fence = body, None, None, None
    comment = False
    if not header_unknown:
        for line in text[body:].splitlines(keepends=True):
            hi = offset + len(line)
            quoted = _QUOTE.match(line) if fence is None else None
            # Keep quoted code inside a real notice as source text, but never
            # recognize a new notice header inside that quoted code example.
            if quoted and not comment:
                content = quoted.group(1)
                callout = _CALLOUT.match(content) if quote_fence is None else None
                if callout:
                    retain(active)
                    kind = callout.group(1).lower()
                    active = (offset, hi, kind) if kind in NOTICE_TYPES else None
                elif active:
                    active = (active[0], hi, active[2])
                quote_fence = _fence_state(content, quote_fence)
            else:
                retain(active)
                active, quote_fence = None, None
                if comment:
                    if '-->' in line:
                        comment = False
                elif fence is None and line.lstrip().startswith('<!--'):
                    comment = '-->' not in line[line.index('<!--')+4:]
                else:
                    fence = _fence_state(line, fence)
            offset = hi
        retain(active)
    context = []
    for _, lo, hi, kind in sorted(nearest, key=lambda item: item[1]):
        fragment = excerpt_fields(text, offset=lo, limit=min(hi-lo, MAX_NOTICE_CHARS), revision=revision)
        context.append(dict(notice_type=kind, **fragment,
                            block_end_offset=hi,
                            block_line_end=text.count('\n', 0, hi-1)+1,
                            truncated=fragment['snippet_end_offset'] < hi))
    return dict(snippet_notice_context=context, snippet_notice_selection=dict(
        method='nearest_explicit_callouts_v1',
        recognized_types=sorted(NOTICE_TYPES),
        detected_in_provided_text=detected,
        already_in_main_quote=in_main,
        omitted_by_count_limit=max(0, detected-in_main-len(context)),
        character_limit_reached=any(item['truncated'] for item in context),
        max_notices=MAX_NOTICES, max_chars_per_notice=MAX_NOTICE_CHARS,
        coverage='provided_text_only',
        suppressed_unclosed_frontmatter=header_unknown,
        applicability_verified=False, source_support_verified=False,
        ordinary_prose_qualifications_checked=False))
