# S67: Loss prevention (`pp_lpc`)

This app scores the till's exceptions into loss-prevention cases. A supermarket chain's loss-prevention team wants to know, every day, which cashier, till or store refunds, voids, discounts or opens the drawer more than it should. The team also wants to follow each pattern to its end, with the video beside it. With this app, the team writes **rules**, each with a score: *3 refunds by one cashier within 8 hours*, *2 refunds without a receipt at one till*, *3 EAS alarms at one store within an hour*. Every quarter of an hour, the app reads the day's till records after the sale. It writes one **event** for each refund, item voided, sale voided whole, manual discount, typed price, no-sale drawer open, manager approval, receipt printed again, item given free, and loyalty points redeemed or earned. It opens a **case**, with its events listed and its score, for the cashier, till, store or customer that meets a rule. The case gathers that cashier's other events of the shift as they come, has an owner, and closes with a finding. A CCTV, alarm or EAS system (electronic article surveillance: the tag alarms at the door) writes its events over the record API with the clip's address, and the clip appears on the case. **Open a case** on a sale does the same manually. Once a night, the app also reads the stock counts and the write-offs: the dashboard and the report **Stock losses** show what each store lost last month, and why.

![A case on a demo site: its owner, store and why, the sale flagged manually and the CCTV event on it, each with its clip](screenshots/case.png)

**Industries:** every industry

**When to use it:** a retailer with many stores and tills wants exceptions scored the same way everywhere, followed to a finding, with the video evidence linked, and an outside security system writing to one place.

## Start from it

```bash
ivn new acme_lpc --from s67
```

## What to change

What a partner usually changes:

- **The rules:** none in code. The fifteen example rules are records the retailer edits (`records` in `manifest.json`), installed switched off: the count, the window, the amount, the score, who owns the cases.
- **What counts as an event:** `service/app.py` reads each kind (`read_kind`) and `lpc.py` builds it (`refund_events`, `void_events`, `discount_event`, `price_event`, `drawer_event`, `request_event`, `override_log_event`, `loyalty_event`, `sale_voided_events`, `reprint_events`, `comp_event`, `earned_event`). A new kind (for example, a gift card sold and refunded the same day) is a function there and an option on *Event*.
- **What counts as a stock loss:** `lpc.is_loss` and `lpc.reason_of`. If your own app issues stock that is no loss, leave it out there by the remark or the field it writes.
- **The score:** each rule met adds its score once (`lpc.Case.meet`). A weighted or decaying score is a partner's version.
- **The outside systems:** a video vendor's overlay is the partner's to build: it writes a *PP LPC Event* as below. Its key lists no sales, so the vendor's system must already know the sale, or the till and the time.
- **The names:** the record types in `manifest.json`; `LPC_PREFIX` names them for the service.

