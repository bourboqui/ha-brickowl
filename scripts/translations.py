"""Build translations/en.json from strings.json, resolving [%key:...%] refs.

Custom integrations ship translations/en.json only; Home Assistant does not
resolve references for them at runtime. Run after editing strings.json:

    python scripts/translations.py          # write
    python scripts/translations.py --check  # fail if out of date (CI)
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys
from typing import Any

# The few Home Assistant common strings referenced from strings.json.
COMMON = {
    "common::config_flow::error::cannot_connect": "Failed to connect",
    "common::config_flow::error::invalid_auth": "Invalid authentication",
    "common::config_flow::error::unknown": "Unexpected error",
    "common::config_flow::abort::already_configured_account": "Account is already configured",
    "common::config_flow::abort::reauth_successful": "Re-authentication was successful",
}
REF = re.compile(r"^\[%key:([a-z0-9_:]+)%\]$")


def _lookup(tree: dict[str, Any], domain: str, key: str) -> str:
    if key in COMMON:
        return COMMON[key]
    prefix = f"component::{domain}::"
    if not key.startswith(prefix):
        raise KeyError(f"Unknown reference {key}")
    node: Any = tree
    for part in key[len(prefix) :].split("::"):
        node = node[part]
    return _resolve(tree, domain, node)


def _resolve(tree: dict[str, Any], domain: str, node: Any) -> Any:
    if isinstance(node, dict):
        return {k: _resolve(tree, domain, v) for k, v in node.items()}
    if isinstance(node, str) and (m := REF.match(node)):
        return _lookup(tree, domain, m.group(1))
    return node


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    (component,) = (root / "custom_components").iterdir()
    strings = json.loads((component / "strings.json").read_text())
    rendered = json.dumps(_resolve(strings, component.name, strings), indent=2) + "\n"
    target = component / "translations" / "en.json"
    if "--check" in sys.argv:
        if not target.exists() or target.read_text() != rendered:
            print(f"{target} is out of date; run python scripts/translations.py")
            return 1
        return 0
    target.write_text(rendered)
    return 0


if __name__ == "__main__":
    sys.exit(main())
