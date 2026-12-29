# S99: Supplier lead times (`pp_slt`)

An item's *Lead Time in days* was typed once, and the supplier has changed since. Every order then asks for its goods by a day they will not come, and every reorder level rests on a wrong figure. This app works out how long each supplier really takes, from the retailer's own purchase orders and receipts of the last 90 days. It lists the items whose lead time those deliveries say is wrong, with the reason, and saves the right ones at one press.

**It writes one field, and only when a person presses.** An item somebody changed since is left as it is, and named, until a person presses the button on that item alone. A figure the buyer chose to keep comes back only when its deliveries have changed by more than a fifth.

| Where | What happens |
|---|---|
| each night, after 02:00 on the site's own clock | the service reads the orders and receipts and works everything out again; the first time, within minutes of the install |
| **Supplier lead time**, in iVendNext Desk | one record a supplier: the lead time most of its items hold, how long its orders took, how many came late or short, its latest deliveries |
| **Lead time to correct**, in iVendNext Desk | one record for each item that is wrong: on record, proposed, and why. The buyer ticks *Keep my figure*, or leaves it |
| the button **Use the proposed lead times** | on a supplier, for all its items; or on the items ticked in the list. For people with the role *Item Manager* |
| e-mail and the Desk bell | the buyers read that a supplier has become slower than its items say |

![A supplier: the days on record beside the days it takes, and how many of its items are wrong](screenshots/supplier-lead-times-supplier.png)

![Its last deliveries: the day asked for, the day the goods came, the days they took, and how each order came](screenshots/supplier-lead-times-deliveries.png)

![The items to correct, two of them ticked, and the button under Actions](screenshots/supplier-lead-times-items.png)

**Industries:** every industry

**When to use it:** the buyer orders by reorder levels, or by the day goods are needed. For a monthly score of fill rate and on-time delivery, iVendNext's own Supplier Scorecard needs no app.

## Start from it

```bash
ivn new acme_leadtimes --from s99
```

## What to change

What a partner usually changes:

- **How sure it must be:** `ENOUGH` and `SURE` in `slt.py`, three orders to call a lead time too short and six to call it too long; `DAYS`, the 90 days it looks back.
- **Whose deliveries count:** `Look.work_out` in `service/app.py`. A chain whose importer ships by sea and by air can count the two apart.
- **What a buyer reads:** the reasons are in `in_words` and `proposal` in `slt.py`, the button's answers in `Tally`, the notice in `manifest.json`.
- **When it works:** `NIGHT` in `service/app.py`, two in the morning.
- **The names:** the record types and the role in `manifest.json`; `SLT_PREFIX` names them for the service.

More: the [recipe](../../recipes/supplier_lead_times.md).

**Who needs a licence:** a Desk user for each person who uses it. Suppliers need none.

**The customer sets:**

1. Give the role *Lead times buyer* to the buyers. To save lead times they need the role *Item Manager* too.
2. Receive goods on the day they arrive. A receipt booked days late makes a supplier look slower than it is.

There are no settings. From release 27.1.0 a retailer can have a *Usual lead time* of its own (**Retail AI Agents**), for items with none typed. The app uses 7 days until an administrator gives its role, *Supplier lead times service*, *Read* on *Retail AI Agents* in Role Permissions Manager.

What the app's role may do, and no more:

- on the app's own two records, read, make, write and delete (`permissions` in `manifest.json`);
- from `role_rights`: read and write *Item*; read *Purchase Order*, *Purchase Receipt*, *Item Variant Settings* and *System Settings*.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s99_supplier_lead_times/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s99_supplier_lead_times/tests/canaries.py` (each rule that can fail, taken out one at a time). One pass by hand: `python3 service/app.py --pass service/.env.local`.

## Try it on a sandbox

- Make an item with a lead time of 7 days, and three purchase orders to one supplier dated 60, 50 and 40 days ago.
- Receive each 16 days after its order (tick *Edit Posting Date and Time* on the receipt).
- Within five minutes **Supplier lead time** shows the supplier as *Slower than on record*, and the item waits under *Items to correct* with 16 proposed.
- Press **Use the proposed lead times**, and look at the item.

## What it does not do

- It changes no reorder level. From release 27.1.0, *Reorder Levels by Store* works them out from the new lead times, and a person accepts them there.
- An item has one lead time for every store, so a store far from the depot gets the same one.
- It does not count a delivery with no purchase order. Goods booked in on the supplier's invoice are not owed any more, but nothing says when they came.
- It leaves out goods from another company of the chain, goods sent straight to a customer, and items that are disabled or not kept in stock.
- It proposes no safety stock.

## Make it your own

Copy it with `ivn new`, give it your prefix, change what the section *What to change* names, and host it: [Copy one of our apps and adapt it](../../recipes/make_it_your_own.md). `SLT_PREFIX` carries the prefix to the service. The service keeps nothing between passes. Your copy works its records out again by itself; only the figures a buyer chose to keep move with `tools/deploy/copy_records.py`.

## Versions

### 0.1.3

- **No shorter lead time is proposed for an item while an order of it is overdue.** An order that has not come is in none of the days, so a supplier who had just stopped delivering could read as quicker than on record, and the button would have cut the lead time. An order that came in part holds it back too, while it still owes goods. **Took** on the supplier says so (*1 shorter lead time held back: an order is overdue*). The proposal comes back once the goods have come, the order is closed, or its day is over 90 days ago. An order whose lines are due on different days counts by each line's own day, for *Short* too: until now one whose first line was due over 90 days ago was not seen. A longer one is proposed as before.
- Where a site no longer lets the app read items, the night stops and changes nothing. It took each lead time that did not come for *none typed*, and deleted the suppliers' records.
- The manifest is unchanged: in a copy of S99, take `service/app.py` and `app.json` (it names one more file, `asked.py`).

### 0.1.2

- 0.1.1 asked as an administrator is answered; the app's own user is answered otherwise, and the line in the Error Log stayed. It is gone now.

### 0.1.1

- On a site without the *Usual lead time* setting (release 26.12.0), a night no longer leaves a line in the site's Error Log.

### 0.1.0

- First version in the kit: the two records, the night's work, the button and the notice.