More: the [recipe](../../recipes/loss_prevention.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets, in this order:**

1. The role **Loss-prevention investigator** (`PP LPC Investigator`) for the loss-prevention team and for store managers (the install makes it with no user). With it they may also change the rules. If the retailer already limits a store manager to their store with a user permission, that manager sees the store's cases and events, and those with no store.
2. The fifteen example rules come switched off. Change the counts, the windows and the scores to yours, set **Cases go to** (who owns a case the rule opens; the app e-mails them when the case is theirs), and tick **Enabled** on the ones you want. The first pass reads back about a day. A rule's *Store* tries it in one store first.
3. Finance opens **Stock losses** with the role *Accounts Manager*, which they hold. To open a count or a write-off from it they need a stock role too.
4. If stores book goods they use themselves (cleaning, tasting) as a *Material Issue*, a Stock Entry Type of its own for them, with **Not a loss** ticked.
5. To count each sale voided whole: a System Manager or a Retail Manager ticks **Save Voided Transaction** in *Retail Setting*. It applies to every till.
6. For each CCTV, alarm or EAS system that writes events: a user (tick *Is Desk User*; it never signs in) with the role **Security system** (`PP LPC Outside System`) alone (it writes events and reads none, so no cashier or customer that an event names; like any Desk user's key, it can still list the site's users by sign-in name and full name), and its API key (*Generate Keys* on the user).

What the app's role may do, and no more:

- on the record types the app adds, read the rules, and read, write and create events and cases (`permissions` in `manifest.json`);
- from `role_rights`, read POS Invoice, Cash Drawer Log, Retail Override Request, Manager Override Log, Loyalty Journal, POS Profile, Warehouse (one field, asked for by name: the store's *Cash Customer*), POS Terminal, POS Opening Entry, Reprint Transaction Log, Stock Entry, Stock Entry Type, Stock Reconciliation, Comment and System Settings.

It writes nothing to a sale and keeps no loyalty account. It asks for the fields of a sale that it uses by name (`SALE` in `service/app.py`), at each pass and at **Open a case**: the customer's phone, e-mail and address stay on the retailer's site. *Loss-prevention investigator* reads sales and POS Profiles (the button checks again that whoever presses it may read the sale, and the sale's form reads its profile), reads stock entries and stock counts (to open one from its event), and may pick a store and a customer (select on Warehouse and Customer).

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s67_loss_prevention/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s67_loss_prevention/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- At a till, ring three returns as one cashier and open the drawer once with *No sale*.
- Switch on *Refunds by one cashier* and *No-sale drawer opens by one cashier*, with yourself in *Cases go to*.
- Within a quarter of an hour, *Open cases by score* lists a case for that cashier, score 3, with the three refunds and the drawer open under *Events*, owned by you.
- Write a CCTV event for one of the returns (below): on the next pass it is on the case, with its clip.
- Set the case to *Closed* with your finding. A new case for that cashier counts only what happens after.
- On any submitted sale, **Loss prevention → Open a case**, say why: the case opens.
- Write off two units with a *Material Issue*, and run `python3 service/app.py --night <env>`: the report *Stock losses*, set to this month, lists it with its value and its reason.

## An outside system writes an event

One call, with the outside system's key: its user has *Security system* (`PP LPC Outside System`) alone, and *Generate Keys* on it gives an API Key and an API Secret (shown once). Send `Authorization: token <API Key>:<API Secret>` and `Content-Type: application/json`, and write the spaces in the address as `%20`:

```
POST /api/resource/PP%20LPC%20Event
{"kind": "Outside event", "source": "CCTV", "at": "2026-12-10 14:32:05",
 "store": "Store 1 - QM", "till": "Store 1-Till-1", "sale": "ACC-PSINV-2026-00042",
 "clip": "https://video.example/clips/42", "detail": "Refund with no customer at the counter",
 "event_key": "CCTV-42"}
```

`at` uses the site's clock (System Settings' time zone), written as above with no zone. `event_key` is the system's id for the event, starting with the system's name (`CCTV-42`, `EAS-42`), so two systems never share one. The site refuses a second write with the same key, so a retry never doubles an event. `store` is the warehouse's name exactly as Desk lists it (the site refuses a wrong one); `till` is the till's name as POS Terminal lists it; `detail` is up to 140 characters. Name the store, and the till or the sale where the system knows them. An event that names a sale takes the sale's cashier, till and store on the next pass, and joins every open case that has that sale, however late it comes.

## When something is down, and offline

- The app reads each kind from that kind's newest event (less an hour, at most 26 hours back): a pass that did not run, or a rule switched on mid-day, catches up on the next. The app writes each event once (its key is unique). It skips a record the site refuses to take as an event, and names it in the pass's log line (`failed`); it also names there a record type it may not read (`missed`). Look there for a rule that never fires.
- The app reads a sale rung offline when its till's queue posts it.
- The pass leaves alone a case that someone is editing in Desk at that moment, and the next pass adds what it found.
- **Open a case** answers within the button's 8 seconds; if the service is down, the site says so and the app writes nothing.

- The stock is read at the first pass from 02:00 on, on the site's clock. If that night cannot finish, the next pass goes on from what is written. Look for `stock` in the pass's log line.

## What it does not do

- It changes nothing at the till: *Checkout limits* and *Below list price* stay the till's guards.
- Beside goods bought in the same sale, the amount of goods taken back with no sale is before any tax the site adds on top.
- A gift card's balance paid out in cash is no refund: nothing counts it.
- It counts the discount a cashier gives on the whole sale, and lines the cashier discounts manually. It does not count a promotion (on the whole transaction or on a line), a coupon, or a sale discount given at the Desk POS, which carries no cashier's mark.
- A till order counts once, when it is placed, for a discount or a typed price: not at its hand-over, not on its invoice, and at a change only for what is new. An order changed to more units at the same discount or price keeps its first event, with the first quantity.
- A sale voided whole leaves nothing to read when *Save Voided Transaction* is off and the cashier may void it alone, when its last item is voided, or when it is voided at the Desk POS.
- A stock loss names no person: *Detail* says who entered it. The ingredients that *Recipes and food cost* issues, and the parts that *Repairs* issues, are no losses.
- A loss older than last month is not put right any more.
- A rule on stock losses counts by the document's own date: a store that books a loss with an earlier date needs more hours on the rule.
- A loyalty redemption is points taken out on a sale; a return taking back the points its sale earned is not one.
- A sale to a store's walk-in customer (the *Cash Customer* of its Warehouse, or the customer a POS Profile names) names no customer, so a rule per customer never counts the anonymous sales together.
- A store's case lists the events that met its rules; a till's case those and the outside events at that till; a cashier's or a customer's case also gathers that person's other events of the window.
- It keeps no loyalty account: a hold period on points is a setting of the loyalty program.
- It adds no separate page of cases: the list of cases, sorted by score, with its filters (and Desk's Kanban view of it) serves that purpose.

## Versions

### 0.5.0

- **Goods taken back with no sale are counted.** The till books them as a sale whose lines are *Item Return*, not as a return, so the app never read them. Each is now a *Refund* and a *Refund without receipt*, beside goods the customer buys too: there its amount is the price of the goods taken back.
- **Money paid back on an order or a layaway plan is a *Refund*,** at the amount paid back. **A canceled order or plan counts what was paid back,** a plan's fee off it, not the value of its goods, and is no refund where nothing was paid.
- **A rule on stock losses counts whole days.** They are read the night after, so a rule of 8 hours found none. Now 8 or 24 hours is yesterday, and 168 the last 7 days.
- **An owner picked later gets the e-mail,** and so does the next one when a case changes hands: a second notification, on *Case owner*.
- **The role *Security system* reads no event.** An event names its cashier and its customer, and a video vendor's key could list them all. It still writes its own, and a second write with the same key is still refused. ⚠ An outside system that reads events back now gets a 403. A site where somebody changed that record type's rights in *Role Permissions Manager* keeps its own rows: untick *Read* there.
- The first three are the service's and count at every retailer it serves, updated or not. The others come with the manifest. No new right. In a copy, take `lpc.py`, `service/app.py` and the manifest again.

### 0.4.0

- **The report and the dashboard *Stock losses*.** Once a night the app reads this month's and last month's stock counts and write-offs: one event for each document and store, with its value, its reason and the document. A count shows what was short and what was over. A value that the site works out again later is put right, and a canceled document goes to 0. Finance opens both with *Accounts Manager*. The type of a stock entry has a new tick, *Not a loss*.
- **New kinds for rules:** *Sale voided* (a sale voided whole), *Receipt reprint*, *Comp* (items given free on an open check), *Loyalty points earned*, *Count difference* and *Write-off*, with six more example rules, switched off. While a rule counts sales voided, reprints or comps, their approvals are no longer *Manager approvals* too, in every store, even when the rule names one.
- **A till order counts once.** A discount or a typed price on an order counted again at its hand-over and at each change. It now counts when the order is placed, and at a change only for what is new.
- **A typed price counts what it took off the list.** On the tills of release 26.12.0, 70 typed over a list price of 80 counted as 80. It is now 10, so look again at the *Amount at least* of a rule on typed prices. Events already written keep their amount.
- **A *Void* rule can count more:** it now also finds the items taken off before a kept sale was voided whole.
- **A quantity is never money.** Three dishes given free were a *Manager approval* of 3.00. They now have no amount.
- **New rights,** agreed once at the update: the app's role reads Reprint Transaction Log, Stock Entry, Stock Entry Type, Stock Reconciliation and Comment; *Loss-prevention investigator* reads Stock Entry and Stock Reconciliation. On a site not updated, the pass works as before. In a copy, take `lpc.py`, `service/app.py` and the manifest again.

### 0.3.1

- **An item a customer was handing back, taken off the basket again, is no longer counted as a *Void*.** From release 27.1.0 the till writes a remark for it (*Taken off, coming back: MILK ×1.0 …*), and the app read that remark as a sold item voided, with an amount. Release 26.12.0 writes no such remark, so nothing changes there. In a copy, take the one line `VOID_LINE` in `lpc.py`.

### 0.3.0

- **A rule per customer no longer adds up every sale to nobody.** Up to 0.2.0 only the customer named on a POS Profile was taken for nobody, but the till rings a sale with no customer on it on the *Cash Customer* of the store's Warehouse. Where the two differ, a store's anonymous sales together met the rule and opened a case on that customer. Such an event now names no customer, at each pass and at **Open a case**. Its cashier, till and store stay, so no other rule counts otherwise.
- Events and cases already written are not changed: close a case that is open on a store's walk-in customer.
- **The app's role reads Warehouse** (that one field, asked for by name). That is a new right, so the retailer agrees to it once, at the update. On a site not updated, the pass works as before. In a copy, take `service/app.py` again and add the right to your manifest.

### 0.2.0

- **The customer's phone, e-mail and address stay on the retailer's site.** Up to 0.1.0, **Open a case** opened the sale whole: those, the tax ID and each item's cost reached the service (it kept none of them). It now asks by name for the same 13 fields as a pass. The customer's and the cashier's names still arrive: a case is about them. No event, score or case changes.
- The app has a new name: it was *Loss-prevention cases*. Its two roles read *Loss-prevention investigator* and *Security system*, and the left menu is headed *Loss prevention*. Its id, its address and its record types stay, and the button stays switched on, with no consent asked again.

### 0.1.0

- First version in the kit: nine example rules (switched off) over refunds, refunds without a receipt, voids, manual discounts, typed prices, no-sale drawer opens, manager approvals, loyalty redemptions and outside events; the quarter-hour pass; cases with their events, score, owner and finding; outside events with their clip; *Open a case* on a sale.

## Adapt it for a retailer

Rename the prefix with `tools/manifest/rename.py` (the service reads it from `LPC_PREFIX`), change the rules and kinds above, and move a retailer's rules between sites with `tools/deploy/copy_records.py`.
