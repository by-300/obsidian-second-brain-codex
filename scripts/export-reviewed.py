"""Export one reviewed Git tree to a standalone, single-commit Git bundle."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def git(cwd, *args, **kwargs):
    return subprocess.run(["git", "-C", cwd, *args], check=True,
                          stdout=subprocess.PIPE, **kwargs).stdout


def export(args):
    root = Path(__file__).resolve().parents[1]
    if not re.fullmatch("[0-9a-fA-F]{40}", args.commit):
        raise ValueError("Supply the full reviewed commit SHA")
    if not re.fullmatch(r"(?:[0-9]+\+)?[A-Za-z0-9-]+@users\.noreply\.github\.com", args.email):
        raise ValueError("Use your GitHub-provided users.noreply.github.com commit email")
    if not args.author.strip() or any(ch in args.author for ch in "<>\r\n"):
        raise ValueError("Provide a public author name or GitHub handle")
    dst = args.output.absolute()
    if dst.exists() or dst.is_symlink():
        raise ValueError("Output already exists; select a new bundle path")
    tree = git(root, "rev-parse", "--verify", args.commit + "^{tree}").decode().strip()
    timestamp = git(root, "show", "-s", "--format=%ct", args.commit).decode().strip()
    env = dict(os.environ, GIT_AUTHOR_NAME=args.author, GIT_COMMITTER_NAME=args.author,
               GIT_AUTHOR_EMAIL=args.email, GIT_COMMITTER_EMAIL=args.email,
               GIT_AUTHOR_DATE=timestamp + " +0000", GIT_COMMITTER_DATE=timestamp + " +0000")
    with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
        repo = Path(tmp) / "reviewed.git"
        subprocess.run(["git", "init", "--bare", "-q", "-b", "main", repo], check=True)
        # Feeding only the tree includes its descendants, with no commit parents.
        pack = git(root, "pack-objects", "--stdout", "--revs", input=(tree + "\n").encode())
        git(repo, "index-pack", "--stdin", input=pack)
        commit = git(repo, "-c", "commit.gpgSign=false", "commit-tree", tree,
                     "-m", "Initial reviewed source snapshot", env=env).decode().strip()
        git(repo, "update-ref", "refs/heads/main", commit)
        if git(repo, "rev-list", "--count", "main").strip() != b"1":
            raise ValueError("Expected a single root commit")
        if git(repo, "rev-parse", "main^{tree}").decode().strip() != tree:
            raise ValueError("Exported source tree does not match")
        bundle = Path(tmp) / "reviewed.bundle"
        git(repo, "bundle", "create", bundle, "refs/heads/main", "HEAD")
        git(repo, "bundle", "verify", bundle, stderr=subprocess.PIPE)
        os.link(bundle, dst)
    print("Tree:", tree)
    print("Clean root commit:", commit)
    print("Bundle:", dst)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit", help="full SHA of the reviewed source commit")
    parser.add_argument("output", type=Path)
    parser.add_argument("--author", required=True, help="public author name")
    parser.add_argument("--email", required=True, help="GitHub noreply commit email")
    try:
        export(parser.parse_args())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
