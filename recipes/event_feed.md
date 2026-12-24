# Read iVendNext's events reliably (the event feed)

![A sale with two offers, and the line the outside service recorded](../samples/s3_price_audit/screenshots/s3_flow.gif)

*A sale with two offers at the till; the outside service reads it from the feed and records the one price that broke its rule.*

The event feed tells your service what happened in a retailer's iVendNext: a sale booked, a return, a customer created, goods received. Your service never misses an event, even one that happened **while it was down**. This recipe is for an iVendNext Partner's service, a retailer's system, a BI feed or an AI agent.

**Reference client:** `tools/feed_client/feed_client.py` (Python, standard library only; any language can do the same).

iVendNext keeps a queue of events for each registered application. Your service **pulls** its queue, acts on each event, and **marks it done**. iVendNext pushes nothing to you, so nothing is lost when you are down: the events wait. The reliable feed is the retailer's existing pull feed, not webhooks (a webhook is a call that iVendNext sends to your address when something changes). A webhook may still *nudge* you (appendix A).

**When to use it.** Use it whenever your service must act on what happens in a retailer's iVendNext and must not miss an event.

## 1. Register your application (the install does this)
A manifest (a file of data, not code, that adds your app's records and settings to the retailer's iVendNext) installs your **Registered Application** (`registered_applications`, manifest v2). It is on from the install, with **one feed per app**.

From POS version 2.1.0.667 the install also makes a separate user for your app, `<app>@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it). The install names it on the registration as the **user your service reads as**. A site that installed your app on an earlier release keeps the user it made then: read it from `application_user`, and never build the address. That user has one role, `<PREFIX> Integration`, and works through the API only.

The record types you follow (POS Invoice, Sales Invoice, Customer, Item, Stock Entry …) are on from the install. The install also **gives the role read** on each of them (the consent says *Reads: Batch, POS Invoice, …*), so the retailer's administrator grants nothing. A read beyond those, such as the Item that a sale line names, goes in your manifest's `role_rights` ([the manifest recipe](manifest.md)).

This needs **POS build `2.1.0.691`** or later. On an earlier site the feed's user has no read and your first pass answers 403, so name the build in your README, card and docs page.

The site then connects a hosted app itself, after the install or an update. (Use *Connect again* only if the site could not reach the app, or a key was lost or changed.) An app you host yourself gets its key when the retailer presses *Generate Keys* on that user. An app installed before 2.1.0.667 gets its user at its next version, if its feed names no user. From then on, every change to a followed record adds one row to your queue. The row comes **after** the change commits, so a refused save sends nothing.

iVendNext does **not** send you the changes that your integration user makes, so your writes never come back to you as events.

**Switching it on by script.** A partner who sets a site up from a configuration script, for an app whose registration the install did not make, does three things, not one:
1. **Set the registration's user** to the integration user (a registration that the install made already names the app's user).
2. **Tick each record type** on the registration: `registered_application_events[].enable` is `1` on every row you follow. iVendNext writes a feed row only for a ticked record type. A feed with the user set and no row ticked reads empty.
3. **Expect the row a moment later.** iVendNext writes it in a background task after the save commits. A worker that polls every few seconds is fine; a script that saves a record and reads the feed at once finds nothing. In a test, poll until the feed has been quiet for two passes. (Sample S22's `switch-on` does the first two parts.)

## 2. Pull, act, then mark done
```
loop:
  page = events(limit=100)                 # the OLDEST not-done events, oldest first
  for each event in page:
      if event.id in my seen-set: skip     # a repeat: already acted on
      in ONE transaction of my own:        # my business write + the seen-set entry, together
          act on the event                 #   (read the record over the API if I need its content)
          add event.id to my seen-set
      on failure: failed(event.id, note)   # it stays not-done, with the note, for the next pass
  done(ids of the page)                    # one call
