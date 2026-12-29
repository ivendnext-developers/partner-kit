# S16: A Desk action that assigns a pick route (`pp_pck`)

A Desk action is a button in iVendNext Desk that sends a record to your service. Your service does the work and sends an answer back. In this sample, a stock user presses **Warehouse → Assign pick route** on a submitted Sales Order and chooses a colleague and a priority. Your service then creates a pick task with what is left to deliver, which opens and is listed under the order; the colleague gets a bell in Desk. From the order list, the same button runs on up to 20 orders at once, with one task for each order. The Sales Order does not change.

![The Warehouse menu on a submitted Sales Order, with Assign pick route](screenshots/01_warehouse_menu.png)

**Industries:** Distribution and warehousing

**When to use it:** you want a button on a Desk record that sends the record to your service and shows the answer.

**Who needs a licence:** a Desk user for each person who uses it.

## Start from it

```bash
ivn new acme_pick --from s16
```

## What to change

What a partner usually changes:

- the service's address: `allowed_urls` and the `endpoint_url` of the *route* subscription in `manifest.json` both name the sample's test address (`host.docker.internal`); write the address of your service, with a certificate that the customer's server trusts;
- who sees the button: `roles` on the Desk action (*Stock User*, *Stock Manager*);
- the dialog's fields, `Picker` and `Priority`, and the record type of the task, `PP PCK Pick Task`;
- what is sent: `send_fields` includes `customer`; drop it if the service does not need it;
- how the lines are ordered: `route.py` sorts by warehouse, then item; sort by bin instead if you have bin data (see [S2](../s2_bins/README.md));
- `timeout_seconds` on the subscription (5 here, at most 10).

More: the [recipe](../../recipes/desk_action.md).

## Run it

```bash
ivn check
ivn try
```

## Versions

### 1.1.0

- **The task lists what is left to deliver.** A press on a part-delivered order listed the whole quantity ordered, so the same goods could be picked twice. A line is now for its quantity less what was delivered, a line delivered whole is left out, and so is a line that the supplier sends straight to the customer. An order with nothing left makes no task, and the message says so. The button sends two more fields (`delivered_qty`, `delivered_by_supplier`), so a retailer who updates agrees to it again. Manifest 0.3.0. A site on an earlier manifest sends neither and gets the whole order, as before.
- A press on an order that still has an open task says so and names the task.
- The task list shows **Status**, and the picker gets a bell in Desk.

### 1.0.3

- Desk shows plain names (Pick task, Pick task line) through the manifest's `translations` block, so a search for *pick task* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.3.

### 1.0.2

- Each line of the pick task shows the item's name and the order line's unit (*2 Case*), as well as the item code; the button sends the service both (`item_name`, `uom` in `send_fields`). The answer no longer names the picker by e-mail: it says how many lines across how many warehouses.

### 1.0.1

- A second press with the same key finds the task from the first press, where before it was refused. The button no longer asks for a confirmation.

### 1.0.0

- First version in the kit: a Desk action that assigns a pick route, serving many retailers as a function.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
