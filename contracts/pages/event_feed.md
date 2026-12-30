<!-- Source: ivendnext/iVendNext_PWA docs/extending/event_feed.md @ b36471ac3a54, copied unchanged except the links: its one home is there; a defect here is a defect there: report it through the feedback forms (feedback/README.md in this repository), and we take it to the product's board. -->
# Event feed

**Contract:** [`event_feed.v1.schema.json`](../extension_contracts/event_feed.v1.schema.json)
· samples: [`samples/event_feed/`](../extension_contracts/samples/event_feed/)
· code: `api/feed.py` (the three calls), `business_logic/feed.py` (every rule, the label table).

## 1. What it is and when it fires

Your app's own queue of what changed in the shop: a sale booked, a customer created, goods received. You
**pull** it — nothing is pushed at you — with your own API key, mark what you handled as done, and leave
what failed with a note. It is a queue, not a cursor: an event stays until you mark it done, so a change
a slow worker commits late is never skipped. **At least once**: be ready to see an event twice.

The engine writes one event per **document step** a change runs, per registered application that follows
that record type, after the change commits (a background job, so seconds later). So one change arrives as
**several events**: a booked sale writes `pos_invoice.on_update`, `sale.booked` and `pos_invoice.on_change`
(and `pos_invoice.after_insert` when it is inserted already submitted); a new customer writes
`customer.created`, `customer.updated` and `customer.on_change`. Act on the labels you need and mark the
rest done. A change saved by your own application's user
writes no event for you: you never receive an echo of your own writes.

**Setting it up.** List the feed under `registered_applications` in your manifest: one feed per app,
with every record type it follows in its `events`. The install makes the **Registered Application**
record, switched on, and **your app's own user**, `<app>@integration.example`, named on it as the user
whose API key you call with (`application_user`). That user holds one role of yours, `<PREFIX> Integration` (made
empty if your manifest does not declare it), and the site's automatic Desk User role, works through the API only (it can never sign in to Desk,
even with a password) and takes no seat. A site that installed your app on an earlier release keeps
the user it made then, at `<app>@integration.invalid`, and an update finds it: read the user from
`application_user`, never build the address. A hosted app receives its key at connect (`user:<email>`); for
an app you host yourself, the shop makes the key on that user (User, Generate Keys), or the install hands
it over when your manifest declares `app_user_rights`. The uninstall
removes the feed, then the user and its key (a user an open check or another point-of-sale record still
names is kept switched off, its role, key and till ticks removed, and taken up again by a reinstall, which
gives back only the ticks the manifest declares). Each record type arrives ticked on, under the install's one consent, and the shop can untick one. Nobody can give
that user a password or another role. **The install gives that role read on every record type the feed
follows** (on a site whose registration shows **Last Read**; an older site gives no read, and warns an unknown kind): one permission row per record type, read only, named on the consent as *Reads: …*, and
removed at uninstall; a row the shop already gave the role is left exactly as it is. An app installed before that
gets its reads at its next update, or, for an app CitiXsys hosts, when *Connect again* is pressed on its package. Anything else the
app reads or changes (a Customer it enrols, a Batch it looks up) is a right your manifest declares for one of
your own roles under `role_rights` ([installing a manifest](package_install.md#rights-for-your-own-roles)), or
the shop's to grant. ⚠ Disabling the user stops its key at the app's next call, and every service of the app that
reads the site stops with it: enable the user again, then, for an app CitiXsys hosts, press *Connect again* on its package. To cut the
app off, uninstall it, or make a new key on its user: that stops the app for good, except an app hosted by
CitiXsys, which receives the new key at its next update or when *Connect again* is pressed. One user, one
registration: a key registered to two applications is answered *"not registered"*. An app that reads its
records itself and lists the feed only to get its own user writes `"reads_events": false` on the feed, and has
the feed follow only the app's own record (its settings): each save of it leaves two events (three when the record is
first made) that are never read and stay waiting, and the connection test still answers *Passed*, so a record saved now and then keeps the list short.

Any record type can be followed, the till's own included: a registration that follows **Retail Override
Request** receives each manager approval as `retail_override_request.on_update` (requested, approved,
denied, used by a sale), with no code — for a partner that reports on approvals. The application's user
reads Retail Override Request because the feed follows it: the install gives its role that read.

**Is it reading?** The registration carries **Last Read**: when your app last called `events`, to within five minutes (the stamp
moves at most once in five minutes, so a worker polling every few seconds costs nothing). Empty means it has never read. The
package's **Test connection points** door (`ivendnext_mpos.api.extension_package.test_connection`, the one the
hosting dashboard reads) answers one line per feed: *Events waiting: N · Last read: ⟨time⟩*, or *… never*, and
when events are waiting and nothing has read them, *The app has not read its events. Ask its maker to check the
app's log.* A feed that is being read answers *Passed*; never read with events waiting, *Failed*, and so does one the app
reads but leaves events waiting from before its last read (*The app reads its events but has not marked N done…*);
never read with nothing waiting yet, *Inconclusive*. A feed marked `"reads_events": false` answers *Passed*,
*… The app reads its records itself.*, whatever waits.