```
- **A queue, not a cursor.** You always ask for the oldest events *not yet done*. A row a slow worker commits late is never skipped behind a cursor.
- **At least once.** An event fetched and not yet marked done comes back. Your **seen-set** is the list of event ids you have acted on. You write it in the same transaction as your work, so the effect happens exactly once **for writes into your database**. A write you make somewhere else (back into the retailer's iVendNext over the API, or to a third system) cannot share that transaction, so make **it** idempotent too: key it on the record or line the event names, and treat "already exists" as done. S3's outside service names each deviation after the sale line, so a second delivery answers 409 and writes nothing.
- **Events carry no content.** An event says *which* record changed and how (`sale.booked`, `customer.created` …). Read the record over the API with your key when you need it. You always get the current version. **Ask for the fields you use, never open a sale by its name** ([how](../guide/01c_how_the_data_travels.md#what-both-outside-systems-share)).
- **Mark done, every time.** iVendNext clears only rows that are done (after 30 days). An application that never marks its rows done grows its queue for ever.

## 3. Two ways to read the queue, one client
The client reads the queue in one of two ways (its `--transport`). Your handler is the same for both.

| | **The feed every retailer has today** (`--transport engine`) | **The scoped feed, the door** (`--transport door`) |
|---|---|---|
| Calls | the record API on *Integration Sync Log* (list your rows, mark them done with `flag = 1`, a note in `error`) | `events` · `done` · `failed`, each a `POST` ([the event feed page](../contracts/pages/event_feed.md)) |
| The key needs | **read + write on Integration Sync Log** and read on the record types you follow (the narrowest grant that works) | read on the record types you follow, and **nothing on the log** |
| Scope | ⚠ **none on the server.** The key can read and mark done **every application's rows**, not only yours. The client filters to the rows of its application, but that is a convention, not a control. Use it only where your service is the retailer's one consumer | **the server's**: only the rows of the caller's application. Another application's event is refused |
| Labels (`sale.booked` …) | applied by the client, from the same published table | decided by the server |
| Status | ✅ works on every retailer today | ✅ **live**: the same POST call was read on a test site on 2026-10-09; the client's crash-and-restart test ran only against our stand-in for it |

Write your handler against the labels and both ways run it unchanged. Prefer the door where your service is not the retailer's only consumer (`--door-prefix ivendnext_mpos.api.feed`, the default).

## 4. The published labels
| Record and event | `event` |
|---|---|
| POS Invoice submitted, not a return / a return | `sale.booked` / `return.booked` |
| POS Invoice canceled | `sale.cancelled` |
| Sales Invoice submitted / canceled | `invoice.booked` / `invoice.cancelled` |
| Sales Order submitted | `order.booked` |
| Customer inserted / updated | `customer.created` / `customer.updated` |
| Item inserted / updated | `item.created` / `item.updated` |
| Stock Entry / Purchase Receipt / Stock Reconciliation submitted | `stock.moved` / `goods.received` / `stock.counted` |
| anything else | `<record type>.<raw event>` (lower case, spaces as `_`); a record deleted since reads `<record type>.deleted` |

**`sale.booked` is every POS Invoice that is not a return**, so also the deposit of an order or a layaway plan, an order's hand-over, a payment to an account and an item returned without its sale. If your app counts, earns or registers something for a sale, read `transaction_mode` on the invoice first: a real sale reads *Sale* ([the event feed page, section 10](../contracts/pages/event_feed.md)). [S22](customer_owned_loyalty.md) and [S44](lucky_draw.md) show how to count an order once.

⚠ With `--transport engine` the client decides the label by reading the record with your key: a POS Invoice your key **cannot read** (a user permission, say) reads as `pos_invoice.deleted`, where the event feed itself, which decides on the server, says `sale.booked`. Give the key read on the whole record type you follow.

**Expect several events per sale.** A till sale followed as POS Invoice produces several rows (inserted, updated, submitted, and more changes). Act on the label you need (`sale.booked`) and mark the rest done.

**Events can lag the sale.** The retailer's background worker writes the rows after the sale commits. When the worker is busy, a sale's events can take about a minute to appear. Never assume an event exists the moment a sale does; the queue catches up.

**Offline sales arrive late.** A sale rung offline produces its events when the till's queue drains. The `at` time can be hours after the customer left. The day's close merges till sales into a back-office Sales Invoice: if you follow both, skip the merged roll-up (`is_consolidated = 1`) or you count every sale twice.

**One till order is several documents**, a layaway plan too, each submitted, and each naming goods of the order:

- the order, a POS Invoice whose `transaction_mode` is `Order`. An order the customer changed stays submitted, and the new order names it in `custom_pos_recall_reference`;
- the order's Sales Order;
- for each hand-over, a POS Invoice in mode `Delivery` with what was handed over that time;
- for each hand-over, a Sales Invoice of its own (`is_consolidated` 0) with those goods again.

Each POS Invoice reads `sale.booked`, and a canceled order reads `return.booked`. A sale paid in full and handed over later has a `Delivery` invoice as well, and no Sales Invoice of its own. The event carries no payload, so read the document before you count it.

**To count what sold, each line once, on the day it sold,** take the POS Invoices whose mode is not `Order`, `Delivery` or `Quotation`, and the Sales Invoices with `is_consolidated` 0 that are not opening invoices (`is_opening`: a balance brought from the old system, sold there). An order then counts when it is handed over, as it was last changed. An order still waiting, or canceled, does not count. Those Sales Invoices include the ones made in Desk and the ones for a web store's orders: leave out any that you already count from Desk or from the web store. A list read answers 20 names at a time unless you send `limit`:

```text
/api/resource/POS Invoice?filters=[["docstatus","=",1],["transaction_mode","not in",["Order","Delivery","Quotation"]]]
/api/resource/Sales Invoice?filters=[["docstatus","=",1],["is_consolidated","=",0],["is_opening","!=","Yes"]]
```

**Reading the POS Invoices alone?** Then count an order on the order itself: leave out every order that a later order (`transaction_mode` `Order`, `is_return` 0) names in `custom_pos_recall_reference`, and skip `Delivery` ([S70](../samples/s70_supplier_funding/README.md) does this). An order's hand-over and its return name the order in that field too: never leave an order out for those. A return is a document of its own, with `is_return` 1 and its amounts below zero; a canceled order is such a return in mode `Order`.

## 5. The nightly reconciliation
Once a night (and after any long outage), list the records booked in a window over the API and compare them with what your seen-set has:
```
FEED_KEY=… FEED_SECRET=… python3 tools/feed_client/feed_client.py reconcile --base … --transport engine --app "<your registered application>" --since "2026-10-04 00:00:00" --doctype "POS Invoice"
```
(This example names the engine transport. `--transport door`, the client's default, works too and is scoped to your application: leave out `--app`.) It lists every record **created** in the window for which your service never saw a `sale.booked` / `return.booked`. Separately, it lists the records whose event is **still in your queue** (late, or `failed` and waiting): those are not missing. Run it right after a pass that ended with backlog 0. Act on what is missing through a handler keyed on the **record** (your seen-set knows events, not records), so acting twice changes nothing. Apart from the one value below it keeps no state: a record you recover is listed again next night while it stays in the window, harmlessly.

**If your working folder is lost** (a container restarted without a lasting disk, a machine replaced), your seen-set starts empty and no longer has the sales it handled before. `reconcile` lists those sales under **`unknown`**, with a sentence saying why, not under `missing`: it cannot tell a sale you handled from one the feed skipped. Look at them in the retailer's iVendNext. A sale created after the new folder began, and skipped by the feed, is still `missing`.

When a seen-set begins, the client notes once the time of the retailer's newest sale, on the retailer's clock, and keeps it in the seen-set's file. So no clock of yours is involved. `run` does this before its first poll. If you call `poll` yourself (as the samples do), call `began(api, store, doctype)` once before it. Without that call, `reconcile` takes the marker on its first night, and a folder that has handled events by then takes none, so the old `missing` list stays. On a lasting disk the list has only what came before the folder's first start (sales rung before your application was registered, for example). It empties as those sales leave your `--since` window. Keep the folder on a lasting disk if you can. The marker belongs to the folder, not to a record type, so `reconcile` of every type you follow uses it; it is the time of the newest record of the type `run` is given, so a record of another type created in the moments between that record and the folder's start reads `missing` (acting on it twice changes nothing, as above). A key that cannot read the type `run` is given (`--doctype`) leaves the folder without a marker, and `run` carries on.

## 6. Run the reference client
```bash
FEED_KEY=… FEED_SECRET=… python3 tools/feed_client/feed_client.py run --base https://shop.example --transport engine --app "<your registered application>" --state state/feed.sqlite --watch 30
```
This is `--transport engine`, the one that works on every retailer today. `--transport door` reads the live door (add `--door-prefix …` only if the prefix differs).
The key and secret come from the environment, never the command line. The client follows no redirect (your key never travels to another host). `dump` prints what the sample handler recorded; `backlog` prints how far behind you are. Replace `sample_handler` with your handler: it receives the event and an open database transaction of yours.

A handler that writes back, end to end (S3, `samples/s3_price_audit/outside/`). A cashier sells a case, a charger and a cable, two of them on offer:

![a sale with two offers](../samples/s3_price_audit/screenshots/01_till_sale_with_offers.png)

The outside service reads the sale from the feed and records the one line priced too far below list:

![the deviations its service recorded from the feed](../samples/s3_price_audit/screenshots/02_deviations.png)

![one deviation](../samples/s3_price_audit/screenshots/03_the_deviation.png)

**Who needs a licence** for *Below list price*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## 7. Two patterns built on the feed

### A value judged only when it changes

Some limits should apply to a **new or changed** value only, such as an item's *Max Discount* (`max_discount`) set over the retailer's ceiling. A save rule of kind `threshold` judges the value on **every** save, so an old record already over the limit is refused at its next unrelated edit. From POS build 2.0.0.654 the threshold rule takes `judge_on_change` and refuses only a new or changed value at the save itself ([save rules page](../contracts/pages/save_rules.md)): use it. Before that build, or to flag rather than refuse, **your service judges it on the feed**. The client's `changed` remembers the last value it saw, in the same transaction as the event (`tools/feed_client/feed_client.py`, two tests):

```python
def handle(ev, db):
    doc = shop.get(ev["doc_type"], ev["doc_name"])
    new, before = F.changed(db, ev["doc_type"], ev["doc_name"], "max_discount", doc.get("max_discount"))
    first_sight = new and before is None and ev["event"] != "item.created"
    if new and not first_sight and float(doc.get("max_discount") or 0) > CEILING:
        flag(doc, before)          # your own record, a notification, or the shop's *Sales to review*: never a silent revert
