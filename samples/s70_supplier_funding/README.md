# S70 — Supplier-funded promotions (`pp_spf`): who pays, the claim, the results

In a grocery chain a large share of promotions is paid for by suppliers: a supplier funds so much a unit sold, a share of the discount, or a fixed sum, often up to a cap. After each promotion the retailer claims that money from the supplier. With this app the funding is a record beside the promotion the retailer already made in iVendNext Desk, **Promotion funding**, and one press works out the promotion's results and, once it has ended, the **Supplier claim** the buyer sends: by store and item, from what each sale gave on the promotion, units returned taken off, the cap applied.

![A promotion funding's results after Work out, on a demo site: units, sales, discount, funding, net cost, margin with funding and lift](screenshots/01_results.png)

**Industries:** Grocery

**When to use it:** a retailer runs promotions that its suppliers pay for, and wants each claim worked out from the sales rather than from a spreadsheet, kept as the statement the supplier agreed.

## Start from it

```bash
ivn new acme_funding --from s70
```

## What to change

What a partner usually changes:

- **How a supplier pays:** `spf.claim_of` (per unit sold, a share of the discount, or a fixed sum, with a cap on the whole claim). Tiered rates, a minimum before funding starts, or a claim per month of a long promotion are a partner's version.
- **What counts as sold on the promotion:** the units and discount the till recorded on each sale for the promotion (the promotion's own rows), returns taken off by the part of the line returned (`spf.returned`).
- **The results:** `spf.results_of` (units, sales before tax, discount, funding, net cost, margin with funding, lift against as many days before, the last like promotion as the forecast).
- **The clash list:** `spf.clashes_of` (another active promotion on a funded item, at a shared store, on a shared day).
- **Who sends and agrees the claim:** the workflow in `manifest.json` (Purchase Manager sends, agrees and reopens). The retailer can change it in Desk, as its own record.
- **The statement:** the print *PP SPF Supplier claim* in `manifest.json`.
- **The names:** the record types in `manifest.json`; `SPF_PREFIX` names them for the service.

More: the [recipe](../../recipes/supplier_funding.md).

**The customer sets, in this order:**

1. The role **PP SPF Promotions** for the promotions team (the install makes it with no user, and gives it the look-ups it needs: promotions, suppliers and items). Buyers keep their own *Purchase Manager*.
2. On each promotion a supplier pays for, a **Promotion funding**: the promotion (with its start and end dates), the supplier, how the supplier pays and the rate, the cap if there is one, and the items the supplier funds (empty: every item on the promotion). Set **Status** to *Agreed* once the supplier has agreed the terms.
3. Press **Work out** whenever the results are wanted. After the promotion's last day, press it again: it makes the claim in *Draft*. The buyer opens it (under *Connections* on the funding, or the *Supplier claims* list), presses **Send**, and **Agree** once the supplier agrees. When the accounts book the supplier's credit note, the buyer types its number on the claim.

What the app's own role may do, and no more: on the app's own record types, read and write the fundings and read, write and create the claims (`permissions` in `manifest.json`); from `role_rights`, read the promotions, items, stock balances (for the valuation rate), stores, companies and System Settings (the site's time zone), read the submitted POS Invoices and Sales Invoices (and report on them), and look up suppliers. It reads the sales as totals by store and item, and the returns line by line: no customer. It posts nothing.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s70_supplier_funding/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s70_supplier_funding/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- In Desk, make a promotion on two items at two stores, with start and end dates that include today.
- Make a *PP SPF Funding* on it: a supplier, *Per unit sold* at 1.50, a cap; set *Status* to *Agreed*.
- Ring a few sales of those items at the till, and return one.
- Press **Work out**: the units, sales, discount and funding so far, and any other promotion on those items.
- Close the till day. The day after the promotion's last day, press again: the claim, by store and item, the returned unit taken off, the cap applied.

## How the figures are made

- **What the promotion gave** is the till's own record of it on each sale: one row a line the promotion touched, with the units and the discount (*Transaction Promotion Bonus Buys Detail*, the sale's *Promotions*), on the submitted POS Invoices. The record API adds them up by store and item (`sum(...)` with `group_by`), so a promotion at every store of a chain is one read. A return copies its sale's rows, so returns are left out of that sum and taken back line by line.
- **A return** of a sale on the promotion takes back the part of each line it returned: of a line of four units, one returned takes back a quarter of what the promotion gave on it.
- **The claim:** per unit sold, the units less those returned times the amount; a share of the discount, the discount less what returns took back times the share; a fixed sum, the sum. The cap applies to the whole claim; each line keeps what it would have been.
- **The results** are the funded items' sales at the promotion's stores in its dates, at the till and on Sales Invoices that a till's day close did not make (an online order's, say: the till's own sales are not counted twice), with or without the promotion, returns taken off: units, sales before tax and the number of sales. The **cost** of a unit is its store's valuation rate when *Work out* is pressed, else the item's own; with no cost for a unit sold the margin is left blank. **Lift** is the units against as many days just before the promotion. The **forecast** is the last like promotion's units and funding, when the funding names one.
- **A clash** is another active promotion on a funded item (by item or by its item group), at one of this promotion's stores (no stores means every store), on a day they share.
- **The day** is the site's own: its time zone from System Settings. An unchanged result is not written again.

## When something is down

- A press that cannot finish its reads in the time Desk waits writes nothing and says so: press again.
- A refusal (the app's user, its role) is said in words with what to check.
- A claim sent to the supplier is never changed by a press: the buyer reopens it first. A return made after the claim was sent is not taken off it; the press says what the sales give now.

## What it does not do

- It books no credit note: the retailer's accounts do, and the claim keeps the credit note's number.
- It claims only what the till recorded: an online order's promotion is in the results, not in the claim. On a buy-one-get-another deal, a return of the bought item that takes back the free item's discount is not seen, so the claim keeps that discount.
- A promotion whose stores keep two currencies is not added up: give each currency's stores a promotion of their own.
- It does not change a promotion or a price, and adds nothing to the till.
- One calendar of promotions, campaigns and store events is iVendFramework's own **Calendar View** on the promotion, set up in Desk: no app part.

## Versions

### 0.1.1

- A one-day promotion's lift says *on the day before*, not *on the 1 days before* (found on the demo-site walk). The service only; the manifest is unchanged.

### 0.1.0

- First version in the kit: a promotion's funding, its results and clashes worked out by a press, and the supplier's claim from the sales (returns taken off, the cap applied), sent and agreed through the workflow and locked once sent.