## 2. Version

Version 1: the three calls and the label table below. A new label may be added in version 1; an existing
label never changes meaning.

## 3. What you send, and what comes back

Each call is a `POST` to `/api/method/ivendnext_mpos.api.feed.<call>` with your API key
(`Authorization: token <api_key>:<api_secret>`). The framework wraps every answer as
`{"message": <answer>}`.

| Call | You send | You get |
|---|---|---|
| `events` | `limit` (1 to 500, 100 when left out) · `page` (left out to start from the oldest) | `{"events": [...], "page": "<token>" or null, "backlog": <how many not done>}` |
| `done` | `ids`: 1 to 500 of your events | `{"done": <count>}` |
| `failed` | `id` and `error` (your note, 1 to 1000 characters) | `{"ok": true}` |

One event:

```json
{"id": "a1b2c3d4e5", "event": "sale.booked", "doc_type": "POS Invoice", "doc_name": "ACC-PSINV-2026-00042",
 "raw_event": "on_submit", "at": "2026-10-07T14:02:11"}
```

- `events` returns your events **not yet done**, oldest first. Without `page` a call always starts at the
  oldest one, so an event you neither mark done nor failed comes back. `page` only pages through the
  backlog of the call that gave it out.
- The event carries no payload. Read the record through the API, with your key's own rights.
- `failed` leaves the event undone, at the head of the queue, carrying your note for a support call;
  page past your failures.

**The label table** (`feed.LABELS`):

| Record type and raw event | `event` |
|---|---|
| POS Invoice · on_submit | `sale.booked`, or `return.booked` for a return |
| POS Invoice · on_cancel | `sale.cancelled` |
| Sales Invoice · on_submit / on_cancel | `invoice.booked` / `invoice.cancelled` |
| Sales Order · on_submit | `order.booked` |
| Customer · after_insert / on_update | `customer.created` / `customer.updated` |
| Item · after_insert / on_update | `item.created` / `item.updated` |
| Stock Entry · on_submit | `stock.moved` |
| Purchase Receipt · on_submit | `goods.received` |
| Stock Reconciliation · on_submit | `stock.counted` |
| anything else | `<record type in lower case, spaces as _>.<raw event>` |
| a record deleted since the event was written | `<record type in lower case, spaces as _>.deleted` (`pos_invoice.deleted`); a virtual record type's reads by its raw event |

⚠ **Three things that book sales twice if missed.**

- **The day's roll-up Sales Invoices** (`is_consolidated = 1`) produce events too and read `invoice.booked`: if you
  follow both POS Invoice and Sales Invoice, skip the roll-ups.
- **`at` is when the change committed:** an offline sale's events appear when the till drains it, which can be hours
  after the customer left.
