# Customer deliveries: a slot at the till, proof at the door

Book each delivery into a window your vans can still take, while the customer waits at the till. Then put each driver's stops on their phone and keep proof of every delivery: who took the goods, a signature or a photo, and what came back. Sample: [S76](../samples/s76_deliveries/README.md).

iVendNext plans a delivery at the sale (a plan, a day and an address, under **Order & delivery**) and a run on its own *Delivery Trip*: a vehicle, a driver and the day's delivery notes as stops, in order. Nothing in it counts how many deliveries a day still takes, takes a signature at the door or records what came back. This app adds a page on a till key, a page for the driver, opened on their own phone at `/delivery`, and a record for each slot and each proof.

**Who needs a licence** for *Customer deliveries*: the app itself needs none. Its people: a Limited user for a driver with no Desk, till or handheld login (from release 27.1.0; before it, a Desk user); a Desk user for the planner and the manager. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## A slot booked at the till

1. Make a *Window* record type (the store, its words, a number for each weekday, until when it can be booked), a *Day* for the days that differ, and a *Slot*: day, window, store, state, the till sale (a link), and the customer's name, phone and town with `fetch_from` the till sale, so the site fills them and your service never receives them.
2. Add a page on a till key (`point` `page`, `page_placement` *Till key*, `page_send_sale` on, `page_returns_message` and `page_returns_sale_attributes` on) and a sale detail. The [signed context](../contracts/pages/partner_page.md) carries the store and the sale's reference; check its signature at every call. On release 26.12.0 the receipt prints a sale detail's stored name, so give it plain words, with no prefix. (From release 27.1.0 it prints your word for it, or the name without your prefix.)
3. On a tap, **write the slot first, then count** the slots of that window and day with a lower number. At the limit, free yours and say so. The site hands out the numbers one at a time, each held until its record is saved, so a later number always sees the earlier ones: no lock.
4. Answer the till from your server (`page.submit`, signed with the page's secret) with a message and the sale detail, then post `ivendnext:done` to the parent. If the till does not take the answer, free the slot.
5. Tie the slots to their sales in a pass, not at the payment: a check before payment would hold up every carry-out sale. Read the sales changed lately that carry a *Home Delivery* plan or your detail, and match by the number in the detail, then by the sale, then by the order it replaced (`custom_pos_recall_reference`). `modified` has no index on POS Invoice: bound that read by `posting_date` too.
6. **What is not a delivery:** a line to collect, a line returned, a layaway (the till puts the store's delivery plan on it; only *Retail Layaway Plan* `order_invoice` tells it apart at once and on every release: the order's own `custom_mpos_layaway_plan`, from release 27.1.0, can be filled later, and stays empty for a plan that ended before the site moved), a courier's plan, and another store's goods. An order's line has no mark of its return: compare the quantities on its returns.
7. Set the sale with `bulk_update`, which answers only what failed. A `PUT` answers with the whole record, the customer's phone included.

## The driver's page and the proofs

1. Make a *Proof* record type: the stop (unique, so each stop has one proof), the trip, the delivery note, the customer, the store (the note's warehouse, so a planner's User Permission on a store limits what they see), the driver, the outcome, who took the goods, why, the signature and the photo (*Attach Image*), and a child table of the lines that came back. Give only the planner's role a read on it; the driver records through the page.
2. Give it a workflow: *Recorded* first, then *Delivered* or *To book back* (your app's role), then *Booked back* (the planner, once the return is booked from the delivery note). Give your app's own steps a condition only your service's write meets (a hidden mark, and the record last saved by your app's user), or whoever holds every role is offered them. The retailer may add steps: refuse a correction, before you write any of it, at a state your app does not move itself, and let the report go by the outcome and a hidden finished mark.
3. Add the driver's page (an `extension_subscriptions` entry with `point` `page`, `page_placement` *Desk page*, `page_roles` the driver's role, `page_route` `/delivery` and `page_send_user` on). The driver is a [Limited user](partner_page.md#who-may-open-your-page): they sign in on their phone, land on `/delivery` and never open the Desk. iVendNext signs the page's context with the page's own secret and puts the signed-in user in it; your service checks the signature and its expiry, then hands the page a session of its own for the day.
4. Find the driver from the signed-in user: the *Driver* whose **User** is that login. List their own submitted *Delivery Trip* records leaving on the site's own date (its time zone), with the stops' fields read in the same call (`` `tabDelivery Stop`.customer_address ``) and the delivery notes' lines.
5. On each save, check the stop is on one of that driver's trips today, then make or update the stop's proof, attach the signature (a PNG) and the photo (a JPEG) as private files, and take the workflow step.
6. Show the proofs under Delivery Note and Delivery Trip with `links` (*Connections*), and list the ones to book back in a report.

## At the door

The driver taps a stop, then **Delivered**, **Refused in part** or **Not delivered**. Delivered and Refused in part need the name of the person who took the goods and a signature or a photo; Refused in part also needs how many of each line came back; both refusals need a reason. With no signal, the page keeps the proof on the phone; it goes when the signal is back, or with **Send again**. Tapping the address opens the phone's own maps app.

![The driver's page on a demo site (release 26.12.0): two stops in the van's order](../samples/s76_deliveries/screenshots/01_list.png)

## Limits

- The app moves no stock: the store books the return from the delivery note.
- The page lists only today's trips; plan tomorrow's run tomorrow, or open it after midnight.
- A photo is shrunk on the phone to send in one call.
- A window counts deliveries, not their size or distance. A window's words can name a side of town (*North side, 09:00 to 13:00*).
- The till's key needs a connection, and the phone till places no app keys.
- A planner kept to one store needs a User Permission on it with **Applicable For** your proof record type; on every document type it also bars them from the company record and the returns they book.

## Make it your own

The prefix is a setting (`DLV_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually adds a message to the customer when the van leaves, places counted by weight or volume, or a credit note drafted from a refusal.
