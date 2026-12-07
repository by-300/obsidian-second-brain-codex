"""Bounded lexical selection of one source-exact body excerpt.

This ranks passages within a note; it never ranks documents or grades support.
Heading context is separately located, never spliced into the quoted snippet.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter
from functools import lru_cache
from itertools import islice
import math
import re

from native_read import excerpt_fields
from native_notice_context import notice_context_fields

MAX_TERMS = 128
MAX_MATCHES = 8192
MAX_CANDIDATES = 256
_FRONTMATTER = re.compile(r'\A---[ \t]*\n.*?\n---[ \t]*(?:\n|$)', re.S)
_HEADING = re.compile(r'^(#{1,6})[ \t]+\S')
_FENCE = re.compile(r'^[ \t]{0,3}(' + chr(96) + r'{3,}|~{3,})')
_SENTENCE = re.compile(r'[。！？!?](?:[ \t]|$)|[.](?:[ \t]+|$)')


@lru_cache(maxsize=64)
def _matcher(terms):
    # Escaping is mandatory: queries are literal text, never regular expressions.
    return re.compile('|'.join(re.escape(t) for t in sorted(terms, key=lambda t: (-len(t), t))),
                      re.IGNORECASE)


def _layout(text, body):
    blocks, headings = [body], []
    offset, previous_blank, fence = body, True, None
    for line in text[body:].splitlines(keepends=True):
        marker = _FENCE.match(line)
        if marker:
            value = marker.group(1)
            if fence is None:
                fence = (value[0], len(value))
            elif value[0] == fence[0] and len(value) >= fence[1]:
                fence = None
        heading = _HEADING.match(line) if fence is None and not marker else None
        if line.strip() and (previous_blank or heading):
            blocks.append(offset)
        if heading:
            headings.append((offset, offset + len(line), len(heading.group(1))))
        previous_blank = not line.strip()
        offset += len(line)
    return sorted(set(blocks)), headings


def _window_end(text, start, limit):
    end = min(len(text), start + limit)
    if end == len(text):
        return end
    # Finish a physical line when doing so retains most of the bounded window.
    line_end = text.rfind('\n', start + int(limit * .65), end)
    return line_end + 1 if line_end >= 0 else end


def search_excerpt_fields(text, *, terms, revision, limit=600):
    if type(limit) is not int or not 1 <= limit <= 20000:
        raise ValueError('excerpt limit must be 1..20000')
    match = _FRONTMATTER.match(text)
    body = match.end() if match else 0
    uncertain_header = text.startswith('---\n') and match is None
    while body < len(text) and text[body].isspace():
        body += 1
    normalized = tuple(dict.fromkeys(t.lower() for t in terms if isinstance(t, str) and t))
    used_terms = normalized[:MAX_TERMS]
    blocks, headings = _layout(text, body)
    heading_starts = [h[0] for h in headings]
    found = list(islice(_matcher(used_terms).finditer(text, body), MAX_MATCHES + 1)) if used_terms else []
    hits_capped = len(found) > MAX_MATCHES
    found = found[:MAX_MATCHES]
    hits = [(m.start(), m.end(), m.group(0).lower()) for m in found]
    positions = [h[0] for h in hits]
    counts = Counter(h[2] for h in hits)
    weights = {t: 1 + math.log1p(len(hits) / count) for t, count in counts.items()}
    candidates = set()
    for lo, hi, term in hits:
        start = blocks[max(0, bisect_right(blocks, lo) - 1)]
        if hi - start > limit:
            line = text.rfind('\n', max(body, lo - limit + 1), lo) + 1
            if line > body and hi - line <= limit:
                start = line
            else:
                # A single line can exceed the budget. Preserve a sentence start
                # if available; otherwise disclose that the excerpt is clipped.
                window = max(body, hi - limit)
                breaks = list(_SENTENCE.finditer(text, window, lo))
                start = breaks[-1].end() if breaks else max(window, lo - limit // 4)
        preceding = bisect_right(heading_starts, start) - 1
        if preceding >= 0:
            heading_start = headings[preceding][0]
            if hi - heading_start <= min(240, limit // 2):
                start = heading_start
        candidates.add(start)
    if not candidates:
        candidates.add(body)
    starts = sorted(candidates)
    candidates_capped = len(starts) > MAX_CANDIDATES
    if candidates_capped:
        starts = [starts[round(i * (len(starts) - 1) / (MAX_CANDIDATES - 1))]
                  for i in range(MAX_CANDIDATES)]
    best = None
    for start in starts:
        end = _window_end(text, start, limit)
        local = [h for h in hits[bisect_left(positions, start):bisect_left(positions, end)]
                 if h[1] <= end]
        unique = {h[2] for h in local}
        score = sum(weights[t] for t in sorted(unique))
        local_counts = Counter(h[2] for h in local)
        score += .05 * sum(weights[t] * min(local_counts[t], 2) for t in sorted(local_counts))
        choice = (score, -start, start, end, unique)
        if best is None or choice[:2] > best[:2]:
            best = choice
    _, _, start, end, selected_terms = best
    result = excerpt_fields(text, offset=start, limit=max(1, end - start), revision=revision)
    stack = []
    for lo, hi, level in headings:
        if lo > start:
            break
        while stack and stack[-1][2] >= level:
            stack.pop()
        stack.append((lo, hi, level))
    context = []
    for lo, hi, level in stack[-3:]:
        if start <= lo and hi <= end:
            continue
        context.append({'heading_level': level,
                        **excerpt_fields(text, offset=lo, limit=min(hi - lo, 180), revision=revision)})
    result.update(
        snippet_heading_context=context,
        snippet_selection={
            'method': 'body_term_coverage_v1',
            'body_offset': body,
            'body_match': bool(selected_terms),
            'frontmatter_boundary_unknown': uncertain_header,
            'terms_truncated': len(normalized) > MAX_TERMS,
            'match_limit_reached': hits_capped,
            'candidate_limit_reached': candidates_capped,
            'starts_mid_line': start > 0 and text[start - 1] != '\n',
            'ends_mid_line': end < len(text) and (end == 0 or text[end - 1] != '\n'),
            'context_limited': start > body or end < len(text) or uncertain_header or hits_capped or candidates_capped,
            'source_support_verified': False,
        })
    result.update(notice_context_fields(text, body=body, start=start, end=end,
                                       revision=revision, header_unknown=uncertain_header))
    return result
