# S61: Consignment payouts (`pp_csg`)

This app works out each consignor's share of what sold, and pays each sold line once. A resale or consignment store sells pieces it does not own. Each piece belongs to a consignor, who is owed a set share of what it sold for. The app keeps the consignors, names the consignor on each item, and works each payout out from the retailer's till sales and Desk invoices: what sold, less what came back, at the share. **Each sold line is paid once:** the app never puts a line on a second payout, and marks a payout paid only after its service has checked every line again. The app locks a paid payout, which prints as the consignor's statement.

![A payout worked out on a v16 demo site: two pieces at the consignor's share, Paid with and Paid on filled, and Pay under Actions](screenshots/04_payout.png)

**Industries:** Grocery, Thrift and resale

**When to use it:** the retailer sells goods on consignment (second-hand clothing, furniture, books, collectables, luxury resale) and pays consignors a share of each sale. Or a supermarket sells a supplier's stock on consignment and pays the supplier a set cost per unit sold, with a statement per supplier for the ERP's payable.

**A supplier as consignor (1.2.0).** A consignor can name a **Supplier** and take *Cost per unit sold* terms. Each line is then the units sold, in the item's stock unit, at the supplier's buying **Item Price** for the item valid on the sale's date. The price for one unit counts, and a price by the pack (a *Packing Unit*) only on a day with no price for one unit. Of those, the latest *Valid from* wins, so each line follows a cost change within the month. A return is taken back at the cost its sale was paid at, or, when that is not paid yet, the cost on the day its units were sold. Every line of a supplier's payout shows the sale's tax on it, read from the sale (v16's *Item Wise Tax Detail*; on the customers' release, each tax row's item detail), and the tax is never part of what is owed. The statement names the supplier and prints the units, the cost and the tax. Consignment stock comes in at no value, with a **Material Receipt** whose lines tick *Allow Zero Valuation Rate*; the payable itself stays the ERP's.

