# Receive a transfer a store forgot

A shipment between two stores takes two entries: one sends the goods into transit, and one receives them. When the store forgets the second, the goods are on its shelf and in nobody's stock. This recipe receives the shipment after a wait the store chose, and shows how a service books stock with nobody watching: how it stays exact, how it books once, and how it takes back what it got wrong. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s98_auto_receive_transfers/` (*Auto-receive transfers*).

**When to use it.** Stores receive their shipments themselves and sometimes do not. When the customer wants only to be told, a Notification does it by set-up: on *Stock Entry*, *Minutes After* the field *Modified*, for entries with *Add to Transit* ticked and *Per Transferred* under 100. It goes to a role, because the entry does not name the receiving store.

**It needs release 27.1.0,** the first with the call `transfer_to_receipt`. A manifest can't say which release it needs, so S98's record carries one hidden field that links to a record type new in 27.1.0: an earlier release refuses the whole install and keeps nothing.

**Who needs a licence** for *Auto-receive transfers*: the app itself needs none. A Desk user for each person who sets it up or is named on a store; staff who receive on the Handheld need nothing more. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## The settings

Three fields on the store (*Warehouse*), in a section of their own:

- **The hours,** counted from the sending. A store with none is not worked.
- **The first day.** Without it, the day a store is switched on every old shipment still in transit would be past its time at once, the ones that never arrived among them.
- **Who is told.** A receipt nobody hears of is a wrong figure waiting to be found, so a store that names nobody is not worked either.

The form asks for the other two as soon as the hours are filled (`mandatory_depends_on`). That is the form's rule alone: a save over the API passes it, so the service checks all three.

## Which shipments

A shipment is a submitted **Stock Entry**, *Material Transfer*, with *Add to Transit* ticked.

1. **The store is on the stock request,** and nowhere else: each sent line names its request line (`material_request_item`), and that line's `warehouse` is the store. Take the shipment only when every line names the same one.
2. **Its time.** Use the entry's `modified`, the moment it was submitted; a posting date can be typed. For the first day look at both, or an old shipment somebody edits today becomes a new one.
3. **Nobody has begun.** Look for any entry whose `outgoing_stock_entry` is the shipment: submitted, saved or canceled. `per_transferred` rounds, so one unit of a hundred thousand reads as none.
4. **Nobody has counted the goods since.** A **Stock Reconciliation** submitted after the shipment left, for one of its items, may have put the goods in stock at the store already, or taken them out of the transit warehouse. Look at both places. When the count had the goods, a person ends the transit into a warehouse kept for losses and writes them off there: the store's stock is right already.
5. **Nobody has moved them by another way.** A plain *Material Transfer* or *Material Issue* out of the transit warehouse does not name the shipment, so point 3 can't see it. Look for a submitted entry since the sending, with an empty `outgoing_stock_entry`, that took one of these items from there into this store, back to the sender, or out of stock. One that took them to another store was that store's.

Read what somebody began, and what already has a record, before you count the pass's fifty. Shipments nobody will ever finish would otherwise take every turn.

## The entry, and is it exact

