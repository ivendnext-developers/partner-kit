# Loss prevention: cases from the till's exceptions

A chain's loss-prevention team follows the till's exceptions. These are:

- refunds, and refunds without a receipt;
- voids;
- manual discounts and typed prices;
- no-sale drawer opens;
- manager approvals;
- loyalty redemptions.

This recipe reads them after the sale and scores them by rules that the team writes. When a cashier, till, store or customer meets a rule, the app opens a case. The case has an owner, the events, the score and the video clip, and the team follows it to a finding. A CCTV, alarm or EAS (electronic article surveillance) system writes its events to the same place. **Reference implementation:** `samples/s67_loss_prevention/`.

**Doors it uses:** a hosted service with a schedule, the record API (reading the retailer's records after the sale, writing the app's records), a Desk action on a submitted sale, and a manifest with three new record types and a table inside one, a Connections link on the sale, one notification, one report and default records. It changes nothing at the till.

**Who meets it:** the loss-prevention team, every day (rules, cases, findings); store managers for the cases of their store; a security system writing events.

**Who needs a licence** for *Loss prevention*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record types, the roles *Loss-prevention investigator* (`PP LPC Investigator`) and *Security system* (`PP LPC Outside System`), a separate user for the app, and the button *Open a case*, and hands the service the button's secret. The nine example rules come switched off.
2. **Give *Loss-prevention investigator*** to the loss-prevention team and the store managers (it may also change the rules). The retailer may already limit a store manager to one store with a user permission. That manager sees the cases and events of that store, and those with no store.
3. **Change the rules** (below) to your counts, windows and scores, set *Cases go to*, and tick *Enabled*. The first pass reads back about a day.
4. **For each outside system**, a user (tick *Is Desk User*; it never signs in) with *Security system* alone, and its API key (*Generate Keys*), as below.

### Rules

A rule (*PP LPC Rule*) counts one kind of event for one cashier, till, store or customer within a window:

- **Event:** *Refund*, *Refund without receipt*, *Void*, *Manual discount*, *Price typed*, *No-sale drawer open*, *Manager approval*, *Loyalty redemption* or *Outside event* (and for outside events, optionally, **From**: *CCTV*, *EAS*, *Alarm* or *Other*).
- **Per:** *Cashier*, *Till*, *Store* or *Customer*.
- **At least** events **within hours** (8: about one shift), and optionally an **Amount at least** they reach together.
- **Score:** added to the case once when the rule is met. The cases list sorts by score.
- **Cases go to:** who owns a case the rule opens (e-mailed when it opens). **Store:** blank for every store, or one store to try it first.

The pass reads only the kinds an enabled rule counts.

![A rule: refunds by one cashier, at least 3 within 8 hours, score 3, its cases to the team's owner](../samples/s67_loss_prevention/screenshots/rule.png)

*A rule, switched on with its owner set.*

### Events

An event (*PP LPC Event*) is one thing that happened: its kind, where it came from (*Till*, or the outside system), when, the store, the till, the cashier, the customer, the sale, an amount, a line of detail and the clip's address. From the till's records:

| Event | Read from |
|---|---|
| Refund | a submitted return sale; its amount is the refund |
| Refund without receipt | a return that names no original sale (a second event on the same sale) |
| Void | each void line the till writes in a sale's remarks, in the cashier's language, within the cashier's authority or approved |
| Manual discount | a sale with a whole-sale discount that the cashier gave, or lines discounted manually (one event per sale; not promotions, coupons or a Desk POS sale discount) |
| Price typed | a sale with a price the cashier typed (one event per sale); its amount is what the typed prices took off the list |
| No-sale drawer open | each drawer opened with *No sale* |
| Manager approval | a manager's answer to the till's approval request (approved, used or refused), and an approval given on a till's day when an offline till's sales were posted |
| Loyalty redemption | points taken out of a customer's loyalty account on a sale (a return's take-back of earned points is not one) |

Every quarter of an hour the pass reads each kind's records changed since that kind's newest event (less an hour, so a record saved late is not missed; at most 26 hours back, so a rule switched on mid-day reads its kind from a day back) and writes each event once. A sale to a store's walk-in customer names no customer: the *Cash Customer* on its Warehouse, where the till rings a sale with no customer on it, and the customer a POS Profile names ([why both](customer_segments.md#a-stores-walk-in-customer)).

### Cases

The app opens a case (*PP LPC Case*) when a cashier, till, store or customer meets a rule and has no open case. If a case is already open, it gets the new events and the rule's score instead. While a cashier's or a customer's case is open, it gathers that person's other events within its rules' windows as they come: the no-sale drawer open joins the three refunds. A till's case gathers only the kinds it met and the outside events at that till; a store's case gathers none (every event in a store is no evidence). A rule adds its score to a case once.

![A case: its owner, store and why, the sale flagged manually and the CCTV event on it, each with its clip](../samples/s67_loss_prevention/screenshots/case.png)

*A case on a demo site: a sale flagged manually, and the CCTV system's event for the same sale with its clip.*

The team works the case in Desk: *Open*, *Investigating*, *Closed*. Closing needs the **finding** (the form asks for it). After a case closes, a new one for the same subject counts only events after the close (its time is stamped from the save that closed it, on the next pass).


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
- A record the site refuses to take as an event is skipped and named in the pass's log line (`failed`); a record type the app may not read is named there as `missed`.
- The app keeps no loyalty account and changes no sale.

## Technical notes

- The pass is a scheduled function (`app.json` `"schedule"`); `service/app.py` `pass_site` stamps closed cases, writes the events (`collect`), fills an outside event from its sale, then scores (`score`).
- A void line is read by its shape, `<word> : <item> ×<qty> (<amount>) : <reason>…`, so the till's words in Spanish, French or Arabic read as in English.
- The till marks the cashier's whole-sale discount in `custom_mpos_sale_discount_pct` or `custom_mpos_sale_discount_amt`. A promotion on the whole transaction sets the sale's discount, but never that mark.
- `service/app.py` asks for the sale's fields by name (`SALE`), at a pass and at **Open a case**. The whole record would bring the customer's phone, e-mail and address.
- An event's key is `<record type>/<name>[/<line>]` for the till's records, so a second pass writes nothing twice; the outside system's key is the one it sends.
- A case's write carries its `modified` as read, so an edit made in Desk meanwhile is never written over: the next pass adds what it found.
- A grouped count (`count(name) as n`, `sum(amount) as total`, grouped by the rule's *Per*) decides which subjects meet a rule; the subject's events are then read and added.
- A sale's lines are read through the sale with a filter on the line (`["POS Invoice Item", "custom_discount_source", "=", "Manual Discount"]`) and the line's fields named as `` `tabPOS Invoice Item`.<field> ``.
