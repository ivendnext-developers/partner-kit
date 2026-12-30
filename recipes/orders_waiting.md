# Customer back orders

Tell a store when the item a customer ordered at the iVendNext POS is in stock, so staff can call them. Sample: [S73](../samples/s73_orders_waiting/README.md).

An order taken at the till in Order mode is a Sales Order the till makes, with its deposit; the till order (a POS Invoice in Order mode) names it in `custom_sale_order_reference_number`. Each order line's warehouse is the store that hands it over. Nothing in the till or in iVendNext tells that store when the goods come in, so this app follows the orders from outside and keeps a line of its own for each.

**Who needs a licence** for *Customer back orders*: the app itself needs none. Its people: a Desk user for each person who uses it. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Make a record type of your own, one record per order line followed: the order line's name (unique), the order, the till order, the customer, the item, what is still to hand over, the store that hands it over and the store that took the order. Fetch the customer's name and phone onto it from the customer (`fetch_from`), so your service never reads them.
2. Give the store that took the order `ignore_user_permissions`: a user fenced on the store that hands it over can still open a line taken at another store.
3. Put a workflow on it, with a step for each move your service makes (held by your app's own role) and one for the staff (*Customer told*). Give each service step a condition only your service's save meets: S73 gives *Came in* `doc.checked_move == "Came in"` (and so on for each step) and the line last saved by an installed app's own user (`doc.modified_by` ending `@integration.example` or `@integration.invalid`). A condition is read on the line as it was before the save, so the service writes the mark first, then takes the step in a second write that clears it.
4. Add a field on Warehouse naming the store's person, and a notification on your record type when the workflow state turns *In stock*, to that person (`receiver_by_document_field`). Your service copies the store's person onto each line, as the notification needs the field on the record it fires on.
5. A hosted function on a 15-minute schedule: read the till's orders since the newest line you made, their Sales Orders' lines (one read with the child table's fields), the stock of the items they wait for, and move each open line. Make the first new line alone, then the rest side by side: a site's numbering has no counter before its first record, and two first records at once collide.

## The list

The record type's list, in Desk, holds every line, closed ones included; a Report Builder report filtered on the state (*Open customer orders* in S73), on a workspace of the app's, shows only the lines still open: not *Closed*, and with no *Closed because* (a line that the retailer moved on after *Closed* keeps its reason). Staff open a line and take **Actions** → **Customer told** once they have called.

![A line In stock on a demo site (release 26.12.0): the customer, the phone the till keeps for them, the store that took the order, and the order](../samples/s73_orders_waiting/screenshots/02_line.png)

A user who holds every role, such as the retailer's administrator, holds your app's own role too, so a service step with no condition is offered to them under **Actions**. Taken by hand, *Came in* sends the e-mail with no stock there, and *Close* stops the service following that line for good. The condition in step 3 keeps those steps your service's alone.

## Stock

A store's stock for an item is what is on its shelf and nobody's yet, less what other orders hold there. Start from the stock on hand (Bin `actual_qty`) and take away:

- its till sales not yet merged in a day's close (`consolidated_invoice` and `custom_consolidated_credit_note` not set), never a *Delivery* visit and never an *Order* row, which is the order itself;
- what is paid for and to be collected later (*FulFillment* rows), merged but not yet delivered or returned;
- the parts of sets (*Packed Item*) sold in either way. A part's row does not say how its set was sold, so match it to its line (`parent_detail_docname`).

All three count at the store the goods leave: `target_warehouse` where the row has one (sold at one store, sent from another), else `warehouse`. The till's own figure takes goods sent from another store off the store that sold them.

Take `held_by_tills` from S73's or S35's `service/app.py`: it makes these four reads and is the same in both; `till_rows`, beside its call, looks for the sales not yet merged in the last 14 days alone, where a till counts them however old: at a chain with a long history the read takes seconds longer without it, and can outlast a button's wait. Then take away what other Sales Orders hold there: Bin `reserved_qty` beyond the till order lines you follow that are still to hand over (a web or Desk order). Leave out a line collected since your last pass and one whose order is *On Hold*: they reserve nothing, and counted they would make another order's unit look free. The open lines take what is left oldest order first.

## Change the steps

The steps are the retailer's to change, in Desk, in the workflow's own form (search for **Workflow**, open the one whose **Document Type** is *Customer back order*). Who takes *Customer told* is the **Allowed** role on its row. To add a state of their own, for example *Put aside* before *Customer told* (made by hand in this form on our test bench, and one line taken through it by the staff):

1. Under **Document States**, add a row: the new state, and under **Only Allow Edit For** the staff's role.
2. Under **Transitions**, add a row from *In stock* to it, with an action and the staff's role.
3. On the *Customer told* row, change **State** from *In stock* to the new state.
4. Add a row back, for an item that cannot be found: from the new state to *Waiting*, with an action and the staff's role. Staff correct the store's stock before they take it, or the line reads *In stock* again at the next pass, with another e-mail.
5. Add a row from the new state to *Closed*: copy **Action**, **Allowed** and **Condition** from another *Close* row. Without this row, a line in the new state never closes.
6. Where two apps have a state with the same short name, such as *Closed*, the list cannot tell them apart. Fill **Action** first, then type the state's saved name (*PP WFS Closed*), press **Esc**, then **Tab**: the box takes it. **Esc** in a row that is still empty deletes the row.
7. The e-mail ends with *take Customer told from its Actions*: change that sentence in the two notifications to name the new step.

A line in a state of the retailer's is open: it keeps its units and its place, is never made twice, and only *Close* moves it. A state after *Closed* is fine too: the line stays finished by `closed_why`, which the service writes with *Close*. A step back always goes to *Waiting*, never to an added state. Leave the rows between *Waiting*, *In stock* and *Stock was there* as they are, and never rename or delete a state or an action of the app's. On release 26.12.0 an update that changes the workflow writes over the retailer's steps; from 27.1.0 it keeps them. 0.3.0 does not change the workflow.

**What your service must do, in any app with a workflow:** take a state it does not know as open, unless the record carries your finished mark. S73 reads the lines whose `workflow_state` is not *Closed* and that are either in one of its own open states or have no `closed_why`; the tests are in `samples/s73_orders_waiting/tests/test_retailer_steps.py`.

## Limits

- The app does not hold the units for the customer. A line *In stock* goes back to *Waiting* when the units are gone.
- Orders taken in Desk or on a web store are not followed; the units they hold are not offered.
- A set (a product bundle) has no stock of its own and is not followed.
- A store with no person named gets no e-mail; its lines still show on the list.
- A customer who collects needs a *Store Pickup* delivery plan at the till and an address on their own record: on release 26.12.0 the order is refused for a customer with none, even when the store has an address.

## Make it your own

The prefix is a setting (`WFS_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually adds a message to the customer (the retailer's own notification on the line, after their consent rules), a *Put aside* step, or a second call after a few days.