- **One till order is several documents,** a layaway plan too, each submitted and each naming the same goods: the order
  (a POS Invoice whose `transaction_mode` is *Order*) and its Sales Order; then, for each hand-over, a POS Invoice in
  mode *Delivery* and a Sales Invoice of its own (`is_consolidated = 0`), both with what was handed over that time. An
  order the customer changed stays submitted too, and the new order names it in `custom_pos_recall_reference`. From
  27.1.0 a layaway plan's order carries the plan's number in `custom_mpos_layaway_plan`, empty on any other order, so a
  list of orders to deliver tells them apart (where the iVendNext Desk POS screen took the plan's deposit, it is written
  when a till next opens the plan). To count
  each item line once, on the day it sold, add up the lines of the POS Invoices whose mode is not *Order*, *Delivery*
  or *Quotation*, and of the Sales Invoices with `is_consolidated = 0`. An order then counts when it is handed over, as
  it was last changed; one still waiting, or canceled, does not. Those Sales Invoices include the ones made in Desk and
  for a web store's orders: leave out what you already count from there. The two lists, 20 names at a time unless you
  send `limit`:

```text
/api/resource/POS Invoice?filters=[["docstatus","=",1],["transaction_mode","not in",["Order","Delivery","Quotation"]]]
/api/resource/Sales Invoice?filters=[["docstatus","=",1],["is_consolidated","=",0]]
```

## 4. Every refusal, in the product's words

| When | Words |
|---|---|
| Your key has no registration, or more than one | *"This key is not registered for events."* — nothing else is read |
| `limit` is not a whole number from 1 to 500 | *"limit must be a whole number from 1 to 500."* |
| `page` is not one the feed gave out | *"page is not one this feed gave out."* |
| `ids` names no event, or more than 500 | *"ids must name 1 to 500 events."* |
| One id in `done` or `failed` is not yours (another application's, or unknown) | *"One of these events is not yours."* — the whole call is refused; nothing is marked |
| `error` is blank or longer than 1000 characters | *"error must be 1 to 1000 characters."* |

And on the registration itself, for anyone who does not administer the feed:
*"Only the feed's administrator can change this application's user."* ·
*"This user already receives another application's events."* ·
*"Events from an earlier registration of this name are still kept."*

Through the framework's own permission layer (REST, Desk), a key reads and changes only its own
application's events.

## 5. Consent, and when your service is down

No consent text is recorded: nothing leaves the shop unasked. The shop's decision is the registration —
which user, which record types. Deleting the registration, or unticking a record type, stops your feed
visibly (*"not registered"*, or no new events).

**Down:** you pull, so a service that is down simply stops pulling. Your events wait, undone, for as long
as you are away. Events marked done are purged by the engine after 30 days.

## 6. Offline

The till's offline sales reach the feed when the till drains them, with `at` the time they committed. The
feed itself is a server call; it does not exist on the till.

## 7. Money and limits

**No money touch.** An event names a record and what happened to it; the amounts are on the record, read
with your key's own rights.

Limits: 1 to 500 events a call (100 by default) · 1 to 500 ids to `done` · a note of 1 to 1000 characters.

## 8. Worked examples

**An accounting sync.** Every five minutes: call `events` with `limit: 200`; for each `sale.booked` and
`return.booked`, read the POS Invoice and post it to your ledger, keyed on `doc_name` (an event may come
twice: skip an `id` you have handled); call `done` with the ids you posted; for one you could not post, call `failed` with
`"The customer has no tax id in our system yet."`. While `page` is not null, call again with it.

**A loyalty app that follows customers.** Follow Customer and POS Invoice. `customer.created` creates
the member on your side; `sale.booked` adds points after reading the invoice; `sale.cancelled` takes them
back. The `customer.updated`, `customer.on_change`, `pos_invoice.on_update` and `pos_invoice.on_change`
events that arrive beside them are marked done unread. Your own writes back to the Customer record, saved
by your application's user, write no event.

## 9. Telling an AI assistant

> Build a worker for the iVendNext POS event feed, version 1. The contract is `event_feed.v1.schema.json`:
> `events_request` / `events_answer`, `done_request` / `done_answer`, `failed_request` / `failed_answer`;
> the answers arrive inside `{"message": …}`. Pull with `events`, skip an event `id` you have already
> handled (delivery is at least once), make the work for a record idempotent on `doc_type` + `doc_name` +
> `event`, act on the labels you need (one change writes several events — mark the rest done), mark
> handled events with `done`, record a failure
> with `failed`, and follow `page` until it is null. Skip consolidated Sales Invoices if you also follow
> POS Invoice.

## 10. A flow that starts on an event (v16)

On v16 a flow (*Automation Flow*) on the site can start on one of these events, so a sale or a till's
close can make your app's record or send a message with no service of your own. The flow is set up on
the site, in Desk, by the shop's administrator or your consultant, or your app carries it (below). The
names are the feed's own, so a worker and a flow read the same word.

| *Custom Event* (type it exactly) | What it means | When | *Document Type* |
|---|---|---|---|
| `sale.booked` | A sale booked | a POS Invoice that is not a return is submitted: at a till, drained from one that sold offline, in Desk or through the API | POS Invoice |
| `return.booked` | A return booked | a POS Invoice that is a return is submitted (an item returned without its sale is not one: it raises `sale.booked`) | POS Invoice |
| `pos_closing_entry.on_submit` | A till's day closed | a POS Closing Entry is submitted (the day's counted takings booked) | POS Closing Entry |

