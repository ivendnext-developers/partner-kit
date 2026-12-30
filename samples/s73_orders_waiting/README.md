# S73: Customer back orders (`pp_wfs`)

This app tells a store when an item a customer ordered at the iVendNext POS is in stock, so staff can call them. The cashier takes the order at the till as today, in Order mode with its deposit; nothing changes at the counter. When the goods come in, by a receipt, a transfer or a count, the store's person gets an e-mail naming the customer and the item, and the line shows on one Desk list until the customer collects.

Every quarter of an hour the app's service follows the orders taken at the till and keeps one **Customer back order** per undelivered line, at the store that hands it over (with an order filled by another store, that store). The lines move by a workflow, and its steps are the retailer's to change:

| State | When |
|---|---|
| **Waiting** | the store does not have the units for it yet |
| **In stock** | the units have come in since: the store's person is e-mailed (and again if the line went back to *Waiting* and comes in again) |
| **Customer told** | staff have called the customer: their own step, from the line's **Actions** |
| **Stock was there** | the store had the units when the order was first seen: nobody is told (the customer knew) |
| **Closed** | the order line was delivered, cancelled or its order closed (*Closed because* says which) |

Only the service moves a line between *Waiting*, *In stock*, *Stock was there* and *Closed*. Staff take one step, *Customer told*. The workspace **Customer back orders** opens **Open customer orders**, every line not yet closed, oldest order first.

