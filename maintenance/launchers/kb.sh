#!/bin/sh
# Generated from the reviewed runtime configuration. No migration fallback.
set -eu
core=@@CORE_SH@@
python=@@PYTHON_SH@@
default_vault=@@VAULT_SH@@
if [ ! -f "$core/scripts/codex_vault.py" ]; then
    printf '%s\n' "kb: installed helper is missing: $core/scripts/codex_vault.py" >&2
    exit 1
fi
if [ ! -x "$python" ]; then
    printf '%s\n' "kb: configured interpreter is unavailable: $python" >&2
    exit 1
fi
export OBSIDIAN_NO_STAR_PROMPT=1
exec "$python" -I -X utf8 -B "$core/scripts/codex_vault.py" --vault "$default_vault" "$@"
