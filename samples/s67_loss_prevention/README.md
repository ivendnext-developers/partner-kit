# S67 — Loss-prevention cases (`pp_lpc`): the till's exceptions scored into cases

A supermarket chain's loss-prevention team wants to know, every day, which cashier, till or store is refunding, voiding, discounting or opening the drawer more than it should, and to follow each pattern to its end with the video beside it. With this app the team writes **rules** (*3 refunds by one cashier within 8 hours*, *2 refunds without a receipt at one till*, *3 EAS alarms at one store within an hour*), each with a score. Every quarter of an hour the app reads the day's till records after the sale, writes one **event** for each refund, void, manual discount, typed price, no-sale drawer open, manager approval and loyalty redemption, and opens a **case** for the cashier, till, store or customer that meets a rule, with its events listed and its score. The case gathers that cashier's other events of the shift as they come, has an owner, and is closed with a finding. A CCTV, alarm or EAS system writes its own events over the record API with the clip's address, and the clip lands on the case. **Open a case** on a sale does the same by hand.

![A case on a demo site: its owner, store and why, the sale flagged by hand and the CCTV event on it, each with its clip](screenshots/case.png)

**Industries:** every industry

**When to use it:** a retailer with many stores and tills wants exceptions scored the same way everywhere, followed to a finding, with the video evidence linked, and an outside security system writing to one place.

## Start from it

```bash
ivn new acme_lpc --from s67
```

## What to change

What a partner usually changes:

- **The rules:** none in code. The nine example rules are records the retailer edits (`records` in `manifest.json`), installed switched off: the count, the window, the amount, the score, who owns the cases.
- **What counts as an event:** each kind is read in `service/app.py` (`read_kind`) and built in `lpc.py` (`refund_events`, `void_events`, `discount_event`, `price_event`, `drawer_event`, `request_event`, `override_log_event`, `loyalty_event`). A kind of your own (a gift card sold and refunded the same day, say) is a function there and an option on *Event*.
- **The score:** each rule met adds its score once (`lpc.Case.meet`). A weighted or decaying score is a partner's version.
- **The outside systems:** a video vendor's overlay (finding the clip for a sale, writing its event) is the partner's own: it writes a *PP LPC Event* as below.
- **The names:** the record types in `manifest.json`; `LPC_PREFIX` names them for the service.

More: the [recipe](../../recipes/loss_prevention.md).

**The customer sets, in this order:**

1. The role **PP LPC Investigator** for the loss-prevention team and for store managers (the install makes it with no user). With it they may also change the rules. A store manager the retailer already limits to their store with a user permission on it sees that store's cases and events, and those with no store.
2. The nine example rules come switched off. Change the counts, the windows and the scores to your own, set **Cases go to** (who owns a case the rule opens; they are e-mailed when it opens), and tick **Enabled** on the ones you want. The first pass reads back about a day. A rule's *Store* tries it in one store first.
3. For each CCTV, alarm or EAS system that writes events: a user (tick *Is Desk User*; it never signs in) with the role **PP LPC Outside System** alone (it creates and reads events, nothing else), and its API key (*Generate Keys* on the user).

What the app's own role may do, and no more: on the app's own record types, read the rules and read, write and create events and cases (`permissions` in `manifest.json`); from `role_rights`, read POS Invoice, Cash Drawer Log, Retail Override Request, Manager Override Log, Loyalty Journal, POS Profile, POS Terminal, POS Opening Entry and System Settings. It writes nothing to a sale and holds no loyalty account. *PP LPC Investigator* reads sales and POS Profiles (the button re-checks that whoever presses it may read the sale, and the sale's form reads its profile) and may pick a store and a customer (select on Warehouse and Customer).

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

## An outside system writes an event

One call, with the outside system's own key: its user holds *PP LPC Outside System* alone, and *Generate Keys* on it gives an API Key and an API Secret (shown once). Send `Authorization: token <API Key>:<API Secret>` and `Content-Type: application/json`, and write the spaces in the address as `%20`:

```
POST /api/resource/PP%20LPC%20Event
{"kind": "Outside event", "source": "CCTV", "at": "2026-12-10 14:32:05",
 "store": "Store 1 - QM", "till": "Store 1-Till-1", "sale": "ACC-PSINV-2026-00042",
 "clip": "https://video.example/clips/42", "detail": "Refund with no customer at the counter",
 "event_key": "CCTV-42"}
```

`at` is the site's own clock (System Settings' time zone), written as above with no zone. `event_key` is the system's own id for the event, begun with the system's name (`CCTV-42`, `EAS-42`) so two systems never share one: a second write with the same key is refused, so a retry never doubles it. `store` is the warehouse's name exactly as Desk lists it (a wrong one is refused); `till` the till's name as POS Terminal lists it; `detail` up to 140 characters. Name the store, and the till or the sale where the system knows them; an event that names a sale takes the sale's cashier, till and store on the next pass, and lands on every open case holding that sale, however late it comes.

## When something is down, and offline

- Each kind is read from its own newest event (less an hour, at most 26 hours back): a pass that did not run, or a rule switched on mid-day, catches up on the next. Each event is written once (its key is unique). A record the site refuses to take as an event is skipped and named in the pass's log line (`failed`), and a record type the app may not read is named there too (`missed`): a rule that never fires is looked up there.
- A sale rung offline is read when its till's queue posts it.
- A case someone is editing in Desk at the moment the pass writes it is left alone, and the next pass adds what it found.
- **Open a case** answers within the button's 8 seconds; if the service is down the site says so and nothing is written.

## What it does not do

- It changes nothing at the till: *Till guard rules* and *Price-deviation audit* stay the till's guards.
- It counts the cashier's own whole-sale discount and lines discounted by hand: a promotion (on the basket or a line) and a coupon are not counted, and nor is a sale discount given at the Desk POS, which carries no cashier's mark.
- A loyalty redemption is points taken out on a sale; a return taking back the points its sale earned is not one.
- A sale to a POS Profile's walk-in customer names no customer, so a rule per customer never counts the anonymous sales together.
- A store's case lists the events that met its rules; a till's case those and the outside events at that till; a cashier's or a customer's case also gathers that person's other events of the window.
- It holds no loyalty account: a hold is the loyalty program's own setting.
- It adds no case board page: the list of cases, sorted by score, with its filters (and Desk's Kanban view of it) is the board.

## Versions

### 0.1.0

- First version in the kit: nine example rules (switched off) over refunds, refunds without a receipt, voids, manual discounts, typed prices, no-sale drawer opens, manager approvals, loyalty redemptions and outside events; the quarter-hour pass; cases with their events, score, owner and finding; outside events with their clip; *Open a case* on a sale.

## Make it your own

Rename the prefix with `tools/manifest/rename.py` (the service reads it from `LPC_PREFIX`), change the rules and kinds above, and move a retailer's rules between sites with `tools/deploy/copy_records.py`.
