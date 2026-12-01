"""Check that ha-bricklink and ha-brickowl stay in parity.

Run from either repo with the other checked out next to it:

    python scripts/check_parity.py ../ha-brickowl

Files listed in SHARED must be byte-identical. Everything marketplace-specific
belongs in the files listed in SPECIFIC, so a later merge stays mechanical.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

# Paths relative to custom_components/<domain>/ ("C:") or the repo root.
SHARED = [
    "C:__init__.py",
    "C:button.py",
    "C:config_flow.py",
    "C:coordinator.py",
    "C:diagnostics.py",
    "C:entity.py",
    "C:sensor.py",
    "C:api/errors.py",
    "C:api/models.py",
    "C:api/summary.py",
    "tests/__init__.py",
    "tests/conftest.py",
    "tests/test_config_flow.py",
    "tests/test_init.py",
    "tests/test_summary.py",
    "scripts/check_parity.py",
    "scripts/translations.py",
    ".github/workflows/tests.yml",
    ".github/workflows/validate.yml",
    ".github/CODEOWNERS",
    ".github/FUNDING.yml",
    ".github/ISSUE_TEMPLATE/bug_report.yml",
    ".github/ISSUE_TEMPLATE/config.yml",
    ".github/ISSUE_TEMPLATE/feature_request.yml",
    ".gitignore",
    "pyproject.toml",
    "requirements_test.txt",
    "CONTRIBUTING.md",
    "NOTICE",
    "docs/BUILD_PLAN.md",
]
# Allowed to differ (documented so reviewers know where to look).
SPECIFIC = [
    "C:const.py",
    "C:marketplace.py",
    "C:manifest.json",
    "C:strings.json",
    "C:translations/en.json",
    "C:brand/icon.png",
    "C:api/__init__.py",
    "C:api/client.py",
    "tests/common.py",
    "tests/test_api.py",
    "tests/fixtures/",
    "hacs.json",
    "README.md",
]


def _component(repo: Path) -> Path:
    (component,) = (repo / "custom_components").iterdir()
    return component


def _resolve(repo: Path, rel: str) -> Path:
    if rel.startswith("C:"):
        return _component(repo) / rel[2:]
    return repo / rel


def _keys(node: object, prefix: str = "") -> set[str]:
    if isinstance(node, dict):
        out: set[str] = set()
        for k, v in node.items():
            out |= _keys(v, f"{prefix}{k}.")
        return out
    return {prefix.rstrip(".")}


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    here = Path(__file__).resolve().parent.parent
    there = Path(sys.argv[1]).resolve()
    problems: list[str] = []
    for rel in SHARED:
        a, b = _resolve(here, rel), _resolve(there, rel)
        if not a.exists() or not b.exists():
            problems.append(f"missing: {rel}")
        elif a.read_bytes() != b.read_bytes():
            problems.append(f"differs: {rel}")

    # Translation keys must match even though the wording differs.
    for name in ("strings.json", "translations/en.json"):
        ka = _keys(json.loads((_component(here) / name).read_text()))
        kb = _keys(json.loads((_component(there) / name).read_text()))
        # Credential field names (and their descriptions) are allowed to differ.
        cred = {
            k
            for k in ka ^ kb
            if any(
                f".step.{step}.{part}." in k
                for step in ("user", "reauth_confirm")
                for part in ("data", "data_description")
            )
        }
        if extra := (ka ^ kb) - cred:
            problems.append(f"{name} keys differ: {sorted(extra)}")

    for p in problems:
        print(p)
    print("parity OK" if not problems else f"{len(problems)} parity problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
