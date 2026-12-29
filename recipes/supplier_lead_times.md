# Put the lead times right from the deliveries

Every reorder level, and the day a new purchase order asks for its goods, rests on one figure of the item: *Lead Time in days*. Somebody typed it once, and the supplier has changed since. This recipe works the figure out from the retailer's own purchase orders and receipts, shows the buyer why, and saves it at one press. It also shows how a service changes a field on many of a retailer's records without writing over what a person typed. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s99_supplier_lead_times/` (*Supplier lead times*).

**When to use it.** The buyer wants to know how long a supplier really takes, and to have the items follow. For a monthly score of fill rate and on-time delivery, iVendNext's own Supplier Scorecard needs no app: [Suppliers scored on fill rate and on-time delivery](https://developer.ivendnext.com/needs/supplier-delivery-scorecard.html).

**Who needs a licence** for *Supplier lead times*: a Desk user for each person who uses it. Suppliers need none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What to read

Two list reads, with the lines in the same answer, and one for the items:

```python
rows("Purchase Receipt", ["name", "posting_date", "items.item_code as item_code", "items.purchase_order as po", "items.purchase_order_item as line"],
     [["docstatus", "=", 1], ["is_return", "=", 0], ["posting_date", "between", [first, last]], ["Purchase Receipt Item", "purchase_order", "is", "set"]],
     order_by="name asc, items.idx asc")
rows("Purchase Order", ["name", "transaction_date", "supplier", "items.name as line", "items.schedule_date as asked", "items.qty as qty", "items.received_qty as received", "items.returned_qty as returned"],
     [["name", "in", names], ["docstatus", "=", 1], ["is_internal_supplier", "=", 0]])
```

- **Match the lines by `purchase_order_item`,** not by the item: an order may hold an item twice, with two days asked for.
- **Read the days with one `between`,** a week at a time and in pages.
- **A long list of order names goes in the body of the `GET`,** each list as JSON text. A site refuses an address of over 4,094 bytes.
- **Do not go by the order's `status`,** but for *Closed*: an order made and submitted in one call over the API can read *Draft*. `docstatus` says whether it stands.
- **Add `returned_qty` to `received_qty`** to know what came. A return to the supplier takes the goods off `received_qty` and opens the order again.
- **The supplier is on the order,** with its name. You need no right on *Supplier*.

## Work out the days

The rules are in `slt.py`, each with its test. They matter because one press changes many items:

1. **An order counts once.** Goods that came in parts, or at ten stores on different days, took the middle of those days.
2. **Use the middle, never the average.** One order in five that came a month late, or was booked in late, then moves nothing.
3. **Leave out what came on the day it was ordered.** It is paperwork done afterwards.
4. **An order asked for later is not a slow one.** Where every receipt came by the day the buyer asked for, count the lead time on record.
5. **Too short takes three orders,** and a middle over the record by more than a fifth. With one or two of the item, the supplier's other goods must say it too.
6. **Too long takes six,** and even the slowest delivery sooner by more than a fifth. Propose the slowest day: a lead time cut too far empties a shelf. **Propose no shorter one while an order of the item is overdue:** what has not come is in none of the days, and its supplier may just have run into trouble. Say on the supplier that you held one back, or the buyer sees *Quicker* and nothing to correct.
7. **An item with none typed** is measured against the lead time its levels use: 7 days, or on release 27.1.0 the site's own *Usual lead time*. Never propose it less. Release 26.12.0 has no such setting, and a read of its record leaves a line in the site's Error Log each time: ask first with a list of a field nobody has, and read the record only where that answers 417. Where the record type is missing the app's user is answered 403, and an administrator 404 (`Look.usual`).

Two suppliers may bring the same item. Go by the one who brings it most often.

<a id="a-supplier"></a>
## A supplier

One record a supplier, written each night: *Days on record* (what most of its items hold), *Days it takes*, *Took*, *Late*, *Short*, *Items to correct* and its latest twenty deliveries with their days, those still owed first, so that the buyer can check the figures. A notification rings the buyers when *State* becomes *Slower than on record*. A record's first save fires no *Value Change*, so nobody gets forty bells on the first night.

<a id="an-item"></a>
## An item, and the buyer's answer

One record for each item whose lead time is wrong, with the reason in words. The buyer's answer must last, or the same question comes back every night:

- **Kept** (a tick) and **Changed since** (somebody typed another figure): asked again only when the proposal has moved by more than a fifth from the one they answered. A press on many ticked rows leaves *Changed since* alone; a press on that one item is a new answer.
- **Saved:** remembered for 90 days, and asked again when the deliveries move.
- **Its style put the old figure back.** Where *Item Variant Settings* copies the lead time, the next save of a style writes the style's own on every size. That is nobody's answer, so ask again and say what to do.

`settle` in `slt.py` is the whole of it: what the record said, what the item holds now, what the deliveries say.

## Save it, and never over a person

- **Send the one field.** `bulk_update` with `{"doctype": "Item", "docname": …, "lead_time_days": 16}` changes nothing else, and its answer holds nothing of the item. A `PUT` answers with the whole item, its cost included. Never send an item back whole: its reorder levels go with it.
- **Read the item again just before.** Save it only when it still holds the figure your proposal was made from. Otherwise leave it, and name it in the answer.
- **`bulk_update` answers HTTP 200 for a refusal.** Read `failed_docs`. The words are for the last one alone, so save a refused item once more by itself to learn why, and show that to the buyer (*To put right*, with the words as its note).
- **Write down that it was asked for before you save anything.** Desk waits ten seconds at most, and a supplier may have 400 items. The button saves for about six seconds and answers *Saved on 60 items; the other 340 are saved within five minutes*. The next pass finishes, also when the press broke off half way. Where you write it down only after the loop, as for ticked rows, promise nothing when a call breaks off: say *Press again*, and make a second press harmless.
- **Give your records no `unique` field beside their name.** When the retailer renames a supplier, iVendNext changes the link in your record and leaves the record's own name. A new record under the new name is then refused, at every pass.
- **Send `modified` with what the night writes** on records a person can edit. A buyer who ticked something meanwhile is not written over.

The button's role is *Item Manager*, so only a person who may change items sees it: a Desk button writes with your app's rights, not with theirs.

## What the figure changes

It books nothing. A new purchase order line, and iVendNext's own purchase requests, ask for their goods that many days ahead. On release 27.1.0, *Reorder Levels by Store* works the levels out from it, and a person accepts them there. Say so on your card: a retailer who sees dates move wants to know why.

## Test it

- The figures: one test a rule, and `tests/canaries.py` takes each rule out in turn.
- On a bench, with real orders and receipts: an order in two parts, one never delivered, one closed while it still owed goods, one booked in on the supplier's invoice, a return, a receipt that was canceled.
- Type another lead time between the night and the press. It must stand.
- Press twice. The item's history must show one save.
- Rename a supplier, and let the next night run.
