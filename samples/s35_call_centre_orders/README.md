# S35: Call-centre orders by district (`pp_cco`)

This sample is a Desk button that sends a phone order to the right store. A customer phones the call center, and the agent enters the order once, in Desk, and presses **Send to store**. The order then ships from the store that serves the customer's district, and appears on that store's list. The button's service changes the same record: it sets the warehouse of the draft Sales Order and of every line on it.

![The app's card in the App library](screenshots/01_app_library_card.png)

**Industries:** Hospitality, Pharmacy

**When to use it:** you want a press in Desk to decide something about the record from data that iVendNext already has, and write the answer back onto it.

## Start from it

```bash
ivn new acme_district_orders --from s35
```

## What to change

What a partner usually changes:

- **The routing:** `route.py`, which walks the territory up the tree to the first **Serving store** and writes it on the order and every line.
- **The button:** `desk_actions` in `manifest.json` (its label and the roles that see it), on a draft Sales Order's form.
- **The field:** the **Serving store** field on Territory, in `custom_fields` in `manifest.json`.
- **The service's address:** every `host.docker.internal` in `manifest.json` is a test address; put your service's address there.
- **The answers the agent reads:** the sentences in `route.py`.

More: the [recipe](../../recipes/call_centre_orders.md).

**The customer sets:** a **Serving store** (a warehouse of the orders' company, never a group) on each district of their Territory tree. A district left empty takes the store above it. The customer also sets the serving store's **sales tax on the order**. An order made in iVendNext Desk does not take a store's tax rate by itself; the till takes each store's rate from its warehouse. So set the tax in the standard iVendNext way: a Tax Rule for each store's area (the order's shipping state, city or ZIP code) that names that area's sales tax. Otherwise, the total that the agent reads to the caller leaves the tax out.

**The app's role needs:** nothing from the retailer's administrator. The install makes the role *PP CCO Integration* and a user for the app, and gives the role **read on Sales Order**, the record type the feed follows. The manifest's `role_rights` give the rest: write on Sales Order, and read on Territory, Customer (a sales order names its customer), Address (the order's save reads its customer's billing and shipping addresses again, so the app's user reads them too) and Warehouse. Give the role to no one else: it reaches every sales order, customer and address (suppliers' and the company's too, as a Sales User reads them). **Needs POS build `2.1.0.691` or later:** on an earlier site, the install warns that `role_rights` is unknown and skips it. Then **Send to store** says that the app's role is missing a read right. Install the build, then press the button again ([What goes where](../../guide/07_manifests.md#what-goes-where)).

## Run it

```bash
ivn check
ivn try
```

## Versions

### 1.1.2

- *The customer sets* names the sales tax on the order (a Tax Rule for each store's area, by the order's shipping state, city or ZIP code): a phone order made in Desk had none, so the total that the agent read to the caller left the tax out. Words only; the service and the manifest are unchanged.

### 1.1.1

- Manifest 0.2.1. The app's role also reads Address. When the order is saved, it reads its customer's addresses: the addresses on the order, or the customer's default ones. So before, the site refused an order whose customer has an address (*may not read or change this order*). **Send to store** now sends it.
- When the site refuses a right that the app's role does not have, **Send to store** says so and asks for the app's update (App library, **Update**), not a new key. For a refused key, the message stays the same (*Connect again*).

### 1.1.0

- The role's rights move into the manifest (`role_rights`), and the install gives the feed's user its read on Sales Order, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.1

- The button asks for no confirmation.

### 1.0.0

- First version in the kit: a Desk button that routes a phone order to its district's store.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