![Open customer orders on a demo site (release 26.12.0, 0.3.0): one travel speaker is In stock for the customer who ordered first, and the second customer's line still reads Waiting](screenshots/01_list.png)

![A line In stock: the customer, the phone the till keeps for them, the store that took the order, the order, and the Actions button](screenshots/02_line.png)

Older orders take the units first. A line *In stock* goes back to *Waiting* if the units are sold before the call, and is announced again when they come in. Stock is the store's stock on hand less its till sales of the last 14 days not yet booked in a day's close, and less what customers paid for and have not collected or been sent yet, whichever store sold it (a set's parts among them), less what other orders, from the web or Desk, hold there. The line shows the customer's name and the phone the till keeps (else their mobile): the retailer's site fetches them, and the service never reads them.

**Industries:** Electronics and phones, Fashion and footwear

**When to use it:** a store takes orders for items it does not have (a phone not launched yet, a size out across the chain, an appliance ordered in) and wants to call the customer the day the goods arrive, before they go back on the shelf.

## Start from it

```bash
ivn new acme_orders --from s73
```

## What to change

What a partner usually changes:

- **The rules:** `wfs.py`: which lines are followed (`new_lines`), when a line closes (`closing`), the stock a store has (`available`) and the order the units go in (`covered`).
- **Who is told, and how:** the notification in `manifest.json` (an e-mail to each store's *Customer orders: tell*). A message to the customer is the retailer's own notification on the line, after their consent rules.
- **The steps:** the workflow in `manifest.json`; a partner adds a *Put aside* state or a second call. The retailer can do the same on their own site: [Change the steps](../../recipes/orders_waiting.md#change-the-steps).
- **The names:** the record type in `manifest.json`; `WFS_PREFIX` names it for the service.

More: the [recipe](../../recipes/orders_waiting.md).

**Who needs a licence:** a Desk user for each person who uses it. Customers: none.

**The customer sets, in this order:**

1. On each store's warehouse, **Customer orders: tell**: the person who calls customers (usually the store manager), a Desk user. Blank: nobody is e-mailed, and the list still shows the line; a person named later gets an e-mail for each line already *In stock*. Set it as a user who may change a warehouse (on most sites **Item Manager**): a System Manager alone gets *Page warehouse not found*.

   ![A store's warehouse with Customer orders: tell set](screenshots/03_tell.png)

2. The role **Staff** (*PP WFS Staff*) for the people who read the list and take *Customer told*. A user permission on their own store shows them only their store's lines.
3. For orders a customer collects: a **Fulfillment Plan** whose **Delivery Mode** is *Store Pickup* (the cashier picks it under **Change plan** on the order screen), and an address on the customer's record: on release 26.12.0 the till books the order with the customer's own address and refuses one for a customer with none (*Billing Address does not belong to …*), so the cashier adds the customer's address first. The e-mail goes out through the site's outgoing e-mail account; with none, it waits in the Email Queue.
4. Open the workspace **Customer back orders**, then **Open customer orders** (or **Every line** there, closed ones included: the record type *PP WFS Waiting Line*, named **Customer back order**). The first pass runs within 15 minutes of install and follows every order still open from the last 90 days: one that has its stock already reads *Stock was there*, and nobody is e-mailed for it. On that first day, check the *Stock was there* lines once: some customers' goods may have come in since they ordered, and they are still to be called.

What the app's role may do, and no more:

- on the record type the app adds, read, write and create the lines (`permissions` in `manifest.json`), and move them through the workflow's service steps (*Came in*, *Had stock*, *Gone again*, *Close*). Each step needs the mark the service writes just before it (*Checked move*, hidden) and the line last saved by the app's own user, so no person, the Administrator included, is offered them under **Actions**;
- from `role_rights`, read POS Invoice (the till's orders and its sales not yet booked), Sales Order (their lines), Item, Bin (stock on hand and what orders hold) and Warehouse (each store's person to tell).

It changes no order, no stock and no money, and reads no phone number or amount: the line's customer name and phone are fetched by the retailer's site. *PP WFS Staff* reads the lines, takes *Customer told*, and may pick a store, an item or a customer in the list's filters.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s73_orders_waiting/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s73_orders_waiting/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- At the till, take an order for an item the store has none of, with its deposit.
- Within a quarter of an hour the line reads *Waiting*.
- Receive the item at the store (a receipt, or a transfer from another store). Within a quarter of an hour the line reads *In stock*, and the store's person has an e-mail with the customer's phone.
- Call the customer, open the line and press **Actions** → **Customer told**.
- Hand the order over at the till: the next pass closes the line, *Delivered*.

## What it does not do

- It does not hold the units for the customer: the e-mail says to put the item aside when calling. A walk-in may buy them first; the line then goes back to *Waiting*.
- Orders taken in iVendNext Desk or on a web store are not followed. The units they hold are not offered to till orders.
- An order closed and then re-opened is not followed again.
- A set (a product bundle) and a service item are not followed: a set has no stock of its own.
- It does not message the customer. The retailer's own notification on the line can, after their consent rules.
- The store's person needs a Desk login to open the line from the e-mail.
- Goods that arrive between the order and the app's first look at it, within a quarter of an hour, read *Stock was there*, and nobody is told.
- A line is told when it comes in stock, not on a date: an order for a later day is announced when its stock arrives.

## Make it your own

The app's prefix is a setting (`WFS_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. The service makes each line from the order again, so a copy moves no records: its first pass follows every order still open from the last 90 days.

## Versions

### 0.3.2

- **A unit that another store sold and this one sends is no longer called in stock for a waiting order.** A till can sell goods here and send them from another store (a delivery plan that names the store). They stand on that store's shelf until its till hands them over. The app took them off the store that sold them: an order there waited though its unit was in, and at the store that sends them a customer could be called for a unit that was already sold. The next pass puts both right: a line *In stock* whose unit is another customer's goes back to *Waiting*.
- **On the first day, look at the line before you call from an older e-mail.** A store can also get an *In stock* e-mail that day with nothing received: the unit was there all along. A line already *Customer told* stays as it is: check that its unit is there.
- The till's own stock figure still takes such goods off the store that sold them, so the two differ until they are handed over.
- The service alone: the manifest is unchanged. In a copy, take `service/app.py` again.

### 0.3.1

- **A pass takes less time at a chain with a long history.** Units that the tills sold and that are not booked yet were looked for in every sale ever rung; now in the last 14 days alone. Goods paid for and not collected count however old.
- A sale that is still not booked after 14 days, because its day was never closed or the close failed, no longer comes off the store's free stock, though the till still counts it. Close such a day before you put this version in: a line that waits for those units turns *In stock*, and the store is e-mailed though nothing came in.
- The service alone: the manifest is unchanged. In a copy, take `service/app.py` again.

### 0.3.0

- **An order is no longer called ready with another customer's goods.** Two causes, both since 0.1.0, both an e-mail to the store about units that are not free:
  - the parts of a set that is paid for and to be collected read as free stock once its sale was booked. The service now reads what the tills hold with S35's `held_by_tills`, word for word;
  - a unit that a web or Desk order held read as free in the pass after a till order for the same item was collected, and for as long as one was *On Hold* (iVendNext reserves nothing for it). Only the lines still to hand over count now (`wfs.standing`), and a line whose order is on hold stays where it is until the hold is lifted.
- **A step the retailer adds to the workflow.** A line in a state that the app does not know fell out of its sight: it never closed, and the site refused a second line for it at every pass. It is now open, with its units and its place, until the app closes it; a closed line moved on to a state after *Closed* stays finished, and **Open customer orders** leaves it out. How to add a step: the [recipe](../../recipes/orders_waiting.md#change-the-steps).
- **A chain with many stores.** One read named every store with a waiting line, and a site refuses an address over 4,094 bytes: with lines at some 70 stores or more, no line moved. Names are now cut by their length, and a long list of stores is not named at all.
- The app is now called *Customer back orders*, its record type *Customer back order* and its role *Staff*. The workflow did not change, so an update keeps the retailer's own steps. No new right.
- All but the names and the list's filter are in the service: deploy it, and a site on an earlier version is right too.

### 0.2.0

- *Came in*, *Had stock*, *Gone again* and *Close* are the service's alone. The Administrator holds every role, so 0.1.0 offered them under **Actions** on every open line: a hand *Close* stopped the app following an open order for good, with no reason, and a hand *Came in* e-mailed the store about stock that was not there. Each step now needs the service's mark and its own save; the service moves a line in two writes (the mark, then the step), and clears a mark a lost answer left behind.
- The first pass makes its first new line alone, then the rest side by side: two first lines at once on a new site collided, and one came a pass late.
- The e-mail writes the quantity and the date as the site shows them and the store by its own name (*2 Nos*, the site's date format, *Houston*); an order another store took says so, without that store's record name.
- The line hides the order line's row id; the list leaves out the item code (the item's name is the first column); a report, **Open customer orders**, on the workspace **Customer back orders**, lists the lines not yet closed.
- Deploy the 0.2.0 service before a site takes the new manifest: the new conditions refuse the 0.1.0 service's one-write move (a line waits where it is until the new service's pass). The 0.2.0 service moves lines on a site still on 0.1.0 in one write, as before.
- An update brings the conditions with the workflow. On release 26.12.0 it writes the workflow again, so a change made in the Workflow Builder is replaced; from 27.1.0 a workflow you changed is left as it is and **What changes** names the steps: give each service step the condition the recipe shows. An update adds the new fields last and keeps the form's order; the hidden row id and the list's columns reach existing sites too.

### 0.1.0

- First version in the kit: one waiting line per undelivered line of an order taken at the till, kept by a 15-minute pass; *Waiting*, *In stock* (one e-mail to the store's person), *Customer told* (the staff's step), *Stock was there* and *Closed*, in a workflow; the store's stock less its till sales not yet booked, oldest order first.
