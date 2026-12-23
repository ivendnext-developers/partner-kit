# 12. Handheld and our other apps

**For:** a builder whose customer uses Handheld for receiving, transfers and counts, and wants an outside app to react to what Handheld books, or a page of their app opened on the Handheld.
**Reference implementation:** the event-feed loop ([`../tools/feed_client/`](../tools/feed_client/); [the event feed recipe](../recipes/event_feed.md)) and the system-sync sample of chapter 10 ([`../samples/s7_system_sync/`](../samples/s7_system_sync/)), which reads the feed the same way. Neither one handles Handheld's documents yet: you add a handler for the labels below.

## The short answer

- **Handheld has one extension point: an app page under Apps.** A partner page placed *Handheld page* is listed under **Apps** on the Handheld's home, for the people its roles allow, and opens framed, with the store the person chose there, and their user id when *Send the signed-in user's id* is ticked (the [partner page recipe](../recipes/partner_page.md)). No Desk login is needed. It comes with iVendNext release 27.1.0; before it, Handheld lists no app pages. In your manifest, place the page on the Handheld with `"page_placement": "Handheld page"` and, to know who is answering, `"page_send_user": 1`; the signed context then carries `store` (the store chosen on the Handheld) and `user`. A page placed on the Handheld is its own subscription: a page that opens in Desk too is a second subscription, at an address of its own (one connection point per address); your service may serve the same page at both. Nothing else: you cannot install code into Handheld, it calls no key of yours, and no screen of yours changes a Handheld screen. Handheld does not print labels. It adds them to the back office's print list (an *Item Label Printing* draft), and a desktop utility prints that list. Handheld does not use the till's label layout. The till's scan reads the scan source (chapter 9); Handheld's scan does not.
- **Handheld books standard documents.** Each thing Handheld books is a normal stock document in the retailer's iVendNext. A count posts a Stock Reconciliation, and receiving and transfers post the matching standard stock documents. So an outside app reads and reacts to them as it reads anything else in the retailer's iVendNext: over the record API and the [event feed](../recipes/event_feed.md).
- **Handheld posts only while it is online.** If the connection drops, the lines already scanned stay on the device, even through sign-out. When the connection comes back, the user reviews and posts each piece from *Docs*, *Held work*. Nothing posts by itself. A count that waits on the device can expire, and then the user counts again.

## When to use it

Use it when a customer says "when the warehouse receives goods, our system must know", "when a count is posted, our ERP must update" or "when stock moves between stores, tell us". Your service meets the need by following iVendNext's feed. Nothing in Handheld changes.

If the need is a job of its own that a store colleague does on the Handheld (a checklist, a form, a look-up of your system), place your page on the Handheld: [S66 Store checklists](../samples/s66_store_tasks/) does it for the store's daily checklists. If the need is to change what a Handheld screen does or shows, that is product work on Handheld, and there is no door for it (below). Say so in the request form (chapter 9). Name the compositions you tried and why each falls short.

## Steps: react to what Handheld books

1. **Register your application** on the event feed, in your manifest (`registered_applications`). Name the record types you follow: the stock documents you care about ([the event feed recipe](../recipes/event_feed.md)). For receiving, transfers and counts, these are Purchase Receipt, Stock Entry and Stock Reconciliation.
2. **Pull the feed with the reference client** ([the event feed recipe](../recipes/event_feed.md), step 6). Each change arrives as events that name the record and what happened to it:

   | The retailer's document | Event label |
   |---|---|
   | Purchase Receipt submitted | `goods.received` |
   | Stock Entry submitted | `stock.moved` |
   | Stock Reconciliation submitted | `stock.counted` |

   A document type with no row in the label table arrives as its type in lower case, then the raw event (a Delivery Note submitted is `delivery_note.on_submit`).

   ⚠ **Read the document, then act.** Do not act on the label alone. A return to a supplier is also a Purchase Receipt (marked as a return), and it arrives as `goods.received`. A handler that adds stock on `goods.received` would book the return as stock coming in, so check `is_return`. A receipt with no order, an issue and a transfer are all Stock Entries (`stock.moved`): read the entry's type. The kit has not yet seen Handheld book a document. We took the document that each Handheld screen books from Handheld's design, not from a test.
3. **Read the document over the API** when you need its lines. An event carries no content, and your app reads the document with the rights of its key.
4. **Act once.** An event can arrive twice, and one change arrives as several events. Act on the label you need, and mark the rest done. Key your write on the document's name, so a second delivery changes nothing.
5. **Counts have no approval in Handheld.** Handheld's count has blind counting, serial and batch capture, a variance review and a head-office worklist, and then it posts. Handheld has **no in-app approval step**. If the customer needs a manager to approve a count, put that rule in your service or in a workflow in the retailer's iVendNext (chapter 4), before or after the count. It is not a button in Handheld.

## What is refused, and why

- **Your code or a key inside Handheld.** Handheld has no app key and runs no code of yours. Its one extension point is your own page, framed under **Apps**; everything else you do from outside, through iVendNext.
- **Writing stock as a quantity.** Book a movement that iVendNext books, and never set a quantity (chapter 10).
- **An approval step inside Handheld.** A count has none, and a partner cannot add one. The approval stays outside Handheld (step 5).

## When your service is down, and when the till is offline

- **Your service is down:** your events wait in your queue, and you catch up when your service is back. Handheld does not notice: it books to iVendNext either way.
- **Handheld is offline:** it does not post. What the user scanned waits on the device until they post it from *Held work*. Only then does it reach the retailer's iVendNext and your feed.
- **The till is offline:** this does not affect Handheld. A till's sales arrive when the till syncs.

## Technical notes

### What the kit has proven

- **The feed itself.** The kit collected real events from the test site exactly once, and none from another application. On the engine transport, this is true only because the client filters to the rows of its application.

### What it has not

- **No kit test booked a Handheld document.** Handheld is not installed on our test site. We read which standard document each Handheld screen books from Handheld's count code and scoping; we did not run it.
- **A stock-document sample.** The system-sync sample handles sales and returns only. You write the stock-document handler.
- **Posting after a reconnect.** We read how Handheld posts the work in *Held work* after a connection returns from Handheld's code. We did not run it in a kit test.

### Sources

- **Sources.** The event labels come from the label table on the event feed page of the extension-point library (POS app, 2026-10-07). Handheld has no app key and registers no extension hook: we read this from its code, at the stamped commit in our capability map. Its app pages are the POS app's partner pages placed *Handheld page*: that app lists them and signs their context, and Handheld frames them (Handheld, 2026-12-16). Two more facts come from the same map and from Handheld's count code: the first release works online only, and the count's behavior (a single pass with a variance review, a blind count, serial and batch capture, a head-office worklist, a posted Stock Reconciliation, and no in-app approval step).
- **Why the feed's grant matters.** To follow Purchase Receipt, Stock Entry and Stock Reconciliation, your app needs read on those whole record types. On the engine feed, a document your app cannot read is labeled `….deleted` ([the event feed recipe](../recipes/event_feed.md)).

## See also

[Outside apps and the event feed](../recipes/event_feed.md) · [A partner page](../recipes/partner_page.md) · [9. The extension points](09_points_and_requests.md) · [10. Integrations](10_integrations.md) · [16. Possible, not possible, limits](16_possible_not_possible.md)
