"""Read-only lexical retrieval with aliases, coverage, line locators and pagination."""
from __future__ import annotations

import hashlib
from collections import Counter
import json
import math
from pathlib import Path
import re

from vault_paths import inventory, frontmatter, norm, VaultIndex, vault_config, legacy_path
from native_excerpt import search_excerpt_fields


def query_terms(query, ops):
    terms = ops._query_terms(query)
    if not terms:
        terms = ops._query_terms(query, drop_stopwords=False)
    # Use the same CJK boundaries as the base tokenizer before preserving short
    # uppercase tokens. Unicode \w otherwise treats adjacent CJK as one word.
    abbreviation_text = ops._CJK_RE.sub(' ', query)
    terms += [t.lower() for t in re.findall(r'(?<!\w)[A-Z][A-Z0-9](?!\w)', abbreviation_text)]
    return list(dict.fromkeys(terms))


def search(vault, query, ops, *, limit=10, offset=0, variants=None, scopes=None,
           max_files=None, max_chars=4_000_000, snapshot=None, ranking='baseline'):
    if ranking not in {'baseline', 'title-aware', 'passage-aware'}:
        raise ValueError('ranking must be baseline, title-aware or passage-aware')
    if ranking == 'passage-aware' and not ops._SEARCH_LENGTH_NORM:
        raise ValueError('passage-aware requires normalized lexical scoring')
    limit, offset = int(limit), int(offset)
    if not 1 <= limit <= 100 or offset < 0 or max_chars < 1:
        raise ValueError('limit must be 1..100; offset >= 0; max_chars > 0')
    max_files = ops._MAX_FILES_SCANNED if max_files is None else int(max_files)
    if max_files < 1:
        raise ValueError('max_files must be positive')
    queries = list(dict.fromkeys([query.strip()] + [s.strip() for s in (variants or []) if s.strip()]))
    if not queries[0]:
        raise ValueError('query is empty')
    if len(queries) > 6:
        raise ValueError('at most five explicit query variants are supported')
    terms = [query_terms(q, ops) for q in queries]
    config = vault_config(vault)
    exact_queries = [norm(legacy_path(vault,q,config)).removesuffix('.md') for q in queries]
    if scopes is None:
        scopes = vault_config(vault).get('default_search_scopes') or None
    all_files, skipped = inventory(vault, scopes)
    notes = {p: s for p, s in all_files.items() if p.lower().endswith('.md') and not p.lower().endswith('.excalidraw.md') and not any(x.lower().endswith('templates') for x in Path(p).parts)}
    root = Path(vault).resolve()
    content_hashes = {}
    for rel in sorted(notes):
        try:
            hasher = hashlib.sha256()
            with (root / rel).open('rb') as stream:
                for block in iter(lambda: stream.read(262144), b''):
                    hasher.update(block)
            content_hashes[rel] = hasher.hexdigest()
        except OSError as exc:
            content_hashes[rel] = 'unreadable:' + type(exc).__name__
    signature = hashlib.sha256(json.dumps({'files': notes, 'content_sha256': content_hashes, 'queries': queries, 'query_terms': terms, 'scopes': scopes or [], 'max_files': max_files, 'max_chars': max_chars, 'ranking': ranking}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if snapshot and snapshot != signature:
        raise ValueError('search snapshot changed; restart pagination')
    ordered = sorted(notes, key=lambda p: (-notes[p][0], p))
    selected = ordered[:max_files]
    root = Path(vault).resolve()
    truncated, unreadable, unstable, results, metadata = [], [], [], [], {}
    current = bool(set(re.findall(r'\w+', query.lower())) & ops._CURRENT_INTENT) or any(w in query for w in ('目前', '现在', '最新', '当前', '今天'))
    historic = any(w in query.lower() for w in ('历史', '当时', '原先', '旧版', '曾经', 'historical', 'previous', 'in 20'))
    raw_intent = any(w in query.lower() for w in ('原文', '原话', '原始资料', 'quote', 'verbatim', 'source text'))
    scanned = 0
    term_df = Counter()
    for rel in selected:
        path = root / rel
        try:
            # Hash all bytes while retaining only the bounded prefix for scoring.
            hasher, prefix = hashlib.sha256(), bytearray()
            with path.open('rb') as stream:
                for block in iter(lambda: stream.read(262144), b''):
                    hasher.update(block)
                    keep = max(0, (max_chars + 1) * 4 + 3 - len(prefix))
                    if keep:
                        prefix.extend(block[:keep])
            import codecs
            decoder = codecs.getincrementaldecoder('utf-8-sig')('strict')
            text = decoder.decode(bytes(prefix), final=len(prefix) == notes[rel][1])
            text = text.replace('\r\n', '\n').replace('\r', '\n')
            stat = path.stat()
            if (stat.st_mtime_ns, stat.st_size) != notes[rel] or hasher.hexdigest() != content_hashes[rel]:
                unstable.append(rel)
                continue
        except (OSError, UnicodeError) as exc:
            unreadable.append({'path': rel, 'reason': type(exc).__name__})
            continue
        scanned += 1
        if len(text) > max_chars:
            truncated.append({'path': rel, 'searched_chars': max_chars, 'reason': 'character cap'})
            text = text[:max_chars]
        fm, error = frontmatter(text)
        metadata[rel] = fm
        aliases = fm.get('aliases', [])
        if isinstance(aliases, str):
            aliases = [aliases]
        if not isinstance(aliases, list):
            aliases = []
        aliases = [v for v in aliases if isinstance(v, str)]
        low = text.lower()
        title = (path.stem + ' ' + str(fm.get('title') or '')).lower()
        alias_low = ' '.join(aliases).lower()
        scores, matches, components, bonuses, passages = [], [], [], [], []
        for q, ts, exact in zip(queries, terms, exact_queries):
            if ranking == 'baseline':
                filename = path.stem.lower()
                title_score = sum(5 * (1 + math.log1p(filename.count(t))) for t in ts if filename.count(t))
                body_score = sum(1 + math.log1p(low.count(t)) for t in ts if low.count(t))
                metadata_title = str(fm.get('title') or '').lower()
                metadata_score = sum(1 + math.log1p(metadata_title.count(t)) for t in ts if metadata_title.count(t))
                metadata_score += sum(1 + math.log1p(alias_low.count(t)) for t in ts if alias_low.count(t))
                base_score = title_score + body_score / (1 + math.log1p(len(low) / 1000))
                # Partial matches of broad title words must not swamp body evidence.
                # Exact title/alias/path matches receive their separate strong bonus below.
                score = base_score + min(metadata_score, base_score * .25)
            elif ranking == 'title-aware':
                filename = path.stem.lower()
                metadata_title = str(fm.get('title') or '').lower()
                parts = {}
                for t in ts:
                    heading_count = max(filename.count(t), metadata_title.count(t),
                                        *(a.lower().count(t) for a in aliases), 0)
                    heading = 5 * (1 + math.log1p(heading_count)) if heading_count else 0
                    count = low.count(t)
                    body = (1 + math.log1p(count)) / (1 + math.log1p(len(low) / 1000)) if count else 0
                    if heading or body:
                        parts[t] = heading + body
                components.append(parts)
                score = sum(parts.values())
            else:
                # Explicit optional navigation: compare a bounded body passage,
                # rather than diluting its evidence by the whole note length.
                # The existing selector/locators preserve original text; this
                # does not classify intent, infer synonyms or certify support.
                passage = search_excerpt_fields(text, terms=ts,
                                               revision=content_hashes[rel], limit=1200)
                passage_low = passage['snippet'].lower()
                denominator = 1 + math.log1p(len(passage_low) / 1000)
                parts = {t: (1 + math.log1p(passage_low.count(t))) / denominator
                         for t in ts if passage_low.count(t)}
                passages.append(passage)
                components.append(parts)
                score = sum(parts.values())
            if not ops._SEARCH_LENGTH_NORM:
                score = sum(low.count(t) + 5 * title.count(t) + 5 * alias_low.count(t) for t in ts)
            bonus = 0
            if exact in {norm(rel).removesuffix('.md'), norm(path.stem), norm(fm.get('title') or ''), *(norm(a) for a in aliases)}:
                bonus = 20
                score += bonus
            bonuses.append(bonus)
            scores.append(score)
            matches.append([t for t in ts if t in low or t in title or t in alias_low])
        if ranking in {'title-aware', 'passage-aware'}:
            term_df.update(set(t for group in matches for t in group))
        best = max(range(len(scores)), key=lambda i: scores[i] * (1 if i == 0 else .85))
        score = scores[best] * (1 if best == 0 else .85)
        if not score:
            continue
        weight = 1.0
        if rel in ops._SEARCH_DEWEIGHT_FILES or rel.startswith(ops._SEARCH_DEWEIGHT_PREFIXES):
            weight *= 1.0 if raw_intent else ops._SEARCH_DEWEIGHT_FACTOR
        else:
            weight *= ops._type_weight(rel, text)
        navigation = path.name.lower() in {'index.md', 'domain-index.md', 'log.md'}
        wants_navigation = any(w in query.lower() for w in ('目录', '索引', '导航', 'index', '日志', '操作记录'))
        if navigation and not wants_navigation:
            weight *= ops._SEARCH_DEWEIGHT_FACTOR
        if not historic and str(fm.get('status', '')).lower() in ops._STALE_STATUSES:
            weight *= ops._STATUS_FADE
        if not historic:
            weight *= ops._freshness_weight(ops._note_age_days(text, path), current)
        relevant_terms = matches[best]
        result = {'_query_scores': [s * weight for s in scores], 'path': rel, 'title': str(fm.get('title') or path.stem), 'type': fm.get('type'),
                  'score': round(score * weight, 6),
                  **(passages[best] if ranking == 'passage-aware' else
                     search_excerpt_fields(text, terms=relevant_terms, revision=content_hashes[rel])),
                  'matched_terms': relevant_terms, 'matched_queries': [q for q, s in zip(queries, scores) if s > 0],
                  'aliases': aliases, 'date': str(fm.get('updated') or fm.get('date') or ''),
                  'status': str(fm.get('status') or ''), 'content_truncated': len(text) == max_chars and any(x['path'] == rel for x in truncated)}
        result['snippet_query'] = queries[best]
        if ranking in {'title-aware', 'passage-aware'}:
            result.update(_components=components, _bonuses=bonuses, _weight=weight, _matches=matches)
        if ranking == 'passage-aware':
            result['_passages'] = passages
        if error:
            result['metadata_warning'] = error
        results.append(result)
    term_weights = {}
    if ranking in {'title-aware', 'passage-aware'}:
        # Experimental second-pass lexical ranking. The default remains unchanged.
        term_weights = {t: min(4.0, max(.25, math.log1p((scanned - df + .5) / (df + .5))))
                        for t, df in term_df.items()}
        for result in results:
            if ops._SEARCH_LENGTH_NORM:
                result['_query_scores'] = [
                    (sum(v * term_weights[t] for t, v in part.items()) + bonus) * result['_weight']
                    for part, bonus in zip(result['_components'], result['_bonuses'])]
                best = max(range(len(queries)), key=lambda i: result['_query_scores'][i] * (1 if i == 0 else .85))
                result['score'] = round(result['_query_scores'][best] * (1 if best == 0 else .85), 6)
                result['matched_terms'] = result['_matches'][best]
                if ranking == 'passage-aware':
                    result.update(result['_passages'][best])
                    result['matched_terms'] = list(result['_components'][best])
                    result['snippet_query'] = queries[best]
            for name in ('_components', '_bonuses', '_weight', '_matches'):
                result.pop(name)
            result.pop('_passages', None)
    # A qualified supersedes target must identify the actual earlier note.
    if not historic:
        index = VaultIndex(root, notes, aliases=False)
        by_path = {r['path']: r for r in results}
        for result in results:
            fm = metadata[result['path']]
            relations = fm.get('relations') if isinstance(fm.get('relations'), dict) else {}
            raw = str(fm.get('supersedes', '')) + ' ' + str(relations.get('supersedes', ''))
            for target in re.findall(r'\[\[([^\]]+)\]\]', raw):
                resolved = index.resolve(target, result['path'])
                other = by_path.get(resolved.get('path'))
                if other and other is not result and not other.get('superseded_in_candidates'):
                    other['score'] *= ops._STATUS_FADE
                    other['_query_scores'] = [s * ops._STATUS_FADE for s in other['_query_scores']]
                    other['superseded_in_candidates'] = result['path']
    if len(queries) > 1:
        # Raw scores of differently worded queries have different scales.
        # Rank fusion keeps a verbose expansion from overwhelming the original.
        for result in results:
            result['score'] = 0.0
            result['query_ranks'] = {}
        for i, q in enumerate(queries):
            ranked = sorted((r for r in results if r['_query_scores'][i] > 0),
                            key=lambda r: (-r['_query_scores'][i], r['path']))
            query_weight = 1.0 if i == 0 else .85 / (len(queries) - 1)
            for rank, result in enumerate(ranked, 1):
                result['score'] += query_weight / (60 + rank)
                result['query_ranks'][q] = rank
        for result in results:
            result['score'] = round(result['score'], 8)
    for result in results:
        result.pop('_query_scores')
    results.sort(key=lambda r: (-r['score'], r['path']))
    page = results[offset:offset + limit]
    next_offset = offset + limit if offset + limit < len(results) else None
    coverage = {'scope': scopes or ['.'], 'enumerated_notes': len(notes), 'non_searchable_files': len(all_files) - len(notes), 'scanned_notes': scanned,
                'excluded': skipped, 'unreadable': unreadable, 'changed_during_scan': unstable,
                'truncated_notes': truncated, 'file_cap_reached': len(ordered) > max_files,
                'unscanned_notes': len(ordered) - len(selected), 'total_matches': len(results),
                'returned': len(page), 'next_offset': next_offset, 'snapshot': signature,
                'complete_within_scope': not (truncated or unreadable or unstable or len(ordered) > max_files or any(s['reason'] != 'excluded directory' for s in skipped))}
    return {'mode': 'lexical', 'aggregation': 'query_rank_fusion' if len(queries) > 1 else 'weighted_lexical', 'embedding_called': False, 'queries': queries, 'results': page,
            'scoring': {'requested': ranking, 'method': ({'baseline':'native5_lexical', 'title-aware':'bounded_term_rarity_title_parity', 'passage-aware':'bounded_body_passage_term_rarity'}[ranking]) if ops._SEARCH_LENGTH_NORM else 'legacy_raw_counts', 'experimental': ranking != 'baseline', 'term_document_frequency': dict(term_df), 'term_weights': term_weights,
                        **({'passage_char_limit':1200, 'intent_understood_by_helper':False, 'source_support_verified':False} if ranking == 'passage-aware' else {})},
            'coverage': coverage, 'answer_status': 'related_material_found' if results else 'no_lexical_match',
            'note': 'Relevance is not source support. No match is not proof of absence.'}
