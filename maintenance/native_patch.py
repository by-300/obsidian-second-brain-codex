"""Reviewed local patches on the pinned 0.15.0 input. No upstream version claim."""
from __future__ import annotations


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Native patch anchor drift: ' + old[:100])
    return text.replace(old, new, 1)


def patch_engine(text):
    text = once(text, 'def search(query: str, *, limit: int = 6, semantic: Optional[bool] = None)', 'def _legacy_search(query: str, *, limit: int = 6, semantic: Optional[bool] = None)')
    text = once(text, 'def validate_note(rel: str) -> Dict[str, Any]:', 'def _legacy_validate_note(rel: str) -> Dict[str, Any]:')
    text = once(text, 'limit = max(1, min(int(limit), 20))', 'limit = max(1, min(int(limit), 100))')
    text += '''

# Optional embedding requires an explicit request.
def _native_module(name):
    import importlib
    scripts = str(Path(__file__).resolve().parents[2] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    return importlib.import_module(name)


def search_detailed(query, **kwargs):
    return _native_module("native_search").search(resolve_vault(), query, sys.modules[__name__], **kwargs)


def search(query: str, *, limit: int = 6, semantic: Optional[bool] = None):
    if semantic is True:
        return _legacy_search(query, limit=limit, semantic=True)
    return search_detailed(query, limit=limit)["results"]


def validate_note(rel: str):
    return _native_module("native_validation").validate(resolve_vault(), rel, sys.modules[__name__])
'''
    from phase1_patch import patch_engine as phase1
    return phase1(text)


def patch_script(rel, text):
    if rel == 'freshness_lint.py':
        # Selected from upstream d631fd67...; only RDF/URL false-positive repair.
        text = once(text, '"note", "example", "type", "status", "date", "source"}',
                    '"note", "example", "type", "status", "date", "source",\n                  "owl", "rdf", "rdfs", "xsd", "skos", "foaf", "dc", "dcterms",\n                  "schema", "prov", "sh", "dbo", "wdt"}')
        text = once(text, 'for pm in TYPED_POINTER.finditer(stripped):', 'for pm in TYPED_POINTER.finditer(URL.sub(" ", stripped)):')
    elif rel == 'link_graph.py':
        start = text.index('    def _resolve(raw: str)')
        end = text.index('\n    edges:', start)
        text = text[:start] + '''    from vault_paths import VaultIndex
    path_index = VaultIndex(vault)

    def _resolve(raw: str) -> str | None:
        result = path_index.resolve(raw)
        return result.get("path") if result["status"] == "resolved" and result.get("path") in notes else None
''' + text[end:]
    elif rel == 'vault_health.py':
        start = text.index('def check_wanted_notes(')
        end = text.index('\n\ndef check_template_leftovers', start)
        text = text[:start] + '''def check_wanted_notes(notes: dict, vault: Path, excludes=None) -> list:
    from vault_paths import VaultIndex, wikilinks
    index = VaultIndex(vault)
    excludes = excludes or _NO_EXCLUDES
    issues = []
    for rel, note in notes.items():
        if excludes.skip_link_scan(Path(rel).as_posix()):
            continue
        for link in wikilinks(note["content"]):
            resolved = index.resolve(link, rel)
            if resolved["status"] in {"resolved", "directory"}:
                continue
            issues.append({"type": "wanted_note", "severity": "info",
                           "message": f"[[{link}]] - {resolved['status']} in {rel}", "files": [rel]})
    return issues
''' + text[end:]
    elif rel == 'merge_notes.py':
        start = text.index('def apply_merge(vault: Path, result: MergeResult) -> None:')
        end = text.index('\n\ndef list_health_pairs', start)
        text = text[:start] + '''def apply_merge(vault: Path, result: MergeResult) -> None:
    raise RuntimeError("Legacy merge --apply is disabled. Use codex_vault.py merge-plan, review its exact contents and auxiliary paths, then batch apply the authorized plan.")
''' + text[end:]
    elif rel == 'research/lib/vault.py':
        # Preserve formatting helpers, but never execute legacy hidden log/daily writes.
        for name in ('write_note', 'append_to_log', 'append_to_daily'):
            start = text.index('def ' + name + '(')
            body = text.index('\n', start)
            end = text.find('\n\ndef ', body)
            if end < 0:
                end = len(text)
            message = ('Legacy provider autosave is disabled in Codex. Use the collector no-save mode, '
                       'then prepare an explicit native batch using the selected vault folder map.')
            text = text[:body] + '\n    raise RuntimeError(' + repr(message) + ')\n' + text[end:]
    return text


def patch_reference(rel, text):
    if rel == "ai-first-rules.md":
        text = text.replace("summary in plain English", "summary in the owner's preferred language (Chinese or the source language when appropriate)")
    elif rel == "write-rules.md":
        start = text.index("## Batch writes\n")
        end = text.index("## Search Before Write\n", start)
        text = text[:start] + "## Batch writes\n\nUse references/batch-operations.md for multi-file changes and recovery. Prepare exact target contents and before/after hashes, include operation metadata in scope, and apply only the authorized plan. Existing authorization remains valid; do not ask again per bullet. Recheck targets and report partial completion on failure. This provides recoverable batches, not cross-file atomicity or an approval certificate.\n\n" + text[end:]
    return text
