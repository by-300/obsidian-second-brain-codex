# Rebuild the Codex edition

Edit the public templates and helpers in this repository. The upstream input list is `source-fingerprint.json`. The adapter input list is `adapter-files.json`. The build reads the named files and verifies upstream SHA-256 values. Update these lists deliberately when changing the corresponding inputs.

Run `scripts/setup-demo.sh` from a clean checkout and `tests/run.py` with the demo interpreter. For a different install location, run `maintenance/build_codex.py --help` using Python 3.10 or newer and PyYAML. Supply a new output directory, the intended final install root, interpreter, target platform and an existing test vault. Build outside the upstream and adapter directories. The generated paths belong to that installation.

Keep the upstream license and attribution. Compare the workflow roster, generated references, read-only queries, write previews, replay and conflict recovery before tagging a release. The repository's `docs/configuration.md` describes upgrading and choosing a vault.
