# Click and collect in iVendNext Desk

This recipe gives every store two lists of web orders in iVendNext Desk. A store that sells on the web and lets its customers collect in store needs two lists: the web orders it still has to pick, and the orders that wait for their customer. When the customer comes, someone records the hand-over. The recipe builds those lists and that record from a manifest alone: a Report Builder report, a workspace, and two fields on the delivery note. One of the fields filters the Delivery Note list into the waiting list. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who wants the same lists in every store without building a new screen.

**Reference implementation:** `samples/s33_click_and_collect/`.

**When to use it.** Configuration comes first: a retailer could make the same fields with Customize Form and the same reports with Report Builder. A manifest ships the same lists to many retailers, and removes them in one step.

**The four rules, here.** The app calls nothing, and nothing leaves the retailer's iVendNext. The fields record a hand-over; they change no money, no stock and no order.

**Who needs a licence** for *Click and collect*: the app itself needs none. Its people: a Desk user for each person who uses it. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Add the two fields to Delivery Note**, both settable after someone submits the note (`allow_on_submit`), with no default (the checker refuses a default on a record the till's booking writes, Delivery Note included):

   ```json
   "custom_fields": [
     {"dt": "Delivery Note", "fieldname": "pp_ccb_handed_over", "fieldtype": "Check", "label": "Handed over",
      "insert_after": "return_against", "allow_on_submit": 1, "in_list_view": 1, "in_standard_filter": 0},
     {"dt": "Delivery Note", "fieldname": "pp_ccb_collected_by", "fieldtype": "Data", "label": "Collected by",
      "insert_after": "pp_ccb_handed_over", "allow_on_submit": 1}],
   "property_setters": [
     {"doc_type": "Delivery Note", "field_name": "custom_mpos_pickup_handed_at", "property": "in_list_view", "value": 1, "property_type": "Check"},
     {"doc_type": "Delivery Note", "field_name": "per_installed", "property": "in_list_view", "value": 0, "property_type": "Check"}]
   ```

   *Handed over* stays out of the list's filter bar (`in_standard_filter` 0, written so an update clears it): the bar shows a tick box, which cannot keep *No*, so a saved list would lose *Handed over No*. The two property setters show the till's hand-over time in the list (`custom_mpos_pickup_handed_at`, which the till's *Pickup & delivery* board writes, never *Handed over*). On release 26.12.0 that board is called *Pickup & curbside*. It takes the column that *% Installed* gives up.

2. **Add the pick list** (Report Builder only: its filters are data). A web order is an order with a customer's order number (`po_no`), which our WooCommerce connector fills with the web order's number:

   ```json
   "reports": [
     {"name": "PP CCB Web Orders To Pick", "ref_doctype": "Sales Order", "report_type": "Report Builder",
      "columns": ["name", "customer_name", "set_warehouse", "delivery_date", "po_no", "status"],
      "filters": [["docstatus", "=", 1], ["status", "in", ["To Deliver and Bill", "To Deliver"]], ["po_no", "is", "set"]],
      "order_by": "delivery_date asc",
      "roles": ["Retail Manager", "Stock User", "Stock Manager", "Sales User", "Sales Manager", "System Manager"]}]
   ```

   It names the store's warehouse (`set_warehouse`), so each store filters for its warehouse. ⚠ On today's iVendNext it does not apply a manifest report's `columns`: the report opens with the record type's usual list columns, and the store adds the others from the column settings (asked of the product).

   ![The report Web orders to pick on a demo store, one web order to pick](../samples/s33_click_and_collect/screenshots/02_web_orders_to_pick.png)

   ⚠ **Not a report for the waiting list.** A report on Delivery Note filtered on `pp_ccb_handed_over` looks right, but iVendNext refuses it: its install checks a report's columns and filters (and a card's or chart's field) against the record type as it is before the install, so a field the same manifest adds is *not a field* yet. `ivn check` refuses it too (`tools/manifest/site_rules.py`). The waiting list is the Delivery Note list itself, where *Handed over* is a list column (`in_list_view`) and a condition added under *+ Add a Filter*.

3. **Add the workspace**: a header, a line pointing at the report and naming the waiting list's filter, and shortcuts to the report and to the **Sales Order** and **Delivery Note** lists (iVendNext makes a manifest's workspaces after its reports, so a shortcut may open the app's report). The workspace opens for the roles that the manifest names and for the administrator, so the report's `roles` decide who opens it. Name every role that uses the lists. Naming roles replaces the record type's usual readers on the report, so keep the sales desk's roles in it.

   ![The Click and collect workspace on a demo store: its line, the report and the two lists](../samples/s33_click_and_collect/screenshots/01_workspace.png)

4. **Check it:** `python3 tools/check/check.py samples/s33_click_and_collect`, and the sample's tests.

## What the store does

1. Picks a web order the usual way: from its sales order, it makes and submits the delivery note. A WooCommerce web store then tells the customer *Ready to collect* (the connector does that, not this app). The order leaves **Web orders to pick**, and its note shows in the Delivery Note list filtered on **Status** To Bill or Completed, **Is Return** No, **% Returned** less than 100, **Handed over** No, **POS Pickup Handed At** is not set (the till's hand-over writes that field, not *Handed over*), **Customer's Purchase Order No** is set, **Set Source Warehouse** your store's warehouse, and **Date** on or after the install day (each person who hands orders over saves that filter once as *Waiting for collection*, because a saved list filter belongs to one user).

   ![The Delivery Note list's Filter panel with the waiting list's conditions, each added under + Add a Filter](../samples/s33_click_and_collect/screenshots/03_waiting_filter.png)

2. When the customer comes, it opens the note, and on its **Details** tab, under **Is Return**, ticks **Handed over**, writes **Collected by** and saves. The note leaves the list, and its history (*Activity*) records who ticked it and when.

   ![A delivery note's Details tab: Handed over ticked under Is Return, Collected by filled in](../samples/s33_click_and_collect/screenshots/04_handed_over.png)

   ![The note's Activity line naming the change](../samples/s33_click_and_collect/screenshots/05_handed_over_history.png)

## Limits

- The lists are in Desk. The till's pickup board lists till sales only, and a page on the till opens only over a sale, so these lists are not on the till.
- A Desk order typed with a customer's order number shows too, and so does a web order shipped from a store's warehouse (tick **Handed over** when the carrier takes it).
- A web order booked as a sales invoice has no sales order to pick: it appears once its delivery note exists.
- Who and when are the note's history, not fields.
- On today's iVendNext a delivery-note return does not update its original's % Returned (measured on our test bench), so an order returned before it is collected stays on the list: cancel its delivery note instead of returning it.
- **Notes from before the install** carry *Handed over* No, so a store's older web deliveries would wait too: add **Date** on or after the day you install to the saved filter.
- **A return or an amended note copies** *Handed over* and *Collected by* from its original (a manifest cannot mark them not-to-copy); the waiting filter leaves returns out, and staff can clear an amended note's fields manually.
- Removing the app removes the two fields and their values (its export keeps a copy, in a private file); the delivery notes stay.

## Technical notes

Proven on our test bench on 2026-10-18: see the sample's README, *The bench*.
