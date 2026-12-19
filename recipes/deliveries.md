# Store deliveries with proof at the door

Put each driver's stops on their phone and keep proof of every delivery: who took the goods, a signature or a photo, and what came back. Sample: [S76](../samples/s76_deliveries/README.md).

iVendNext plans a delivery run on its own *Delivery Trip*: a vehicle, a driver and the day's delivery notes as stops, in order. Nothing in it takes a signature at the door or records what came back. This app adds a page for the driver, opened on their own phone at `/delivery`, and a proof record for each stop.

**Who needs a licence** for *Store deliveries*: the app itself needs none. Its people: a Limited user for a driver with no Desk, till or handheld login (from release 27.1.0; before it, a Desk user); a Desk user for the planner and the manager. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Make a *Proof* record type: the stop (unique, so each stop has one proof), the trip, the delivery note, the customer, the store (the note's warehouse, so a planner's User Permission on a store limits what they see), the driver, the outcome, who took the goods, why, the signature and the photo (*Attach Image*), and a child table of the lines that came back. Give only the planner's role a read on it; the driver records through the page.
2. Give it a workflow: *Recorded* first, then *Delivered* or *To book back* (your app's role), then *Booked back* (the planner, once the return is booked from the delivery note).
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
- The steps your app's role takes carry no condition here, so a user who holds every role is offered them under **Actions**; give each a condition only your service's write meets if that matters to the customer.
- A planner kept to one store needs a User Permission on it with **Applicable For** your proof record type; on every document type it also bars them from the company record and the returns they book.

## Make it your own

The prefix is a setting (`DLV_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually adds delivery slots booked at the sale, a message to the customer when the van leaves, or a credit note drafted from a refusal.