![A supplier's payout worked out: each line's quantity at the supplier's cost per unit, the tax shown apart](screenshots/06_supplier_payout.png)

## Start from it

```bash
ivn new acme_consign --from s61
```

## What to change

What a partner usually changes:

- **How a consignor is paid:** store credit at a higher share than cash, a minimum payout, a fee off each payout, or the payout booked as a purchase invoice to the consignor as a supplier (`consign.py`, `service/app.py`).
- **The terms:** a date after which an unsold piece goes back to the consignor, or a markdown by age before the share is worked out.
- **What the consignor sees:** a page for them, or the statement e-mailed by a Notification the retailer sets up (the print *PP CSG Payout statement* in `manifest.json`).
- **The fields:** `pp_csg_consignor` and `pp_csg_share` on Item, and the records `PP CSG Consignor` and `PP CSG Payout` in `manifest.json`. `CSG_PREFIX` names them for the service.

More: the [recipe](../../recipes/consignment_payouts.md).

**Who needs a licence:** a Desk user for finance, buyers and sales staff. Consignors and suppliers: none.

**The customer sets:**

- each consignor's share and *Consigned since*: set it to the day after the last sale already paid to them, because no sale before it is ever theirs;
- the consignor named on each item;
- the roles: Accounts Users work payouts out and record how each was paid; Accounts Managers take the workflow's **Pay** step and cancel a paid one (who pays is the workflow's: the administrator can change it, and add steps of their own, in the workflow's form). Whoever answers a consignor (a Sales User or an Item Manager too) presses *Work out a payout* on the consignor to read what they are owed, and may read payouts.

Write on Item and on the consignor decides what a payout pays, so give it only to people you trust with prices.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Sell an item that names a consignor.
- In Desk, open that consignor and press *Work out a payout*: it says what they are owed and fills their draft payout. Open the payout under *Payouts*, fill *Paid with* and *Paid on*, and take **Pay** under *Actions*: the app checks it and marks it Paid (reload after a moment; if it still reads *Paying*, as *Being paid* says, press *Pay this payout*).
- Close the till day when you are done.

## Versions

### 1.6.4

- **No code name at the head of the payout statement.** On a site made new on release 26.12.0, the default letter head prints the record type's own name, *PP CSG Payout*, over the record's number. The payout statement now leaves that name out: the title below says what it is. A letter head of the retailer's own prints as they made it, less that name. In a copy, take the first line of the print format: [A print under the letter head](../../recipes/manifest.md#a-print-under-the-letter-head).
- **Print opens the payout statement.** Until now it opened Desk's standard layout, and the person chose the payout statement each time.
- The manifest alone (0.7.2): nothing new to agree to.

### 1.6.3

- **A return takes back the share its sale was paid at.** It took the share of the day of the work-out: a coat paid 40.00 at 40%, the consignor's share since set to 50%, took 50.00 off when it came back. The same for an item whose own share was changed or emptied. It now takes off 40.00.
- **A till order that comes back takes back what its hand-over was paid at,** for a share and for a cost per unit alike. Its return names the order, and the sale that was paid is the hand-over's own invoice: the service follows the Sales Order's line (`so_detail`) from one to the other. A supplier's order paid at 7.35 took off 8.00 a unit once the price was corrected.
- **A sale that no payout has paid yet** takes the share of today, and its return the same: nothing was paid, so what is agreed now counts.
- **The draft that *Work out a payout* made counts up to today again.** Each press leaves a draft, and the next one used it with its old *Sales up to*: ten days later it said *Nothing owed* over a sale of 200.00. The press now moves the day it gave the draft itself, which the summary names, until *Paid with* is filled. A day that a person gave stays, and so does the day of a draft made before this version: the answer calls it *the day this draft is dated*.
- A payout already paid is not changed: where a return took back too much or too little, settle the difference by hand. A draft whose return this version changes is refused at *Pay* until it is worked out again.
- The service alone: in a copy, take `consign.py`, `service/app.py` and `tests/` again. The manifest is unchanged.

### 1.6.2

- **A payout is never worked out without the items' own shares.** When the app's role loses *Read* on Item, iVendNext gives no error: it lists the items without their share. An item with a share of its own was then paid at the consignor's. A field that does not come back is now a right that is missing: the buttons say so, and nothing is written.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template`. The manifest is unchanged.

### 1.6.1

- **A supplier at *Cost per unit sold* is paid the price for one unit.** The work-out took the supplier's newest buying Item Price, whatever its *Packing Unit*: at 10.00 each since January and 8.00 each by the ten since November, 14 units sold one at a time were paid 112.00 where 140.00 is right. Where both prices started on one day, it stopped and asked the retailer to keep one of two right prices. A price with no *Packing Unit* (or 1) now comes first; a price by the pack counts only on a day with no price for one unit, and then the smallest pack's (`consign.cost_on`).
- **A price made for one lot is never read.** It could be taken for the price of every unit.
- **A return takes back what its sale was paid at.** It took back the cost the price list gives for the sale's day, which is another figure once a price is corrected.
- **A payout already paid is not changed.** To put a wrong one right, the retailer cancels it and works out a new one, which holds its sales at the right cost, with any sold since. Its *To pay* is the whole amount: pay only what has not been paid (above, 140.00 less the 112.00 already paid, so 28.00) book only that, and say so in *Payment reference*. If a later paid payout has a return of those sales, cancel that one too: its lines come back at the right cost with them. Where an item has since moved to another consignor, settle by hand: its freed lines go to the new one. The other way round, a dearer price for one lot was paid too much: take it off the next payout. A draft whose costs this version changes is refused at *Pay* until it is worked out again.
- In a copy of S61, take `consign.py` and `service/app.py` again. Of the manifest only the description changed (0.7.1).

### 1.6.0

- **A retailer's own steps.** An administrator can add a step to the payout's workflow, for example *Checked by finance* before the payout is paid. Until 1.5 a payout that waited there was not seen as open. *Work out a payout* made a second one, and once that one was paid, the first one's sales could drop out of every later payout: 70.00 of 110.00 was never owed again. Now a consignor has one open payout in whatever step it waits, and the answer names the payout and its step. What an earlier version left out this way is owed again on the next press.
- **A step after *Paid* leaves the payout paid.** Before, a payout moved on after *Paid* no longer counted as paid. A sale canceled later was not taken back, so the next payout was too high (70.00 for 30.00). The next payout now takes that back too, for a payout paid in the last 120 days.
- ***Pay this payout* does not go round a step** once the workflow's rows start from it: on a draft it says that another step comes first, and on the payout that finance checked it pays. It said *may not read the sales and items* on the first and *already paid or cancelled* on the second. ⚠ Two rows lead on from *Draft*: **PP CSG Pay** and the app's own **PP CSG Paid**. The administrator moves both. A **PP CSG Paid** row left at *Draft* still lets the button pay a draft.
- A payout copied from a paid one starts with no *Marked paid by*. The statement of a payout moved on after *Paid* says *Paid on*.
- The workflow is as it was since 1.4.0, and the services and the app's rights are as they were, so an update from 1.4.0 or 1.5.0 keeps the retailer's steps, and the services on and consented. **From 1.3.0 or earlier, update first and add steps after:** on release 26.12.0 that update writes the workflow again, so send a payout that waits at a retailer's step back to *Draft* before it. The hosted service gives the right figures before the site updates; the update adds that a copied payout starts unpaid, and the statement's words. Manifest 0.7.0. The change test is `tests/test_retailer_steps.py`; the clicks are in the [recipe](../../recipes/consignment_payouts.md#when-the-retailer-changes-the-steps).

### 1.5.0

- **A till order is paid once, when its goods are handed over.** Until 1.4 a payout paid the order's line, its hand-over's
  and the line of the invoice made at the hand-over: up to three times for one order, and an order the customer changed
  once more. A sale paid in full and handed over later was paid twice. So was a supplier at *Cost per unit sold*. Now an
  order still waiting or cancelled owes nothing; handed over, whole or in visits, it is paid on the invoice of its
  hand-over; a sale paid in full is paid on the sale, whenever the goods leave (`consign.NOT_SOLD`). An ordinary till
  sale, a Desk invoice and their returns are paid as before, to the cent.
- **What earlier payouts paid too much comes back on the next one**, as lines a person reads before paying: each order's
  or hand-over's line on a payout paid in the 120 days up to the consignor's last one is *Taken back* once, and the summary says how many
  and how much. Nothing changes a payout already paid. If you settled the difference with the consignor yourself, pay
  them the same amount outside the app when you pay this payout. Never cancel the old payout for it: that frees every line
  it paid, the right ones too. A payout below zero is not paid: it waits until more has sold.
- A return of an order is priced at the cost on the day it was handed over (it took the order's day).
- The statement says what *Taken back* means when it has such a line.
- **Long lists are read in short addresses.** A retailer's site refuses a request line over 4,094 bytes, which a consignor
  with more than about 130 sales reached, so *Work out the payout* failed; the reads are now cut by their bytes and run four at a time.
- The payout's lines show the **Sale** beside the date, in the list itself; an updated site shows a payout's fields in the
  order a new one does. Manifest 0.6.0.
- Deploy the 1.5.0 service first: it answers a site still on an earlier manifest, with the right figures.

### 1.4.0

- **No person can take a payout to Paid without the check** (the walk of 19 Dec). The app's own steps, **PP CSG Paid** and **PP CSG Not paid**, were offered to anyone holding the app's role, the Administrator too, and **PP CSG Paid** skipped the check. Now each needs the mark the service writes after its check (a hidden *Checked move*) and the payout last saved by the app's own user, so **Actions** shows a person only **Pay** and **Drop** on a draft, **Back to draft** on a payout being paid. The service moves a payout in two writes, the mark, then the step.

![The Administrator's Actions on a draft payout, on release 26.12.0: Pay and Drop, no Paid](screenshots/09_actions.png)

- **What a payout being paid says.** Desk shows no state's message, so the Pay step writes it into **Being paid**, under the summary while the payout reads *Paying*: reload in a moment; if it still reads *Paying*, press *Pay this payout* (release 26.12.0 installs the step without its task, so there it always stays *Paying* until you do). *Why it was not paid* sits under the summary on an updated site too (the record type's field order).
- An update from 1.3 keeps every payout as it is and the three services on and consented. On release 26.12.0 the update replaces a workflow the retailer's administrator changed with this one: they make their change again. From 27.1.0 an update keeps theirs: then add in the Workflow Builder, on both **PP CSG Paid** steps, the condition `doc.checked_move == "Paid" and (doc.modified_by or "").lower().endswith(("@integration.example", "@integration.invalid"))` (on **PP CSG Not paid**, the same with `"Not paid"`).
- Deploy the 1.4.0 service before any site updates: the 1.3 service writes the step in one save, which the new conditions refuse.

### 1.3.0

- **Paying is the workflow's own step**, so the retailer sees and can change who pays in the Workflow Builder (give *Pay this payout* the same roles, under Retail Desk Action, so the button follows the step). An Accounts Manager takes **Pay** under *Actions* once the payout is worked out and *Paid with* and *Paid on* are filled: the payout reads **Paying**. The step's webhook (v16) has the service check it exactly as *Pay this payout* did, against what is owed now, and move it to **Paid**, or back to **Draft** with *Why it was not paid* saying what to do (*Work the payout out again*). Nothing is paid twice: a second delivery, two at once, or a payout already moved changes nothing.
- *Pay this payout* stays, on a draft or a payout left *Paying* (a site whose installer writes the step without its task never calls the webhook: every v15 site, and v16 release 26.12.0, walked 19 Dec). A payout that still reads *Paying* after a reload a minute later: press *Pay this payout*, or take **Back to draft**.
- (Until 1.4.0: anyone holding the app's role, the Administrator too, was offered **PP CSG Paid** beside **Pay**, and it skipped the check.)

![The payout Paid, the manager under Marked paid by and its lines counted](screenshots/07_paid.png)

![A payout sent back to Draft after a sale was canceled: Why it was not paid, under the summary, says to work it out again](screenshots/08_not_paid.png)
- A retailer whose administrator changed the 1.2 workflow keeps theirs: *Pay this payout* pays as before. To take the step, add it whole (the *Paying* state, the Pay step with its webhook task, and the moves out of *Paying*), or not at all.
- One retailer: the service says at its start when `PP_PAYING_SECRET` is not set.
- An update from 1.2 keeps the three services on and consented; the new webhook's secret reaches the hosted service at the connect. One retailer: set `PP_PAYING_SECRET`.

### 1.2.2

- From the cold re-walks of 14 Dec: *Work out a payout* answers with the figures and refreshes the consignor; it no longer opens the payout, which a site refuses for a presser who may not read payouts (a shop's own *Role Permissions Manager* copy replaces the app's rights). The service changed.

### 1.2.1

- **What a consignor is owed, on the consignor.** *Work out a payout* on the consignor's form fills the consignor's draft payout, or makes one (for the company of its last payout, else the site's default company), works it out exactly as *Work out the payout* does, and opens it. The consignor then shows **Sold since the last payout**, **Owed**, **Sold up to** (the draft's date, today for a new one) and the draft payout. Nothing is paid: the payout stays a draft for whoever pays it. The button has a service of its own (`owe`), so updating keeps the other two buttons switched on; the update asks consent for the new one. The app's role may now make a payout and write the consignor's owed figures; Sales Users and Item Managers may read payouts. A one-retailer server sets `PP_OWE_SECRET`.
- The consignor list shows the share as a number (**Share (%)**) beside its bar: a rule copies it on each save, and any press (*Work out a payout*, *Work out the payout*) gives up to 50 consignors saved before 1.2.1 their number while it has time. The bar stays beside it until then, so an updated list never shows an empty column. *Pay this payout* clears the consignor's owed figures.
- From the supermarket walk of 10 Dec: asked what a consignor is owed, a stock officer found only the share, the start date and a phone number.

### 1.2.0

- **A supplier as consignor:** the consignor's *Terms* (*Share of the sale*, the default, or *Cost per unit sold*) and *Supplier*; at *Cost per unit sold* each line pays the units sold (`stock_qty`) at the supplier's buying Item Price valid on the sale's date, and a sale with no such price works nothing out and says which price to add. The app's role reads Item Price.
- **The tax column**, for a consignor with a supplier: each line's tax (`tax_amount`) and the payout's `tax_total`, shown on the statement and never owed.
- **Reads within the press's time:** *Pay* writes `settled_to` when the payout had every line owed. The next work-out then reads only lines submitted or changed from that day on. An item named to the consignor since then, and a paid payout canceled later, bring their lines back in. The work-out takes back a sale canceled since then (every canceled sale until the first such payout), and finds it by the payout line's indexed `sale`.
- A consignor with no terms answers exactly as before, on this version and on a site still on 1.1. Manifest 0.3.0.

### 1.1.2

- The workflow opens laid out in the Workflow Builder: the manifest carries its picture (`workflow_data`) and each state's and step's box (`workflow_builder_id`). Nothing else changed. Manifest 0.2.2.

### 1.1.1

- Desk shows plain names (Consignor, Consignment payout, Pay, Payout statement) through the manifest's `translations` block, so a search for *payout* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.1.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.1

- A payout of fewer than 500 lines no longer says lines wait.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

### 1.0.0

- First version in the kit: each consignor's share of what sold, worked out from the retailer's sales and paid once.
