# Brick Owl for Home Assistant

Brings your Brick Owl store into Home Assistant: open orders, what is waiting
to be picked or shipped, orders you placed as a buyer, and your inventory's
size, listed value and cost basis. It only reads data. What you do with it
(dashboards, notifications, automations) is up to you.

> **Not affiliated with Brick Owl, BrickLink or the LEGO Group.** Data comes
> from the [Brick Owl](https://www.brickowl.com) API.
>
> LEGO® is a trademark of the LEGO Group, which does not sponsor, authorize or endorse this project.

A sibling integration, [BrickLink for Home Assistant](https://github.com/bourboqui/ha-bricklink),
offers the same sensors for BrickLink stores.

## Installation

### From the Home Assistant marketplace

Brick Owl is listed in the Home Assistant marketplace (HACS), so there is no
link to add.

1. In Home Assistant, go to **Settings → Marketplace** (or open **HACS** on
   older versions).
2. Search for **Brick Owl**, open it and click **Install** (**Download** in
   HACS).
3. Restart Home Assistant if asked (**Settings → ⋮ → Restart Home
   Assistant**).
4. Go to **Settings → Devices & services → Add integration → Brick Owl**.
   Enter your API key (see below) and submit.

### If it doesn't show up in the search

New listings can take a few hours to appear. Until then, add the repository
by its link:

```text
https://github.com/bourboqui/ha-brickowl
```

* **Marketplace:** **Settings → Marketplace → Add from link**, paste the link,
  then install as above.
* **HACS:** open the menu (⋮) → **Custom repositories**, add the link as an
  **Integration**, then download **Brick Owl** as above.

### Manual

Copy `custom_components/brickowl` into your Home Assistant
`config/custom_components/` folder and restart.

## Getting an API key

The API Keys page has an address unique to your account, so start from the
API documentation:

1. Sign in to Brick Owl and open <https://www.brickowl.com/api_docs>.
2. Click the **API Keys** link at the top of the page.
3. Create a key that can read orders and inventory, and note the **name**
   you give it.
4. In the setup form, enter the key's **name** exactly as it appears on
   Brick Owl, then paste the **key**. The form links to the same page.

Brick Owl checks that every request carries the name of the key it uses,
so the setup form asks for both, and the name must match exactly.

### Updating from 0.1.4 or earlier

Version 0.1.4.1 adds the key's name. After updating, the integration stops
until you enter it; your sensors, their history and your dashboards are
kept.

1. Restart Home Assistant after the update, if asked.
2. Go to **Settings → Devices & services**. Brick Owl shows **Reconfigure**
   (or a "re-authentication required" notice); click it.
3. On Brick Owl, open <https://www.brickowl.com/api_docs> while signed in
   and click **API Keys** at the top. Find the key you use for Home
   Assistant and its name, or create a new key and note its name.
4. Enter the name exactly as it appears on Brick Owl, paste the key, and
   submit.

## Sensors

All entities belong to one service device named after the store. Every entity
can be disabled; those marked *off* start disabled and can be turned on in the
entity settings.

### Orders you received

| Sensor | Default | Notes |
|---|---|---|
| Open orders | on | Attributes: `by_status` counts and an `orders` list (ID, status, date, lots, pieces, subtotal; up to 50, newest first) |
| Open order lots / pieces | on | |
| Open order value | on | Sum of order subtotals |
| Orders to pick | on | With `orders` list |
| Lots to pick / Pieces to pick | on | |
| Value to pick | off | |
| Orders to ship | on | With `orders` list |
| Lots to ship / Pieces to ship | on | |
| Value to ship | off | |
| Latest open order | on | Timestamp of the newest open order; `order_id` attribute. Changes when a new order arrives |
| Oldest order to ship | on | Timestamp, handy for "ship within N days" reminders |
| Oldest order to pick | off | |
| Orders *STATUS* | off | One per status in your mapping |

### Orders you placed (inbound)

| Sensor | Default |
|---|---|
| Inbound orders (with `by_status` and `orders`) | on |
| Inbound lots / pieces / value | off |

### Inventory

| Sensor | Default | Notes |
|---|---|---|
| Inventory lots / pieces | on | |
| Inventory value | on | Quantity × asking price (after any store sale), across all lots including unlisted ones |
| Inventory cost basis | on | Quantity × *My Cost*; `lots_with_cost` attribute. Brick Owl leaves *My Cost* empty unless you fill it in, so this sensor only appears once some lots have one |
| New / used pieces in inventory | off | |
| Unlisted lots / pieces | off | Lots not for sale |

### Buttons

**Refresh orders** and **Refresh inventory** fetch fresh data immediately.

Two more buttons, under **Configuration** on the store's device page, change
which sensors are shown:

* **Show all sensors** turns on every sensor of the store that is disabled or
  hidden, including the ones that start out disabled. Home Assistant reloads
  the integration about 30 seconds later, and the new sensors appear then.
  Showing more sensors does not cost extra API calls.
* **Hide optional sensors** turns off again only the sensors that start out
  disabled (the rarely used ones and the per-status counts). Sensors that are
  on by default stay on, even if you had turned them off before.

No buyer names, addresses or emails are read into Home Assistant.

## Options

Open **Settings → Devices & services → Brick Owl → Configure**:

| Option | Default | |
|---|---|---|
| Order poll interval | 10 min | Minimum 5 |
| Inventory poll interval | 60 min | Minimum 30 |
| Open order statuses | Pending, Payment Submitted, Payment Received, Processing, Processed, On Hold | |
| To pick statuses | Payment Received | |
| To ship statuses | Processing, Processed | |
| Track inbound orders | on | Turn off if you never buy, to save API calls |
| Inbound order statuses | Pending … On Hold | Adding *Shipped* counts every past purchase, since Brick Owl has no "filed" flag |

The default pick/ship mapping reflects one seller's workflow; adjust it to
match yours.

## API usage

Brick Owl allows 600 requests a minute and sets a daily quota per endpoint:
2,000 a day for the order list and 10,000 for the inventory list. An order
refresh reads the store's order list in one call (two with inbound tracking)
and sorts the orders by status locally; an inventory refresh costs one call.
At the defaults that is about 290 order-list calls a day, so other tools
sharing your API key have about 1,700 left. Brick Owl does not report how
many calls have been used.

The order list returns at most 5,000 orders. Stores with more lose the
oldest from the counts, and a warning is logged.

Brick Owl's order list does not include a currency, so order values use your
Home Assistant currency.

## Attribution

Brick Owl asks API users to credit Brick Owl and link to it when showing its
catalog data. These sensors show only your own counts and totals, not catalog
data, but every entity still carries the attribution
"Data provided by Brick Owl (https://www.brickowl.com)". If you build
dashboards that show Brick Owl catalog details, keep the credit and link.

## Troubleshooting

* **Re-authentication requested:** Brick Owl rejected the API key. Create a
  new key from the **API Keys** link on the API documentation page and enter
  it.
* **Inbound sensors unavailable:** the purchases request failed; the log says
  why. The store sensors keep working. Reading purchases uses an endpoint
  option that has not been confirmed yet; turn off *Track inbound orders* if
  it does not work for your account.
* To report a bug or ask for a feature, [open an issue](https://github.com/bourboqui/ha-brickowl/issues/new/choose)
  and fill in the form. Home Assistant's log page also links there from this
  integration's errors. Attach diagnostics (integration page → ⋮ →
  **Download diagnostics**); they contain counts and settings only, never
  your key. Issues are public, so remove customer details from anything you
  paste.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Support

If this integration saves you time, you can
[buy me a coffee](https://buymeacoffee.com/bourboqui).

[![Buy me a coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-support-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/bourboqui)

## License

[Apache 2.0](LICENSE). See [NOTICE](NOTICE) for trademark notices.

LEGO® is a trademark of the LEGO Group, which does not sponsor, authorize or endorse this project.
