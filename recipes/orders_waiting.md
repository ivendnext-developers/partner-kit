# Customer orders waiting for stock

Tell a store when the item a customer ordered at the iVendNext POS is in stock, so staff can call them. Sample: [S73](../samples/s73_orders_waiting/README.md).

An order taken at the till in Order mode is a Sales Order the till makes, with its deposit; the till order (a POS Invoice in Order mode) names it in `custom_sale_order_reference_number`. Each order line's warehouse is the store that hands it over. Nothing in the till or in iVendNext tells that store when the goods come in, so this app follows the orders from outside and keeps a line of its own for each.

**Who needs a licence** for *Customer orders waiting for stock*: the app itself needs none. Its people: a Desk user for each person who uses it. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Make a record type of your own, one record per order line followed: the order line's name (unique), the order, the till order, the customer, the item, what is still to hand over, the store that hands it over and the store that took the order. Fetch the customer's name and phone onto it from the customer (`fetch_from`), so your service never reads them.
2. Give the store that took the order `ignore_user_permissions`: a user fenced on the store that hands it over can still open a line taken at another store.
3. Put a workflow on it, with a step for each move your service makes (held by your app's own role) and one for the staff (*Customer told*). Give each service step a condition only your service's save meets: S73 gives *Came in* `doc.checked_move == "Came in"` (and so on for each step) and the line last saved by an installed app's own user (`doc.modified_by` ending `@integration.example` or `@integration.invalid`). A condition is read on the line as it was before the save, so the service writes the mark first, then takes the step in a second write that clears it.
4. Add a field on Warehouse naming the store's person, and a notification on your record type when the workflow state turns *In stock*, to that person (`receiver_by_document_field`). Your service copies the store's person onto each line, as the notification needs the field on the record it fires on.
5. A hosted function on a 15-minute schedule: read the till's orders since the newest line you made, their Sales Orders' lines (one read with the child table's fields), the stock of the items they wait for, and move each open line. Make the first new line alone, then the rest side by side: a site's numbering has no counter before its first record, and two first records at once collide.

## The list

The record type's list, in Desk, holds every line, closed ones included; a Report Builder report filtered on the state (*Open customer orders* in S73), on a workspace of the app's, shows only the lines still open. Staff open a line and take **Actions** → **Customer told** once they have called.

![A line In stock on a demo site (release 26.12.0): the customer, the phone the till keeps for them, the order and the store](../samples/s73_orders_waiting/screenshots/02_line.png)

A user who holds every role, such as the retailer's administrator, holds your app's own role too, so a service step with no condition is offered to them under **Actions**. Taken by hand, *Came in* sends the e-mail with no stock there, and *Close* stops the service following that line for good. The condition in step 3 keeps those steps your service's alone.

## Stock

A store's stock for an item is what its tills may still sell, less what other orders hold there. Start from the stock on hand (Bin `actual_qty`) and take away, as iVendNext does for a till:

- its till sales not yet merged in a day's close (`consolidated_invoice` and `custom_consolidated_credit_note` not set), never a *Delivery* visit and never an *Order* row, which is the order itself;
- its sales for later delivery (*FulFillment* rows) merged but not yet delivered or returned;
- the parts of sets sold, not yet merged (*Packed Item*).

Read each grouped by item and store in one call (`group_by`). Then take away what other Sales Orders hold there: Bin `reserved_qty` beyond the open till order lines you follow (a web or Desk order). The open lines take what is left oldest order first.

## Limits

- The app does not hold the units for the customer. A line *In stock* not yet told goes back to *Waiting* when the units are gone.
- Orders taken in Desk or on a web store are not followed; the units they hold are not offered.
- A set (a product bundle) has no stock of its own and is not followed.
- A store with no person named gets no e-mail; its lines still show on the list.
- A customer who collects needs a *Store Pickup* delivery plan at the till and an address on their own record: on release 26.12.0 the order is refused for a customer with none, even when the store has an address.

## Make it your own

The prefix is a setting (`WFS_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually adds a message to the customer (the retailer's own notification on the line, after their consent rules), a *Put aside* step, or a second call after a few days.