```

The first time the service sees an existing record it only remembers the value: a record already over the limit before the service started is not flagged at its first unrelated edit. A new record is judged at once.

**The doors it combines:** the event feed and your service. **The limit:** the save is not refused: the value is judged seconds later, and your service flags it. A value edited twice between two polls is judged once, on the value it has when the service reads it. A record changed before the service first saw it is remembered, not judged.

### A settings record that drives rules

The retailer's people change one settings record (a record named `Default` of a record type your app adds, as S22's `PP LYL Settings`). Its values reach the records that enforce them: a save rule's limit (**Retail Save Rule**, its `value`) and a notification's recipients (**Notification**, its `recipients` rows). From POS build 2.0.0.654 a save rule reads its limit and role from a settings record itself (`value_from_type`, [save rules page](../contracts/pages/save_rules.md)), with nothing to copy; a notification's recipients still are not. Before that build, and for recipients, **your service copies them** when the settings record's event arrives (tick your settings record type on the feed registration). S22's `service/settings_sync.py` is the function, standalone and tested (two tests); S22's settings have no limit or recipients, so S22 does not call it:

```python
LINKS = [{"from": "max_redemption_percent", "record_type": "Retail Save Rule", "record": "PP LYL Redemption cap", "field": "value"},
         {"from": "approver_emails", "record_type": "Notification", "record": "PP LYL Big redemption", "recipients": True}]
