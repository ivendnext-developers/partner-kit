# Loss prevention: cases from the till's exceptions

A chain's loss-prevention team follows the till's exceptions. These are:

- refunds, and refunds without a receipt;
- items voided, and sales voided whole;
- manual discounts and typed prices;
- no-sale drawer opens;
- manager approvals;
- receipts printed again, and items given free on an open check;
- loyalty points redeemed and earned.

This recipe reads them after the sale and scores them by rules that the team writes. When a cashier, till, store or customer meets a rule, the app opens a case. The case has an owner, the events, the score and the video clip, and the team follows it to a finding. A CCTV, alarm or EAS (electronic article surveillance) system writes its events to the same place. Once a night it also reads the stock counts and the write-offs, and shows what each store lost last month, and why. **Reference implementation:** `samples/s67_loss_prevention/`.

**Doors it uses:** a hosted service with a schedule, the record API (reading the retailer's records after the sale, writing the app's records), a Desk action on a submitted sale, and a manifest with three new record types and a table inside one, a Connections link on the sale, one notification, two reports, a dashboard and default records. It changes nothing at the till.

**Who meets it:** the loss-prevention team, every day (rules, cases, findings); store managers for the cases of their store; finance, once a month, for the stock losses; a security system writing events.

**Who needs a licence** for *Loss prevention*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record types, the roles *Loss-prevention investigator* (`PP LPC Investigator`) and *Security system* (`PP LPC Outside System`), a separate user for the app, and the button *Open a case*, and hands the service the button's secret. The fifteen example rules come switched off.
2. **Give *Loss-prevention investigator*** to the loss-prevention team and the store managers (it may also change the rules). The retailer may already limit a store manager to one store with a user permission. That manager sees the cases and events of that store, and those with no store.
3. **Change the rules** (below) to your counts, windows and scores, set *Cases go to*, and tick *Enabled*. The first pass reads back about a day.
4. **Stock losses:** finance types *Stock losses* in Desk's search bar, for the dashboard (the totals) or the report (the list), with *Accounts Manager*, a role they hold (to open a count or a write-off from there, a stock role too). Where stores book goods they use themselves as a *Material Issue*, make a Stock Entry Type for them and tick **Not a loss** on it.
5. **For each outside system**, a user (tick *Is Desk User*; it never signs in) with *Security system* alone, and its API key (*Generate Keys*), as below. The role writes events and reads none; like any Desk user's key, this one can still list the site's users by sign-in name and full name.

### Rules

A rule (*PP LPC Rule*) counts one kind of event for one cashier, till, store or customer within a window:

- **Event:** *Refund*, *Refund without receipt*, *Void*, *Manual discount*, *Price typed*, *No-sale drawer open*, *Manager approval*, *Sale voided*, *Receipt reprint*, *Comp*, *Loyalty redemption*, *Loyalty points earned*, *Count difference*, *Write-off* or *Outside event* (and for outside events, optionally, **From**: *CCTV*, *EAS*, *Alarm* or *Other*).
- **Per:** *Cashier*, *Till*, *Store* or *Customer*.
- **At least** events **within hours** (8: about one shift; *Count difference* and *Write-off* are read the night after, so they count by whole days and by the document's own date: 8 or 24 is yesterday), and optionally an **Amount at least** they reach together.
- **Score:** added to the case once when the rule is met. The cases list sorts by score.
- **Cases go to:** who owns a case the rule opens (e-mailed when the case is theirs). **Store:** blank for every store, or one store to try it first.

The pass reads only the kinds an enabled rule counts, except the two stock kinds, which it reads every night for the report. A stock loss names no person, so count those two per *Store*.

![A rule: refunds by one cashier, at least 3 within 8 hours, score 3, its cases to the team's owner](../samples/s67_loss_prevention/screenshots/rule.png)

*A rule, switched on with its owner set.*

### Events

An event (*PP LPC Event*) is one thing that happened: its kind, where it came from (*Till*, *Stock*, or the outside system), when, the store, the till, the cashier, the customer, the sale, an amount, a line of detail and the clip's address. From the till's records:

| Event | Read from |
|---|---|
| Refund | a submitted return, at its total; goods taken back with no sale named (a sale whose lines are *Item Return*); money paid back on an order or a layaway plan, at the amount paid back. A canceled order or plan is a return of all its goods to the site: it counts what was paid back, and nothing where nothing was paid |
| Refund without receipt | a return, or goods taken back, that names no original sale (a second event on the same sale) |
| Void | each void line the till writes in a sale's remarks, in the cashier's language, within the cashier's authority or approved, and items voided before a kept sale was voided whole. An item that the customer was handing back, taken off the basket again, is none |
| Sale voided | a sale voided whole. With *Save Voided Transaction* on (Retail Setting), the till keeps it: its total, its reason and its items. With it off, only a void that a manager approved at the till is counted, with no till, amount or items |
| Manual discount | a sale with a whole-sale discount that the cashier gave, or lines discounted manually (one event per sale; not promotions, coupons or a Desk POS sale discount) |
| Price typed | a sale with a price the cashier typed (one event per sale); its amount is what the typed prices took off the list |
| No-sale drawer open | each drawer opened with *No sale* |
| Manager approval | a manager's answer to the till's approval request (approved, used or refused), and an approval given on a till's day when an offline till's sales were posted. While a rule counts *Sale voided*, *Receipt reprint* or *Comp*, their approvals count there instead, from the day it is switched on, in every store, even when the rule names one. A quantity (dishes given free, or voided after the order went to the kitchen) is never an amount |
| Receipt reprint | a receipt somebody printed again more than 30 minutes after the sale, once for each sale, person and day; the till logs each press, whether paper came out or not. It names no till: the log does not say which one printed it |
| Comp | items given free on an open check. It names the person who allowed it, and holds no amount |
| Loyalty redemption | points taken out of a customer's loyalty account on a sale (a return's take-back of earned points is not one) |
| Loyalty points earned | points a sale put into a customer's account (points that a return gives back are none, and nor is a referral's bonus on a friend's sale) |

Every quarter of an hour the pass reads each kind's records changed since that kind's newest event (less an hour, so a record saved late is not missed; at most 26 hours back, so a rule switched on mid-day reads its kind from a day back) and writes each event once. A sale to a store's walk-in customer names no customer: the *Cash Customer* on its Warehouse, where the till rings a sale with no customer on it, and the customer a POS Profile names ([why both](customer_segments.md#a-stores-walk-in-customer)).

**A till order counts once,** for its discounts and typed prices: when it is placed. The till books its hand-over, and each change, as sales of their own with the same lines. A change counts only for what is new on it (`counted_once` in `service/app.py`). An order changed to more units at the same discount or price keeps its first event, with the first quantity.

### Stock losses

At the first pass from 02:00 on, on the site's clock, the app reads this month's and last month's submitted stock documents and writes one event for each document and store:

| Event | Read from | Reason |
|---|---|---|
| Write-off | a Stock Entry whose purpose is *Material Issue*, at the value the site gave it | its type, when it is not the plain one; *Disposal* (*Expiry and recall*); *Old stock* (*Aged stock*); *See note* where someone typed a remark, or a comment on iVendNext Handheld; else *Not given* |
| Count difference | a Stock Reconciliation whose purpose is *Stock Reconciliation*, on the lines whose quantity changed: *Short*, *Over*, and the loss they leave | *Count* |

- **What is no loss:** the ingredients that *Recipes and food cost* issues for the dishes sold, the parts that *Repairs* issues, a type with **Not a loss** ticked, a store's opening stock, and a cost price put right.
- **The figures follow the site's.** When a supplier's receipt arrives late, the site works out the value of a loss again. The next night puts the event right. A canceled document goes to 0, and no rule counts it. A case keeps the amount it was opened with.
- **The store:** a write-off or a count in a returns store belongs to the store that took the goods back, where one POS Profile's store alone names that returns store.
- **Nobody is named:** *Cashier* stays blank, and *Detail* says who entered it. A supervisor who enters the month's count would otherwise get the store's whole shortage on their case.
- **The dashboard** *Stock losses* adds up last month on the site: the total, by reason, and by store. **The report** is the list behind it. Its *Totals* row adds the rows on the screen, 2,500 at most, so read a large chain's total on the dashboard.

### Cases

The app opens a case (*PP LPC Case*) when a cashier, till, store or customer meets a rule and has no open case. If a case is already open, it gets the new events and the rule's score instead. While a cashier's or a customer's case is open, it gathers that person's other events within its rules' windows as they come (points that customers earned are no evidence on their cashier): the no-sale drawer open joins the three refunds. A till's case gathers only the kinds it met and the outside events at that till; a store's case gathers none (every event in a store is no evidence). A rule adds its score to a case once.

![A case: its owner, store and why, the sale flagged manually and the CCTV event on it, each with its clip](../samples/s67_loss_prevention/screenshots/case.png)

*A case on a demo site: a sale flagged manually, and the CCTV system's event for the same sale with its clip.*

The team works the case in Desk: *Open*, *Investigating*, *Closed*. Closing needs the **finding** (the form asks for it). After a case closes, a new one for the same subject counts only events after the close (its time is stamped from the save that closed it, on the next pass). A stock loss counts from the night it was read, because nobody had seen it when the case was closed.


### Open a case manually

On any submitted sale, **Loss prevention → Open a case** asks why (and a clip address, optionally). It writes a *Flagged by hand* event (the event's name, as Desk shows it) for that sale and puts it on its cashier's open case, or opens one owned by whoever pressed. The answer opens the case.

### An outside system writes an event

With `Authorization: token <API Key>:<API Secret>` (the outside system's user's *Generate Keys*) and `Content-Type: application/json`:

```
POST /api/resource/PP%20LPC%20Event
{"kind": "Outside event", "source": "EAS", "at": "2026-12-10 14:32:05",
 "store": "Store 1 - QM", "till": "Store 1-Till-1", "sale": "ACC-PSINV-2026-00042",
 "clip": "https://video.example/clips/42", "detail": "Alarm at exit 2",
 "event_key": "EAS-0042"}
```

- `at` is the site's clock (the time zone in System Settings), with no zone.
- `event_key` is the system's id. Start it with the system's name (`EAS-0042`), so that two systems never share one. The key is unique: the site refuses a retry with the same key, so the event is never written twice.
- `store` is the warehouse's name exactly as Desk lists it; `till` the till's name as POS Terminal lists it.
- Name the store, and the till or the sale where the system knows them. An event that names a sale takes the sale's cashier, till and store on the next pass, and joins every open case that has that sale, however late the clip comes.

## Limits

- Events are read after the sale, on the next pass (within about a quarter of an hour). Nothing is stopped at the till: *Checkout limits* does that, and *Below list price* records each line sold below list.
- An outside system sends its events and cannot read them back: an event names its cashier and its customer.
- A record the site refuses to take as an event is skipped and named in the pass's log line (`failed`); a record type the app may not read is named there as `missed`.
- A sale voided whole leaves nothing to read in three cases: *Save Voided Transaction* is off and the cashier may void a sale alone (or it is voided at the Desk POS); the last item is voided, which ends the sale; a held sale is canceled at the till, which deletes it.
- iVendNext Handheld offers no type for goods taken out of stock, so goods a store used itself and took out there count as a loss, with the reason *See note*, or *Not given* where nobody typed one. Book them in Desk.
- The dashboard adds up the values as they were booked. Where companies keep their books in different currencies, read the report for one store at a time.
- A stock loss posted today shows tomorrow. A loss older than last month is not put right any more.
- The app keeps no loyalty account and changes no sale.

## Technical notes

- The pass is a scheduled function (`app.json` `"schedule"`); `service/app.py` `pass_site` stamps closed cases, writes the events (`collect`), fills an outside event from its sale, then scores (`score`).
- Goods taken back with no sale are no return to the site: the till books a sale (`is_return` 0) whose lines have the mode *Item Return* (`refund_events`). A canceled order's return carries the goods' whole value; what was paid back is in `paid_amount`, below 0, as on a payment (`AR-SO`) that gives money back. Its `custom_ar_payment_total` is what was collected, so a layaway plan's cancellation fee is still in it.
- A void line is read by its shape, `<word> : <item> ×<qty> (<amount>) : <reason>…`, so the till's words in Spanish, French or Arabic read as in English.
- The till marks the cashier's whole-sale discount in `custom_mpos_sale_discount_pct` or `custom_mpos_sale_discount_amt`. A promotion on the whole transaction sets the sale's discount, but never that mark.
- `service/app.py` asks for the sale's fields by name (`SALE`), at a pass and at **Open a case**. The whole record would bring the customer's phone, e-mail and address.
- A sale voided whole and its approval are one event, under the approval's own key. So an approval already written as a *Manager approval* is never counted twice.
- The site keeps a count line's *quantity difference* as text, so the read leaves out `"0"`, `"0.0"` and `"-0.0"` (`counts`). Totals come from the list API's own sums, by document and store.
- When the site values stock again, it does not move a document's *modified*. So the night compares two whole months with the events (`lpc.night_changes`); a read by *modified* would miss it.
- A night's turn is one claim for each site and day in the table that keeps the retailers. A night that did not finish gives it back.
- An event's key is `<record type>/<name>[/<line>]` for the till's records, so a second pass writes nothing twice; the outside system's key is the one it sends.
- A case's write carries its `modified` as read, so an edit made in Desk meanwhile is never written over: the next pass adds what it found.
- A grouped count (`count(name) as n`, `sum(amount) as total`, grouped by the rule's *Per*) decides which subjects meet a rule; the subject's events are then read and added.
- A sale's lines are read through the sale with a filter on the line (`["POS Invoice Item", "custom_discount_source", "=", "Manual Discount"]`) and the line's fields named as `` `tabPOS Invoice Item`.<field> ``.
