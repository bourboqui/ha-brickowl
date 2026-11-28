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
* **BrickLink order list** (2026-11-28): carries `total_count` (pieces)
  and `unique_count` (lots), so no per-order detail call is needed. The
  `status` filter is applied on the server, including exclusions such as
  `-COMPLETED`. Purchases (`direction=out`) have the same fields.
* **Brick Owl order list** (2026-11-28): returns only `order_id`,
  `order_date`, `status`, `status_id`, `total_lots`, `total_quantity` and
  `base_order_total`; no currency or update time. It is not paged (`page=`
  is ignored); `limit=` is honoured. The `status` filter accepts an ID or a
  name. Statuses seen: Payment Received, Processing, Shipped, and
  **Received**, which was missing from the original list. The integration
  now reads the list once, unfiltered, and matches status names locally, so
  status IDs no longer matter. `list_type=customer` is recognised (it
  returned a different list from the store's).

## Still unconfirmed

* BrickLink: whether PAID and PACKED are the right "to pick" and "to ship"
  statuses. The store had no open orders when probed.
* BrickLink: whether the access token is bound to an IP address. Shows up on
  the first setup in Home Assistant.
* Brick Owl: what `list_type=customer` returns. The test account had no
  purchases, so the list was empty.
* Brick Owl: the format of `order_date` on the list. The parser accepts
  epoch seconds, ISO 8601 and "YYYY-MM-DD HH:MM:SS".
* Brick Owl: the exact names of statuses not yet seen (Awaiting Payment,
  Processed, On Hold, Cancelled, Pending Cancellation). A wrong name just
  never matches; it does not cause errors.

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
* **Brick Owl reads the whole order list every refresh** (2026-11-28). One
  unfiltered call replaced one call per status. The list carries every
  order, so its size grows with the store's history (26 orders when probed).
  Revisit for large stores: `limit=` or a status filter by name could cut
  it down.
* **Brick Owl inbound leaves out Shipped**, because Brick Owl has no "filed"
  flag and Shipped would count every past purchase.