settings_sync.sync(shop, shop.get("PP LYL Settings", "Default"), LINKS)   # writes only what differs
```

The records it writes are exactly the ones its links name. Give the service's role write on those records and nothing else. A replayed event writes nothing. A notification's rows that name a role or a field of the document are kept. **The limit:** for the seconds between the settings save and the copy, the rule keeps the old value.

## When events wait

**Is it reading?** The app's registration shows **Last Read**, when your service last called `events` (to within five minutes; empty means never). The package's connection test, the one the hosting dashboard draws, answers one line per feed: *Events waiting: N · Last read: ⟨time⟩*, with *Passed* for a feed that is being read, *Failed* when events wait and nothing reads them, and *Inconclusive* for a feed never read with nothing waiting. Some services read their records themselves and follow the feed only to get a user for the app. Such a service writes `"reads_events": false` on the feed in its manifest. It has the feed follow only one record type of the app that is saved now and then, such as its settings. (Each save leaves events that nobody reads, and they stay waiting.) The test then answers *Passed* for that feed, whatever waits on it, and `ivn try` no longer ends on a *Failed* feed after a good try (build 2.1.0.728; on an earlier site the test still reads *Failed*).

**Events wait and nothing happens.** Read your service's log. For a hosted app, `ivn logs` shows the calls it answered. When the lines of a pass are not there, the connection test's *Events waiting · Last read* line says whether your feed is being read. A refused read shows as `1 failed: 403 PermissionError on Sales Invoice`: that is the record type your role cannot read.

On a site from POS build `2.1.0.691`, the record types of the feed are readable once the app is installed or updated there (or once someone presses *Connect again* for an app CitiXsys hosts). So the record type the log names is one your handler reads beyond the feed: add it to `role_rights` in the next version. On an earlier site the install gave no read at all, so the site needs the build first. Either way the next pass catches up, with no reconnect. An app made by the combine tool also counts a retailer's site it could not read as `unread`, with the same text. A reader from before this line existed prints only the class name `FeedError`: build the app again, or copy the new `feed_client.py`.

**A hosted app keeps no keys.** It stores no site address, key or secret. The site hands its key over at connect. Press **Connect again** if it changed.

## Appendix A: the nudge (was the webhook recipe)
A webhook only tells you that something is waiting; it carries **no event**. It is optional, for when you want to pull *now* instead of on your next poll. The retailer may create a Webhook on **Integration Sync Log, after insert**, with a condition on your application's name. It sends **no content** beyond `{"app": "<your application>"}`, and is signed with a secret (`recipes/webhook_receiver.md` §2 for the signature check). On a valid nudge, run one poll. Never treat the nudge as the event: it can be lost, delayed or repeated, and the queue is the record. We have not tested the nudge yet; it is configuration only.

## Technical notes

### What was proven where

- **Proven** on our test bench on 2026-10-04: the client stopped, sales were booked, the client restarted and crashed before marking done, then restarted again. Every event was collected once, and none from another application, on both transports below. On the engine transport that is true only because the client filters to the rows of its application (the key itself can reach the other applications' rows, §3).
- At least once, §2: S3's outside service names each deviation after the sale line, so a second delivery answers 409 and writes nothing (proven by a full replay). Proven: a crash after 3 handled events and before `done`. On restart those 3 were skipped as seen, and none was handled twice.
- The engine transport's scope, §3: ⚠ **none on the server.** The log's application name is plain text, so the grant reaches every application's rows. **Measured:** app A's key read 24 of app B's rows and marked one of them done.
- The door's scope, §3: **the server's**: only the rows of the caller's application. Measured: A's key asking `done` for one of B's ids was refused whole (*"One of these events is not yours."*), B's queue unchanged.
- The door's status, §3: ✅ the door is live. Its `events` call, sent as a POST, was read on a test site on 2026-10-09. The crash-and-restart and two-application results above were taken against our stand-in for the door, which follows the contract. They are **UNPROVEN against the live door**.
- Events per sale, §4: a till sale followed as POS Invoice produced **6 rows** on the bench (inserted, updated, submitted, and three changes).
- Lag, §4: on the bench, with the worker busy (a stock receipt's follow-up background tasks), the rows of two sales took **58 seconds** to appear (measured with sample S3's outside service).
- Reconciliation, §5: **Proven:** with one sale's event deleted on purpose, it named exactly that sale. **Proven on the laptop only**, against an in-memory stand-in for iVendNext: after a lost folder every handled sale reads `unknown` and none `missing`; a sale skipped after the new folder began reads `missing`; a sale still queued reads `still_queued`; a folder that has seen events (an upgrade in place) takes no marker.
- The pictures, §6: our test bench, 2026-10-10; frames: the till at 1440 wide, then Desk. On the bench the feed was read through the program's stand-in door.
- The nudge, appendix A: **UNPROVEN:** the nudge was not run on our test bench (it is configuration only; its signing is the webhook recipe's, proven there).

### Limits, stated
- The door's crash-and-restart results are against the stand-in, not the live door (above).
- `unknown` is bounded two ways: a sale is dated by when its draft was saved, so a draft saved before the loss, submitted after it and then skipped reads `unknown`; and the marker is taken at the first pass that reaches the retailer's iVendNext, so a sale skipped during a start-up outage reads `unknown`. Both are listed, never silent. After a restart the list has the window's sales from before it that the new folder did not handle, for as long as they stay inside `--since`; only a lasting disk keeps it empty.
- Measured with two applications: 4 sales and 1 customer on the engine transport, 3 and 1 on the door; volume beyond that is the scale-profile kit's (`tools/scale_profile/`), and it is sequential.
- The engine's grant cannot be scoped today; the proposed engine change (the log's application name as a link, the cashier's rights on the log narrowed) has been proposed to our product team.
