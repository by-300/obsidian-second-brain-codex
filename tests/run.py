"""Offline acceptance tests for the installed demo. Run with .demo/runtime/bin/python."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / ".agents/skills/obsidian-second-brain-pro"
KB = PACKAGE / "bin/kb"
DECISION = "Decisions/纸舟读书会.md"
PROPOSAL = "Notes/改期建议.md"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): (sha(p) if p.is_file() else "directory")
            for p in sorted(folder.rglob("*"))}


class DemoTests(unittest.TestCase):
    def setUp(self):
        stage = tempfile.TemporaryDirectory(prefix="kb-check-")
        self.addCleanup(stage.cleanup)
        self.work = Path(stage.name).resolve()
        self.vault = self.work / "中文 空格"
        shutil.copytree(ROOT / "examples/demo-vault", self.vault)

    def run_kb(self, *args, ok=True, default=False):
        env = dict(os.environ, OBSIDIAN_VAULT_PATH=str(self.work / "different vault"))
        prefix = [] if default else ["--vault", self.vault]
        process = subprocess.run([KB, *prefix, *args], env=env, capture_output=True, text=True)
        self.assertEqual(process.returncode == 0, ok, process.stdout + process.stderr)
        return json.loads(process.stdout)

    def save_json(self, name, data):
        path = self.work / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def plan(self, changes):
        result = self.run_kb("batch", "plan", self.save_json("changes.json", changes))
        return self.save_json("plan-" + result["id"] + ".json", result)

    def test_default_vault_ignores_inherited_vault_setting(self):
        result = self.run_kb("doctor", default=True)
        self.assertEqual(Path(result["vault"]["path"]), ROOT / ".demo/vault")
        self.assertTrue(result["package"]["ok"])
        self.assertTrue(all(result["dependencies"].values()))
        self.assertEqual(result["launcher"]["state"], "ok")
        self.assertFalse(result["network_called"])

    def test_all_workflows_are_routed_and_documented(self):
        roster = set(json.loads((PACKAGE / "UPSTREAM.json").read_text())["commands"])
        self.assertEqual(len(roster), 46)
        catalog = (ROOT / "docs/workflows.md").read_text(encoding="utf-8")
        links = re.findall(r"\[([a-z-]+)\]\((\.\./(?:vendor/upstream|maintenance)/commands/[a-z-]+\.md)\)", catalog)
        self.assertEqual({n for n, path in links}, roster)
        self.assertEqual(len(links), 46)
        for name, path in links:
            self.assertTrue((ROOT / "docs" / path).is_file())
            self.assertIn(name, (PACKAGE / "SKILL.md").read_text())
            source = (PACKAGE / "skills" / name / "SKILL.md").read_text()
            metadata = yaml.safe_load(source.split("---", 2)[1])
            self.assertEqual(metadata["name"], name)
            self.assertTrue(metadata["description"].strip())
        self.assertTrue((PACKAGE / "skills/obsidian-core/SKILL.md").is_file())

    def test_find_read_and_cite_both_sources_without_writes(self):
        before = snapshot(self.vault)
        result = self.run_kb("lookup", "纸舟读书会", "--clauses")
        self.assertFalse(result["embedding_called"])
        hits = {hit["path"]: hit for hit in result["results"]}
        for path, claim in [(DECISION, "5 月 16 日举行"), (PROPOSAL, "5 月 23 日，仍待确认")]:
            reading = self.run_kb("read", path, "--revision", hits[path]["revision"])
            cite = self.run_kb("cite", path, "--start-line", "2", "--end-line", "2",
                               "--revision", reading["revision"])
            self.assertEqual(cite["citation"]["line_start"], 2)
            self.assertEqual(cite["revision"], sha(self.vault / path))
            self.assertIn(claim, cite["content"])
        self.assertEqual(snapshot(self.vault), before)

    def test_stale_citation_requires_rereading(self):
        first = self.run_kb("read", DECISION)
        path = self.vault / DECISION
        path.write_text("# 后续更正\n新的来源版本\n", encoding="utf-8")
        error = self.run_kb("cite", DECISION, "--start-line", "2", "--end-line", "2",
                            "--revision", first["revision"], ok=False)
        self.assertEqual(error["error_code"], "REVISION_CHANGED")
        self.assertIsNone(error["citation"])
        self.assertEqual(self.run_kb("read", DECISION)["revision"], sha(path))

    def test_preview_is_read_only_and_subset_apply_is_idempotent(self):
        before = snapshot(self.vault)
        changes = [{"path": "Notes/新卡片.md", "content": "# 排练\n", "expected_sha256": None},
                   {"path": PROPOSAL, "content": "# 未批准的替换\n"}]
        full = self.plan(changes)
        preview = self.run_kb("batch", "preview", full)
        self.assertEqual([x["path"] for x in preview["changes"]], [c["path"] for c in changes])
        self.assertIn("+# 排练", preview["changes"][0]["diff"])
        self.assertTrue(preview["auxiliary_paths"])
        self.assertEqual(snapshot(self.vault), before)
        selected = self.plan(changes[:1])
        self.assertEqual(self.run_kb("batch", "status", selected)["state"], "not_started")
        self.run_kb("batch", "preview", selected)
        receipt = self.run_kb("batch", "apply", selected)
        self.assertEqual(receipt["completed"], [changes[0]["path"]])
        self.assertEqual(self.run_kb("batch", "status", selected)["state"], "complete")
        self.assertEqual(self.run_kb("read", changes[0]["path"])["content"], "# 排练\n")
        self.assertEqual(sha(self.vault / PROPOSAL), before[PROPOSAL])
        after = snapshot(self.vault)
        self.assertEqual(self.run_kb("batch", "apply", selected), receipt)
        self.assertEqual(snapshot(self.vault), after)

    def test_preview_and_apply_reject_drift(self):
        plan = self.plan([{"path": PROPOSAL, "content": "修订\n"}])
        (self.vault / PROPOSAL).write_text("独立编辑\n", encoding="utf-8")
        before = snapshot(self.vault)
        self.run_kb("batch", "preview", plan, ok=False)
        self.run_kb("batch", "apply", plan, ok=False)
        self.assertEqual(snapshot(self.vault), before)

    def test_rollback_restores_bytes_and_permissions(self):
        path = self.vault / PROPOSAL
        path.chmod(0o640)
        original = path.read_bytes()
        plan = self.plan([{"path": PROPOSAL, "content": "# 已选修订\n"},
                          {"path": "Notes/附页.md", "content": "新页面\n"}])
        self.run_kb("batch", "apply", plan)
        self.assertEqual(self.run_kb("batch", "rollback", plan)["state"], "rolled_back")
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)
        self.assertFalse((self.vault / "Notes/附页.md").exists())

    def test_rollback_preserves_later_edits(self):
        plan = self.plan([{"path": PROPOSAL, "content": "版本二\n"},
                          {"path": DECISION, "content": "版本二\n"}])
        self.run_kb("batch", "apply", plan)
        (self.vault / PROPOSAL).write_text("较晚的人工编辑\n", encoding="utf-8")
        before = snapshot(self.vault)
        self.run_kb("batch", "rollback", plan, ok=False)
        self.assertEqual(snapshot(self.vault), before)

    def test_interrupted_batch_can_resume(self):
        scripts = str(PACKAGE / "skills/obsidian-core/scripts")
        sys.path.insert(0, scripts)
        try:
            import vault_batch
        finally:
            sys.path.remove(scripts)
        paths = ["Notes/第一项.md", "Notes/第二项.md"]
        plan_file = self.plan([{"path": path, "content": "记录\n"} for path in paths])
        original_writer = vault_batch.atomic_write

        def simulate_interruption(target, data, **kwargs):
            if target == self.vault / paths[1]:
                raise OSError("simulated interruption")
            return original_writer(target, data, **kwargs)

        with patch.object(vault_batch, "atomic_write", simulate_interruption):
            with self.assertRaisesRegex(OSError, "simulated interruption"):
                vault_batch.apply(json.loads(plan_file.read_text()))
        partial = self.run_kb("batch", "status", plan_file, ok=False)
        self.assertEqual(partial["state"], "partial")
        self.assertEqual(partial["completed"], paths[:1])
        self.assertFalse((self.vault / paths[1]).exists())
        final = self.run_kb("batch", "apply", plan_file)
        self.assertEqual(final["state"], "complete")
        self.assertEqual(final["completed"], paths)

    def test_raw_copy_version_and_processing_receipt(self):
        source = self.work / "演示原稿.txt"
        source.write_bytes("第一版\r\n".encode("utf-8"))
        copy = "raw/演示原稿.txt"
        prepared = self.run_kb("ingest-prepare", source, "--source-id", "demo-notes-001")
        self.assertEqual(prepared["raw_sha256"], sha(source))
        plan = self.plan([{"path": copy, "source_file": str(source)}])
        self.run_kb("batch", "apply", plan)
        self.assertEqual((self.vault / copy).read_bytes(), source.read_bytes())
        prepared_file = self.save_json("prepared.json", prepared)
        ledger = self.run_kb("ingest-finalize", prepared_file, copy, "--completeness", "complete")
        self.run_kb("batch", "apply", self.save_json("ledger.json", ledger))
        self.assertEqual(self.run_kb("ingest-prepare", source, "--source-id", "demo-notes-001")["status"], "already_processed")
        self.run_kb("batch", "plan", self.save_json("overwrite.json", [{"path": copy, "content": "重写"}]), ok=False)
        source.write_bytes("第二版\r\n".encode("utf-8"))
        self.assertEqual(self.run_kb("ingest-prepare", source, "--source-id", "demo-notes-001")["status"], "new_version")

    def test_builder_uses_only_reviewed_paths_and_detects_changed_upstream(self):
        source = self.work / "source"
        adapter = self.work / "adapter"
        shutil.copytree(ROOT / "vendor/upstream", source)
        shutil.copytree(ROOT / "maintenance", adapter)
        (source / "commands/unlisted.md").write_text("unlisted input")
        (adapter / "overrides/scripts/unlisted.py").write_text("unlisted input")
        out = self.work / "generated"
        args = [sys.executable, "-E", "-s", "-B", adapter / "build_codex.py",
                "--source", source, "--out", out, "--install-root", out,
                "--python-path", sys.executable, "--default-vault", self.vault]
        process = subprocess.run(args, capture_output=True, text=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertFalse(list(out.rglob("*unlisted*")))
        (source / "commands/obsidian-find.md").write_text("edited input")
        failed = self.work / "failed"
        args[args.index("--out") + 1] = failed
        process = subprocess.run(args, capture_output=True, text=True)
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("pinned revision", process.stderr)
        self.assertFalse(failed.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