- **Only a sale.** `sale.booked` starts on every POS Invoice that is not a return, so also on an
  order's or a layaway plan's deposit, an order's delivery, an account payment (total 0) and an
  item returned without its sale; their *Transaction Mode* (`transaction_mode`) is not *Sale*. A flow meant only for a sale matches
  `["transaction_mode", "=", "Sale"]` in its filters.
- **On the flow's form:** *Trigger Type* *Custom Event*; *Custom Event* the name from the first column,
  typed exactly (it is a text box: a name typed wrong never starts the flow, and nothing says so);
  *Document Type* the record in the last column, so the flow reads that record as `doc`; at least one
  row in *Actions*; then tick *Enabled*.
- **After the commit.** The event is raised once the sale or the close is saved, in a job of its own,
  and your flow runs after that. It never slows a sale and can never refuse one: a flow that fails,
  fails on its own run (the *Automation Run* list), and the sale stands.
- **Whose rights.** The form's *Run As* decides: *Automation User* (the default) runs as the user named
  in *Automation User*, Administrator unless you name another; *Triggering User* runs as the user who
  submitted the record (the cashier, or whoever closed the day); *Document Owner* as the record's owner.
  Name a user with only the rights the flow needs.
- **Once a record.** A flow is queued once for a record while its run waits; an offline sale's event
  comes when the till drains it, as in the feed.
- **Start, not wait.** These events start a flow. A *Wait for Event* step cannot wait on them: they
  carry no correlation key.
- **Telling an area manager when a day closes with a difference.** A flow on
  `pos_closing_entry.on_submit`, *Document Type* POS Closing Entry, *Advanced Expression using Python*
  `[r for r in doc.payment_reconciliation if r.difference]`, and a *Send Notification* action to the
  area manager. A day with no difference does not match.
- The flow's payload carries `event_name`, `doc_type` and `doc_name` (`flow_event` in
  `event_feed.v1.schema.json`). Read anything else from the record.
- **In your app's package (v16).** A manifest's `automation_flows` may carry the same flow:
  `"trigger_type": "Custom Event"`, `"custom_event"` one of the three names, and `"document_type"` the
  record in the last column; *Check* refuses any other pairing. Its steps are the ones *Check* takes
  for any packaged flow: make or update one of your app's own records, or tell the record's owner
  and the people it is assigned to. A *Set Field Value* or *Increment Field Value* step never writes
  the sale, the close or another record the till writes (the sale's customer included). It runs as
  your app's own user, never a *Run As* you name. The site asks that user for read on the record
  that started the flow, and for write on it before each step that names no `target` (a *Create
  Document* step included), so the install gives your app's role exactly those rights on POS Invoice
  or POS Closing Entry, and the consent names them. If your app also has an event feed or till
  rights, its service holds those rights through the user's key, as the consent says. Sample:
  `accepted/24_a_flow_on_a_booked_sale.json` in `tests/extension_contracts/samples/package_manifest/`.
- v15 has no flows: on a v15 site nothing is raised, and your app reads the feed (sections 1 to 9).
