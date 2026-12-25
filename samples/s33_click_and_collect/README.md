# S33: Click and collect (`pp_ccb`)

This sample gives each store a Desk workspace for the web orders that the store must pick and hand over. It has no code. A report lists the web orders still to pick. Two fields on the delivery note record the hand-over, and the Delivery Note list shows the till's hand-over time beside them. Filtered on those fields, the same list shows the orders that are waiting for their customer. Nothing leaves the retailer's iVendNext: there is no service and no outside address.

![The workspace: the line saying how to pick and how to find the orders still to collect, over Web orders to pick, Sales orders and Delivery notes](screenshots/01_workspace.png)

**Industries:** every industry

**When to use it:** a retailer sells on the web and their customers collect in store, and you want every store to see the same lists without building a screen.

## Start from it

```bash
ivn new acme_collect --from s33
```

## What to change

What a partner usually changes:

- **The two fields on Delivery Note:** `pp_ccb_handed_over` and `pp_ccb_collected_by` in `custom_fields` in `manifest.json`.
- **The list's columns:** `property_setters` in `manifest.json` (the till's *POS Pickup Handed At* shown, *% Installed* hidden).
- **The pick list:** the report's filters, and the roles that can open it and the workspace (`roles`), in `reports` in `manifest.json`.
- **The workspace:** `workspaces` in `manifest.json`, the report, the two lists and the line that names the waiting filter.
- **The words Desk shows:** `translations` in `manifest.json` (*Click and collect*, *Web orders to pick*).

More: the [recipe](../../recipes/click_and_collect.md).

**Who needs a licence:** a Desk user for each person who uses it. Customers: none.

**The customer sets:** each store's warehouse in the pick list's filter, and the waiting list's filter (Status, Handed over No, POS Pickup Handed At not set, Set Source Warehouse, and Date on or after the day of install), saved once for each store. Start each store's list name with the store (*New York · waiting for collection*). Desk's sidebar cuts a saved list's name at about 17 letters, so lists named *Waiting for collection - New York* all read *Waiting for col…*.

## Run it

```bash
ivn check
ivn try
```

## Versions

### 0.1.3

- The Delivery Note list shows the till's *POS Pickup Handed At* beside *Handed over* (in place of *% Installed*). So an order handed over at the till's *Pickup & delivery* board (*Pickup & curbside* on release 26.12.0) shows as handed over in the app's *Delivery notes* list.
- A saved waiting list keeps *Handed over No* when opened: *Handed over* is no longer in the list's filter bar, whose tick box could not keep *No*.
- A waiting list saved before 0.1.3 never stored *Handed over No*, because the filter bar dropped it when someone saved the list. Open it, set *Handed over* to No again, and save it.
- On a screen 1366 pixels wide or less, Desk's list shows four columns: the till's hand-over time is then on the delivery note's form and in the list's Report view.

### 0.1.2

- The store manager (Retail Manager) and the stock clerk (Stock User) can open the workspace and the report. The report names its roles: these two, Stock Manager, the sales desk's Sales User and Sales Manager (who could read it before), and System Manager. The workspace opens for the roles that the manifest names. The workspace now opens *Web orders to pick* itself; before, its line said to search Desk for it.
- *Handed over* and *Collected by* are now on the delivery note's *Details* tab, under *Is Return*. Before, they were inside the folded *More Info* section.
- Desk shows the workspace and the report as *Click and collect* and *Web orders to pick* through the manifest's `translations` block.

### 0.1.1

- The waiting list's filter also says *POS Pickup Handed At* is not set, so an order handed over at the till leaves it (the till writes that field, not *Handed over*); *shop* is *site* in the description.

### 0.1.0

- First version in the kit: a Desk workspace for click and collect web orders.
