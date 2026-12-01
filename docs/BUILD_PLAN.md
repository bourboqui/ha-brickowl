# Build plan

This file is shared, byte for byte, by ha-bricklink and ha-brickowl. It
records what is done, what is still unconfirmed, and decisions to revisit.
Update it in both repos at once; `scripts/check_parity.py` checks that they
match.

## Status

| Step | State |
|---|---|
| Integration code, tests, CI workflows | Done |
| Tests, ruff, mypy, translations check, parity check | Pass locally and in CI |
| Hassfest and HACS validation | Pass on every pull request and on `main` |
| First live run against each API | Done (2026-11-28): installed from GitHub in Home Assistant; both stores read correctly |
| Visibility buttons checked live | Done (2026-11-28): every sensor turns on and off as expected |
| GitHub releases | Done: v0.1.0 to v0.1.4 in both repos |
| Repo description, topics, issues | Done: matching topics, issue forms for bugs and features, blank issues off |
| Submission to the HACS default list | Done: approved and merged 2026-11-30 (hacs/default#15187 BrickLink, #15188 Brick Owl). Both are searchable in the Marketplace |
| README install steps | Done: lead with Marketplace search; add-by-link and custom repository kept as the fallback (reviewer's suggestion) |

### Review feedback (2026-11-29)

Both reviews asked for entity IDs that survive reauth: entities and the
device were keyed on the entry's unique ID, a hash of the credentials, so a
new token or API key orphaned every entity. The BrickLink review also asked
for all four credential fields to be masked, not only the two secrets.

Fixed in 0.1.4: entities and the device are keyed on the entry ID; entries
from 0.1.3 and earlier are migrated on startup (config entry version 1.2),
keeping entity IDs, names, areas and history; every credential field is a
password field. Released 2026-11-29; both pull requests were approved and
merged on 2026-11-30.

### Staying listed

Keep `main` passing HACS and Hassfest, keep at least one full release, and
keep the repos public with issues on. Archiving or renaming a repo removes
it from the list. The `bourboqui/default` fork and its branches are no
longer needed.

## Releases

Home Assistant's Marketplace offers an update only when a new GitHub
release is published. Raise the version in `manifest.json` and `VERSION` in
`api/client.py` together (a test checks they match), then run
`push_to_github.sh --full`. The repos can be on different versions: the
script releases each repo whose version has no release yet and skips the
other. A fix for one marketplace only takes a fourth number (0.1.4.1). Put
upgrade steps users must follow in `docs/release-notes/v<version>.md`; the
script puts them at the top of the release notes. Changes that do not touch the integration
(docs, issue templates) need no release: push, then merge with `-m`.

| Version | Date | Changes |
|---|---|---|
| 0.1.0 | 2026-11-28 | First release |
| 0.1.1 | 2026-11-28 | Empty order groups show 0 instead of unknown; Brick Owl order value works without a currency |
| 0.1.2 | 2026-11-28 | Show all sensors and Hide optional sensors buttons |
| 0.1.3 | 2026-11-28 | LEGO trademark notice (README, NOTICE, setup form, release notes); Buy Me a Coffee links |
| 0.1.4 | 2026-11-29 | HACS review fixes: entities and device keep their IDs after reauth (existing entries migrated); all credential fields masked |
| 0.1.4.1 | 2026-11-30 | Brick Owl only: setup asks for the API key's name and sends it as the User-Agent, which Brick Owl requires to match the key; existing entries are asked for it through reauth. BrickLink stays at 0.1.4 (it has the shared setup-form code, with no visible change) |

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

* **Brick Owl documentation** (supplied 2026-11-28; the docs page blocks
  automated readers). Statuses by ID: 0 Pending, 1 Payment Submitted,
  2 Payment Received, 3 Processing, 4 Processed, 5 Shipped, 6 Received,
  7 On Hold, 8 Cancelled. `order/list` defaults to 500 results (maximum
  5,000, with `offset`), and also takes `order_time`, `update_time` and
  `sort_by`. Daily quotas per user: `order/list` 2,000, `inventory/list`
  10,000, `webhook/register` 100; overall 600 requests a minute. No endpoint
  or header reports usage. Terms: every request must send a User-Agent
  unique to the tool, and personal data must be handled under GDPR.
* **BrickLink documentation** (read 2026-11-28): no call limit is stated,
  and no endpoint, header or response field reports usage. Push
  notifications exist: BrickLink POSTs to a callback URL set on the API
  registration page, or `GET /notifications` lists unread events. Events:
  new order, a *buyer* changing an order's status, order items changed, new
  message, new feedback. Seller-side status changes are not events.
  Delivery is not guaranteed.

## Still unconfirmed

* BrickLink: whether PAID and PACKED are the right "to pick" and "to ship"
  statuses. The store had no open orders when probed.
* BrickLink: whether the access token is bound to an IP address. Setup
  works when the token lists the address the setup form shows; what happens
  after the address changes has not been seen yet.
* Brick Owl: what `list_type=customer` returns. The test account had no
  purchases, so the list was empty.
* Brick Owl: whether `base_order_total`, used for order value, includes
  shipping. BrickLink's value is the item subtotal, without shipping.

Confirmed by the live run (2026-11-28): Brick Owl's `order_date` parses
correctly (latest and oldest order times show sensible ages), and the
order, lot, piece and inventory sensors read correctly on both stores.

## Proposed, not built

* **Push updates.** Brick Owl webhooks (order events, renewed daily, expire
  after 7 days) and BrickLink callbacks could trigger an immediate order
  refresh. Both need Home Assistant reachable from the internet, and
  neither is guaranteed, so polling stays. BrickLink sends no event when the
  seller moves an order to PACKED or SHIPPED, so its to-ship counts would
  still rely on polling.
* **API call counter.** Neither API reports usage, so the only option is a
  sensor counting this integration's own calls per day, to compare with the
  quota (Brick Owl `order/list`: 2,000 a day).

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
  It requests the maximum of 5,000 orders and logs a warning if it gets
  that many. Revisit for very large stores: `update_time` or `offset` could
  cut it down.
* **Brick Owl inbound leaves out Shipped**, because Brick Owl has no "filed"
  flag and Shipped would count every past purchase.
* **No orders shows 0; order value without a currency** (2026-11-29). An
  empty group reports 0 orders, lots, pieces and value, not unknown; the
  "latest" and "oldest" times stay unknown, since there is no date to show.
  Brick Owl's order list has no currency, so its order value is shown in
  Home Assistant's currency (Settings → System → General). Revisit if a
  store sells in a currency other than Home Assistant's.
