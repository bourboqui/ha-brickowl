# Contributing

Thanks for helping. This file is identical in
[ha-bricklink](https://github.com/bourboqui/ha-bricklink) and
[ha-brickowl](https://github.com/bourboqui/ha-brickowl).

## Two repos, one design

The two integrations are kept in strict parity so they can be merged one day.

* Marketplace-specific code lives only in `const.py`, `marketplace.py`,
  `api/client.py` (plus `api/oauth.py` for BrickLink), `api/__init__.py`,
  `manifest.json`, `strings.json`, the icon, `tests/common.py`,
  `tests/test_api.py` and `tests/fixtures/`.
* Every other file is byte-identical between the repos. A change to one of
  them must land in both.
* Check with the other repo cloned next to this one:

  ```bash
  python scripts/check_parity.py ../ha-brickowl   # or ../ha-bricklink
  ```

## Layout

```
custom_components/<domain>/
  api/            HA-free client: no homeassistant imports allowed here
  __init__.py     setup / unload
  coordinator.py  orders (fast) and inventory (slow) coordinators
  config_flow.py  credentials, reauth, options
  sensor.py, button.py, diagnostics.py, entity.py
  const.py, marketplace.py   marketplace-specific values and client factory
  strings.json, translations/en.json, brand/
tests/
```

## Development setup

Python 3.14 is required (Home Assistant 2026.10).

```bash
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements_test.txt
```

Before pushing, run what CI runs:

```bash
ruff check . && ruff format --check .
python scripts/translations.py --check
mypy custom_components
pytest
```

Edit `strings.json`, then run `python scripts/translations.py` to regenerate
`translations/en.json`; Home Assistant only reads the latter for custom
integrations.

## Test data and secrets

* Never commit credentials. `BL-Cred.json`, `BO-cert.json` and
  `api_snapshots/` are git-ignored for that reason.
* Test fixtures must be fully invented or anonymized: no real buyer names,
  usernames, addresses, emails, phone numbers or order IDs.

## Releases

1. Bump `version` in `manifest.json`.
2. Commit, tag `vX.Y.Z`, and publish a **GitHub release** (HACS needs a
   release, not just a tag).
