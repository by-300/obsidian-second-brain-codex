"""Show the text a reviewed batch would change without writing to the vault."""
import base64
from difflib import unified_diff

from vault_batch import digest, file_mode, validate_plan
from vault_paths import inside

MAX_DIFF_BYTES = 256_000
MAX_DIFF_LINES = 300


def preview(vault, plan):
    root = validate_plan(plan)
    if root != vault:
        raise ValueError("plan targets a different vault")
    changes = []
    for item in plan["changes"]:
        path = inside(root, item["path"])
        previous = path.read_bytes() if path.exists() else None
        previous_hash = digest(previous) if previous is not None else None
        if previous_hash != item["before_sha256"] or (
            "before_mode" in item and file_mode(path) != item["before_mode"]
        ):
            raise ValueError("target changed after planning: " + item["path"])
        proposed = base64.b64decode(item["data_base64"], validate=True) if item["action"] == "write" else None
        old, new = previous or b"", proposed or b""
        entry = {key: item[key] for key in ("path", "action", "before_sha256", "after_sha256")}
        if max(len(old), len(new)) > MAX_DIFF_BYTES or b"\0" in old or b"\0" in new:
            entry["preview"] = "binary or large file; inspect the source and hashes separately"
        else:
            try:
                left, right = old.decode("utf-8").splitlines(keepends=True), new.decode("utf-8").splitlines(keepends=True)
            except UnicodeDecodeError:
                entry["preview"] = "non-UTF-8 content; inspect the source and hashes separately"
            else:
                lines = list(unified_diff(left, right, fromfile="before/" + item["path"],
                                          tofile="after/" + item["path"], lineterm="\n"))
                entry["diff"] = "".join(lines[:MAX_DIFF_LINES])
                entry["truncated"] = len(lines) > MAX_DIFF_LINES
        changes.append(entry)
    return {"ok": True, "mode": "read-only", "plan_sha256": plan["sha256"],
            "changes": changes, "auxiliary_paths": plan["auxiliary_paths"]}
