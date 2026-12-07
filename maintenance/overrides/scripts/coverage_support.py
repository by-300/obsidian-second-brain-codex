"""Bounded source observations; completeness always refers to the requested scope."""
import json
import re

MAX_SOURCE = 64 * 1024 * 1024
MAX_RECORDS = 3500
MAX_TEXT = 210_000
MAX_GAPS = 80


class Coverage:
    def __init__(self):
        self.records = []
        self.gaps = []
        self.gap_count = 0
        self.size = 0
        self.capped = False
        self.inventory = {}

    def gap(self, location, reason):
        self.gap_count += 1
        if len(self.gaps) < MAX_GAPS:
            self.gaps.append({'location': location, 'reason': reason})

    def add(self, **item):
        size = len(json.dumps(item, ensure_ascii=False))
        if self.capped:
            return False
        if len(self.records) >= MAX_RECORDS or self.size + size > MAX_TEXT:
            self.gap(item.get('location', 'source'), 'evidence_output_limit')
            self.capped = True
            return False
        self.records.append(item)
        self.size += size
        return True

    def result(self, blocked=False):
        state = 'restricted' if blocked else 'partial' if self.gap_count else 'complete'
        return {'status': state, 'records': self.records, 'inventory': self.inventory,
                'record_count': len(self.records), 'gaps': self.gaps, 'gap_count': self.gap_count,
                'gaps_omitted': self.gap_count - len(self.gaps)}


def column_index(letters):
    value = 0
    for char in letters:
        value = value * 26 + ord(char) - 64
    return value


def column_name(value):
    result = ''
    while value:
        value, remainder = divmod(value-1, 26)
        result = chr(65 + remainder) + result
    return result


def coordinate(s):
    m = re.fullmatch(r'([A-Z]{1,3})([1-9][0-9]{0,6})', s)
    if not m:
        raise ValueError('expected an A1 cell address')
    col, row = column_index(m[1]), int(m[2])
    if col > 16384 or row > 1048576:
        raise ValueError('cell outside worksheet limits')
    return col, row


def rectangle(value):
    bounds = value.upper().replace('$','').split(':')
    if len(bounds) not in (1,2):
        raise ValueError('select one rectangular A1 range')
    a,b = coordinate(bounds[0]), coordinate(bounds[-1])
    if a[0]>b[0] or a[1]>b[1] or (b[0]-a[0]+1)*(b[1]-a[1]+1)>MAX_RECORDS:
        raise ValueError('invalid or excessive selected rectangle')
    return a,b


def page_numbers(value):
    chosen = set()
    for spec in value.split(','):
        m = re.fullmatch(r'\s*(\d+)(?:\s*-\s*(\d+))?\s*', spec)
        if not m:
            raise ValueError('expected pages like 1,3-5')
        lo,hi = int(m[1]), int(m[2] or m[1])
        if not 1<=lo<=hi<=10000 or hi-lo>500:
            raise ValueError('invalid or excessive page selection')
        chosen.update(range(lo,hi+1))
    if len(chosen)>500:
        raise ValueError('select at most 500 pages per request')
    return sorted(chosen)


def stored_coverage(version):
    """Validate the optional extension without changing the original ledger schema."""
    if 'coverage' not in version:
        return None
    facts = version['coverage']
    if not isinstance(facts, dict) or facts.get('schema') != 1:
        raise ValueError('unknown scoped coverage record')
    request = facts.get('request')
    if (not isinstance(request, dict) or request.get('goal') not in ('archive', 'extract', 'full')
            or facts.get('status') not in ('archive_only', 'complete', 'partial', 'restricted')
            or type(facts.get('records')) is not int or facts['records'] < 0
            or not isinstance(facts.get('evidence_sha256'), str)
            or not re.fullmatch('[0-9a-f]{64}', facts['evidence_sha256'])):
        raise ValueError('invalid scoped coverage record')
    return facts
