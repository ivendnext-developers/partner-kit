<!-- Source: ivendnext/iVendNext_PWA docs/extending/price_check.md @ b36471ac3a54, copied unchanged except the links: its one home is there; a defect here is a defect there: report it through the feedback forms (feedback/README.md in this repository), and we take it to the product's board. -->
# Price check — a scanned code's item, its price and the offer on it

**Who this is for:** whoever builds a screen away from the till that says what an item costs: a price checker
on the sales floor, a shelf audit, a clerk's phone. It is a read, not an extension point: it writes nothing.

## The call

`GET` or `POST` `/api/method/ivendnext_mpos.api.v1.price_check`:

```json
{"search_value": "8116000000017",
 "args": {"qty": 1, "doctype": "Sales Invoice", "company": "Coast Retail", "warehouse": "Harbour Mall - CR",
          "selling_price_list": "Standard Selling", "currency": "USD", "conversion_rate": 1,
          "customer": "Walk-in", "transaction_date": "2027-01-15", "ignore_pricing_rule": 1},
 "with_offer": 1}
```

The answer (over HTTP, under `message`):

```json
{"scan": {"item_code": "PARKA-M", "barcode": "8116000000017", "uom": null},
 "price": {"item_code": "PARKA-M", "item_name": "Winter parka, M", "uom": "Nos", "price_list_rate": 120.0},
 "offer": "Winter outerwear: 30% off"}
```

| Part | What it is |
|---|---|
| `scan` | what the code named: an item's barcode, a serial number, a batch, or a price-and-weight label, read as the till reads it. A label's own price and weight are in `scan.label`, to show and nothing more. Empty when nothing matched |
| `price` | the item for one unit, in the barcode's unit; `price_list_rate` is its price before any promotion, 0 when there is none (*no price*, never *free*). See *The price*. `null` when nothing matched. A caller who may read sales gets the whole answer of a sale's line, more keys than these |
| `offer` | only when you send `with_offer`. See below |

Never send a `rate`: with the site's *auto-insert price* setting on, the pricer may then write a price row.

## The price

`price_list_rate` is what the store's till rings for one unit, before any promotion. Up to release 26.12 it is the
price on the list you send. From release 27.1.0 it is read as the till reads it:

1. **For whom:** the store's walk-in customer (the *Cash Customer* of `args.warehouse`). Name another customer in
   `args.customer` and it is hers. The default customer of one of the store's till profiles counts as the walk-in.
2. **On which list:** that customer's own *Default Price List*, or, where she has none, her customer group's; else
   the `selling_price_list` you send, which is the till profile's. An item that her list lacks takes the price of the
   site's default list, where *Selling Settings* falls back to it, then of the one you send. A price row for that
   customer alone comes first on each list.
3. **In which money:** `args.currency`, the till's, converted by the site's rate where the list is in another.

So at a store whose walk-in has a price list of its own (an airport store, a trade counter) the figure is not the one
on the list you sent: it is the till's. Where the customer has no list, no group's list and no price row of its own,
the figure is as before. Send `selling_price_list`, `currency` and `warehouse`: with no `warehouse` the walk-in is
not known, and the customer you name decides, or the list you send; with either of the others missing, or with
another `price_list` (a buying one), the figure is that of the list alone. When no lot is scanned, a lot with a price
of its own is not in it.

## The offer (from release 27.1.0)

`offer` is the words of the offer on that item: the promotion's *Description*, else its name. It is the **first
promotion the store's tills try** that is on at that moment at the store in `args.warehouse` and names the item:
the item itself in the unit priced, or its own item group. `null` means that no offer names it.

**No key at all means *not known*,** never *none*: `args` names no `warehouse`, your user may not read
*Promotion Bonus Buys Master*, the site could not read its promotions, or it is on an earlier release, which drops
`with_offer`. The price answers either way. Say then what you say with no offer key today.

- **Its words carry its conditions.** *Buy 2, get 1 free* and *half price when you spend 20* are named with one
  unit in hand. Show the words as they are, and say that the price beside them does not include the offer.
- **Not named:** an offer on the whole sale or on any item; one on another unit (the case, when a single is scanned)
  or on a parent group; one on some lots or serial numbers, unless the code scanned carries that lot or number (the
  till puts the lot that expires first on a new line, so a marked-down one may ring there); a second offer on the same
  item; goods sold by weight, because a promotion marks down whole units (a pack under one kilo pays in full; a
  heavier one still gets the offer on its whole kilos at the till).
- **For whom:** the customer the price is for: her customer group may be left out of an offer, or she may have had it
  once already.

The till's catalogue marks an item by the same rule. Its item card shows the price of one unit where an offer cuts
one, with that offer's words, and otherwise these words.

## Rights and refusals

*Read* on *Item* and *Item Price*, and for the offer on *Promotion Bonus Buys Master*. Never ask for *Read* on
*Sales Invoice* to get there: it opens every invoice to your service. A User Permission on the warehouse, the price
list or the customer you name holds. The walk-in's own list, or the named customer's, is the store's answer: it is
read whatever list your user is tied to. 417 means that the site will not price that item (disabled, past its end of
life, a template).
