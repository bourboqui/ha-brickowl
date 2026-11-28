# Build plan

This file is shared, byte for byte, by ha-bricklink and ha-brickowl. It
records what is done, what is still unconfirmed, and decisions to revisit.
Update it in both repos at once; `scripts/check_parity.py` checks that they
match.

## Status

| Step | State |
|---|---|
| Integration code, tests, CI workflows | Done |
| Tests, ruff, mypy, translations check, parity check | Pass locally |
| Hassfest and HACS validation | Not run yet (GitHub Actions only) |
| First live run against each API | Not done |
| GitHub release, repo description, topics, issues | Not done |
| Submission to the HACS default list | Not done |

## Confirmed against live data

* **Brick Owl inventory** (2026-11-28): `inventory/list` works; `lot/*`
  methods return 404. Without `active_only=0` it skips unlisted lots.
  `my_cost` is null on every lot. `price` equals `final_price` (after any
  store sale); `base_price` is the price before it. `con` is "new" or
  "used"; `full_con` adds a grade, such as "usedg".
* **BrickLink inventory** (2026-11-28): `GET /inventories` ignores
  `page_size` and returns the whole inventory at once. `my_cost` is 0.0000
  on lots with no cost entered.
* **BrickLink order detail**: includes `total_count` (pieces) and
  `unique_count` (lots).

## Still unconfirmed

* BrickLink: whether the order *list* carries `total_count` and
  `unique_count`, as the detail does.
* BrickLink: whether PAID and PACKED are the right "to pick" and "to ship"
  statuses for this store's workflow.
* BrickLink: whether the access token is bound to an IP address.
* Brick Owl: whether `order/list` takes the status as an ID or a name, and
  whether it pages.
* Brick Owl: whether `list_type=customer` returns orders placed as a buyer.

## Decisions to review later

* **Zero cost means no cost on BrickLink** (2026-11-28). BrickLink cannot
  tell "cost entered as 0" apart from "no cost entered", so 0 is treated as
  not set, to match Brick Owl's null. Effect: lots at 0 are left out of the
  cost basis and `lots_with_cost`, and the cost sensor is not created until
  some lot has a cost. Revisit if real zero-cost lots (such as free bulk) need
  to count. Code: `_cost()` in ha-bricklink `api/client.py`.
* **Inventory value includes unlisted lots** (2026-11-28). Value is quantity
  times asking price across every lot, listed or not, in both integrations.
  Revisit if a listed-only value is more useful.
* **Brick Owl inbound leaves out Shipped**, because Brick Owl has no "filed"
  flag and Shipped would count every past purchase.