Ask for it by `POST`: `/api/method/ivendnext_mpos.api.v1.transfer_to_receipt` with `source_name` ([the call's page](../contracts/pages/transfer_to_receipt.md)). The site answers the entry that Desk's **End Transit** builds, not saved. Build none of it yourself: the store, the quantities, the accounts and the stock dimensions are the site's to fill, and the next release may add one.

Then compare it with what was sent, line by line, by `ste_detail`: the item, `transfer_qty` (the quantity in the stock unit), the transit warehouse, the store. Every sent line once, and no other.

**Batches and serial numbers need a check of their own.** A line that does not say which batch it brings in is filled by the site from everything in the transit warehouse, the oldest first. Another store's shipment of the same item may be waiting there, and its batch would be the one received. So compare the line with the **bundle** of the sent line (`serial_and_batch_bundle`, a *Serial and Batch Bundle* whose `entries` hold the units):

- an item with serial numbers: the line's `serial_no` lists every one of them and no other;
- an item with a batch and no serial numbers: the bundle holds one batch, and the line's `batch_no` is that one;
- or the line has a bundle of its own, with the same units. The site gives it one where *Use Serial / Batch fields* is off in **Stock Settings**.

A batch the sender left empty for iVendNext to pick, one picked in Desk's *Serial and Batch* window, and a line over two batches fail this. Leave the shipment to a person, and say why. iVendNext Handheld writes one line for each batch, with its number on it, so what it sends passes.

**Empty `additional_costs`.** The freight of the sent entry comes back on the answer. It is in the value of the goods already: 5 pieces worth 20 with 10 of freight are 30 on the road, and 40 at the store if you post the freight again.

## Post it, once

- **Make your own record first,** and name it after the shipment (`"autoname": "format:{shipment}"`; with `field:shipment` the form hides that field once the record is saved, and with it the link to the shipment). Two passes at the same moment then cannot both take a shipment: the site refuses the second record.
- **Post the entry with `docstatus` 1,** one call that makes and submits it. Send no posting date, so the site dates it when it books it, and name the store in the header (`to_warehouse`), as the Handheld does.
- **A refusal is a no; silence is not.** HTTP 4xx means nothing was saved. After a time-out the entry may stand, so never send it again: write nothing, and let the next pass look for it by its shipment and its owner.
- **Read back what was booked** and compare it again, the bundles too. Cancel your own entry if it differs.

## Two people at the same moment

The site refuses a receipt of more than was sent, but its check adds up the receipts it can see. When a person's receipt begins before yours is saved and ends after it, both pass. We measured it: two receipts of one shipment, both submitted, wherever the transit warehouse held more of the item for another store.

So look for a second receipt after you post, and again at each pass for a day, whether or not the manager has answered. A person's receipt always stands; cancel yours.

**A count can arrive late too.** A store counts on paper in the evening, the shipment is received automatically at night, and the count is typed in next morning, dated the evening before. The site then adds the receipt on top of a count that had the goods. At each pass for a day, look for a count of these items at the store that was entered after your receipt and is dated before it, and take the receipt back.

**Before you cancel, look whose receipt it is:** made by your app's own user, for the shipment your record names. Nothing else is yours to cancel.

A cancel can be refused, for example when the goods were sold meanwhile. Tell people not to write the goods off by hand while you try again, or they come off twice. Say so on your record, name the entry and give the site's words, keep a mark that the cancel is owed, and try again at each pass. Look again first whether it is still owed: a person may have canceled their own receipt meanwhile, and yours is then the only one left.

Canceling takes *Write* and *Cancel* on *Stock Entry*, and for batch or serial goods *Cancel* on *Serial and Batch Bundle*.

## The record, and who answers

- **A workflow, born in its first state.** A site refuses a new record in any other, so the record is made *Receiving* and moved by the app: *To check*, or *Left to the store*. The messages go out on the change of state, so nobody is told of a shipment that is still being received.
- **The app's steps are its own:** `"condition": "by_the_app"` ([a step only your app takes](approvals.md#a-step-only-your-app-takes)).
- **A mark on every ending,** `finished_as`, so a record that the customer moves on after your last state stays finished.
- **Copy the goods onto the record.** A manager who is held to one store can't open a stock entry whose lines name the transit warehouse.
- **Close what people did themselves.** Once somebody has received a shipment that was left to them, move its record to *Received by hand*. *Left to the store* then lists what still waits for somebody.
- **Let the manager take it back.** A tin that was missing turns up behind the counter an hour later. *All arrived* is there after *Something is missing or wrong* too, and the stock controller is told, who may have corrected the stock already.
- **Tell people by two notifications, not one.** With *Send System Notification* ticked on an e-mail notification, a site with no outgoing e-mail account sends neither.

## Change the steps

The administrator can add a step of the customer's own, such as an area manager's look before a record is closed:

1. In Desk, search for **Workflow** and open *Auto-received transfer*.
2. Under **Document States** add the new state, with **Only Allow Edit For** the role that takes it.
3. Under **Transitions**, in every row of *All arrived* (three), change the next state to the new one. Add a row from the new state to *Checked* with the action *Approve*, and one back to *To check*.
4. Give that role **Read** and **Write** on *Auto-received transfer* in **Role Permissions Manager**, if it has none.
5. For a state after *Checked*, give it the same **Update Field** and **Update Value** as *Checked*.

When a receipt is canceled while its record waits at a step of the customer's own, the app writes what happened on the record and leaves it where it is.

## Limits

- The app can't know whether the goods arrived. It books what was sent; a person checks.
- Each shipment is tried once. What was refused is a person's to receive.
- A second receipt or a late count is looked for during the day after the receipt, no longer.
- A chain that sends its stock entries through an approval workflow: the app's entry is posted submitted, past those steps.
- A shipment is taken within about 15 minutes of its time, fifty a pass.
- **Removing the app** removes its records and the stores' settings. The receipts stay.

## See also

- [Connect your app](connected_app.md): book a stock movement, step 5.
- [Approvals by workflow](approvals.md): when the customer changes the steps.
- [Cycle count planner](cycle_count_planner.md): ask a store to count.
