"""Local native.4 repairs; pinned upstream remains unchanged."""
from __future__ import annotations


def patch_engine(text):
    if text.count('def update_note(') != 1:
        raise ValueError('update note anchor drift')
    text = text.replace('def update_note(', 'def _pre_phase1_update_note(', 1)
    anchor = 'prefix=".{}.".format(path.name)'
    if text.count(anchor) != 1:
        raise ValueError('atomic write anchor drift')
    text = text.replace(anchor, 'prefix=".sb-"', 1)
    anchor = 'r"For future (?:agent|AI|Claude|Codex)[ \\t]*$"'
    if text.count(anchor) != 1:
        raise ValueError('preamble anchor drift')
    text = text.replace(anchor, 'r"(?:For future (?:agent|AI|Claude|Codex)|给未来[ \\t]*(?:AI|Agent|Codex)[ \\t]*的摘要)[ \\t]*$"', 1)
    text += '''

# Same-content revision is required when continuing a read across calls.
def read_note(rel, *, offset=0, limit=_READ_CAP, revision=None):
    return _native_module("native_read").read(resolve_vault(), rel, offset=offset, limit=limit, revision=revision)


def update_note(rel, *, append=None, heading=None, set_fields=None):
    paths = _native_module("vault_paths")
    root = resolve_vault()
    try:
        rel = paths.inside(root, rel).relative_to(root).as_posix()
        if paths.is_raw(root, rel):
            return {"error": "raw sources are immutable; create a new source version"}
    except ValueError as exc:
        return {"error": str(exc)}
    return _pre_phase1_update_note(rel, append=append, heading=heading, set_fields=set_fields)
'''
    return text
