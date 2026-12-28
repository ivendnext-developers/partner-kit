<!-- Source: ivendnext/iVendNext_PWA docs/extending/promotion_conflicts.md @ fdbdb604a7c8, copied unchanged except the links: its one home is there; a defect here is a defect there: report it through the feedback forms (feedback/README.md in this repository), and we take it to the product's board. -->
# Clashing promotions — what else runs on a promotion's goods, and what sells below cost

**Who this is for:** whoever builds an app that makes or plans promotions. A person who sets one up wants to know,
before its first day, whether another offer takes the same goods first and whether it loses money. The till app
answers both by the till's own rules, so an app asks it and never works them out from the records.

The same answer stands behind *Check this offer* on the promotion's own form, in sentences.

## The call

`GET` or `POST` `/api/method/ivendnext_mpos.api.v1.promotion_conflicts`, with `promotion`, the promotion's name. It
may be switched off, or start next month. From release 27.1.0.

The answer (over HTTP, under `message`):

```json
{"promotion": "GARDEN-WEEK", "description": "Garden week", "active": false,
 "window": ["2027-05-03", "2027-05-09"],
 "overlaps": [{"promotion": "SPRING", "description": "Spring", "items": ["SPADE"], "shared_items": 1,
               "applies_first": "SPRING", "note": "Spring goes first; the other skips the lines it took"}],
 "stacks": [],
 "below_cost": [{"item": "SPADE", "item_name": "Spade", "side": "get", "uom": "Nos",
                 "price": 20.0, "promoted_price": 10.0, "price_currency": "EUR",
                 "without_tax": 8.26, "cost": 9.5, "currency": "EUR"}],
 "below_cost_count": 1, "compared": 12, "not_compared": 1, "not_compared_items": ["RAKE"],
 "link": "/app/promotion-bonus-buys-master/GARDEN-WEEK",
 "order_link": "/app/promotion-bonus-buys-hierarchy"}
```

| Part | What it is |
|---|---|
| `overlaps` | the promotions that are switched on, at a store of this one, in the days of this one, on the same goods. Weekdays and hours are not compared. `items` names up to 20, `shared_items` counts them all |
| `applies_first` | the one the till tries first; `null` where nobody has set the order |
| `stacks` | discounts on the whole sale that come on top |
| `below_cost` | each item it would sell for less than it costs, once for each unit it is priced in. Up to 50; `below_cost_count` counts the items. `null` where the caller may not read costs, or a price's money has no exchange rate |
| `without_tax`, `cost` | the two figures compared, in `currency`, the company's money: today's price with the discount off and the tax inside it taken out, and the higher of the last purchase rate and the stock's average value, for that unit |
| `compared`, `not_compared` | how many of its goods had a price and a cost, and how many did not (`not_compared_items` names up to 20). **Nothing below cost and nothing compared is not a good answer:** say so |

- **A promotion that names no store runs at none,** and has no overlap.
- **Not in the answer:** what two promotions come to together, a discount on the whole sale beside cost, an item
  given free, a set at one price with an item group in it, and items the promotion leaves out.
- **A site on an earlier release** has no such call and answers 417, *Failed to get method for command*.

## Rights and refusals

The caller's own right to read the promotion (else 403), and the promotions she may read. Costs need the right to
read *Item*, *Bin* and *POS Profile*, and to select a *Sales Taxes and Charges Template*, and are those of the stores she may see. Nothing is written.
