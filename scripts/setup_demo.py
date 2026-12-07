"""Build and check a project-local demo using only the checkout and Python."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / ".demo"
RUNTIME = DEMO / "runtime"
VAULT = DEMO / "vault"
PACKAGE = ROOT / ".agents/skills/obsidian-second-brain-pro"
ADAPTER = ROOT / "maintenance"
DEPENDENCIES = ROOT / "vendor/python"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inside(path):
    if path.is_symlink() or path.resolve() != path or not path.is_relative_to(ROOT):
        raise ValueError(f"Expected a checkout-local path without symbolic links: {path}")
    return path


def record(path, value):
    with tempfile.NamedTemporaryFile(dir=DEMO, mode="w", encoding="utf-8", delete=False) as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(f.name, path)


def source_identity():
    digest = hashlib.sha256()
    paths = {ADAPTER / rel for rel in read_json(ADAPTER / "adapter-files.json")}
    paths.update([ROOT / "scripts/setup_demo.py", DEPENDENCIES / "SOURCES.json"])
    for path in sorted(paths):
        digest.update(str(path.relative_to(ROOT)).encode() + b"\0")
        digest.update(bytes.fromhex(file_hash(inside(path))))
    for rel, expected in read_json(ADAPTER / "source-fingerprint.json").items():
        if file_hash(inside(ROOT / "vendor/upstream" / rel)) != expected:
            raise ValueError(f"Pinned upstream input differs: {rel}")
    return digest.hexdigest()


def prepare_dependencies(python):
    output = subprocess.check_output([python, "-I", "-B", "-c",
        "import sysconfig; print(sysconfig.get_path('purelib'))"], text=True)
    site = inside(Path(output.strip()))
    if not site.is_relative_to(RUNTIME):
        raise ValueError("Interpreter returned a site-packages directory outside the local runtime")
    for project in read_json(DEPENDENCIES / "SOURCES.json"):
        for rel, expected in project["files"].items():
            source = inside(DEPENDENCIES / rel)
            if file_hash(source) != expected:
                raise ValueError(f"Pinned Python dependency differs: {rel}")
            target = inside(site / rel)
            if not target.exists() or file_hash(target) != expected:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)


def setup():
    if sys.platform not in {"darwin", "linux"}:
        raise ValueError("The demo installer requires macOS or Linux")
    inside(DEMO).mkdir(exist_ok=True)
    with inside(DEMO / "setup.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        statefile = inside(DEMO / "setup.json")
        for path in (VAULT, RUNTIME, PACKAGE):
            inside(path)
        state = {"format": 1, "root": str(ROOT), "source": source_identity()}
        if statefile.exists():
            if read_json(statefile) != state:
                raise ValueError("Checkout moved or build inputs changed. Set up a fresh checkout and keep your current demo vault.")
        else:
            if any(path.exists() for path in (VAULT, RUNTIME, PACKAGE)):
                raise ValueError("An installation target already exists. Set up a fresh checkout to preserve existing data.")
            record(statefile, state)
        python = RUNTIME / "bin/python"
        if not python.is_file():
            base_python = Path(sys._base_executable).resolve()
            subprocess.run([base_python, "-I", "-m", "venv", "--without-pip", RUNTIME], check=True)
        prepare_dependencies(python)
        if not VAULT.is_dir():
            with tempfile.TemporaryDirectory(dir=DEMO) as stage:
                copy = Path(stage) / "vault"
                shutil.copytree(ROOT / "examples/demo-vault", copy)
                copy.rename(VAULT)
        launcher = PACKAGE / "bin/kb"
        if not PACKAGE.exists():
            subprocess.run([python, "-E", "-s", "-B", ADAPTER / "build_codex.py",
                "--source", ROOT / "vendor/upstream", "--out", PACKAGE,
                "--install-root", PACKAGE, "--default-vault", VAULT,
                "--python-path", python, "--launcher-path", launcher], check=True)
        result = subprocess.run([launcher, "--vault", VAULT, "doctor"], text=True, capture_output=True)
        if result.returncode:
            raise ValueError("Demo check failed. Run the project-local bin/kb doctor to inspect its report.")
        report = json.loads(result.stdout)
        print(f"Ready: {report['package']['checked']} package files verified; {VAULT}")
        print(f"Launcher: {launcher}")


if __name__ == "__main__":
    try:
        setup()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
