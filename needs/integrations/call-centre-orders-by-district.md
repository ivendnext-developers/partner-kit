---
id: call-centre-orders-by-district
title: Phone orders sent to the store that serves the customer's district
area: integrations
topic: online-shops-and-orders
asks: Our call centre takes orders by phone; each order should go to the store that serves the customer's district, and a restaurant's to its kitchen; the delivery fee should come from the customer's district
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/call_centre_orders.md
sample: samples/s35_call_centre_orders
request: -
verified: run on a bench 2026-12-24 · the delivery fee by district and its sales tax; read 2026-12-13 · the help site's *What iVendNext offers a restaurant*, the App library's Call-centre orders card and the till's code in the December release, for the install's rights and Send to kitchen (not run on a site); run on a bench 2026-10-21 · the rest
related: kitchen-screen-reads-station-tickets, fee-or-surcharge
---
## What you build
The App library's Call-centre orders answers it as listed. A Serving store on each district of the retailer's Territory tree (an empty district takes the store above it), and *Send to store* on a draft sales order: the app's service walks the order's territory up the tree and writes that store's warehouse on the order and every line. The store sees the order in its own list. From version 1.4.0 of the app, a *Delivery fee rule* on each district (one of Desk's Shipping Rules) puts the district's delivery fee on the order with the same press, and from version 1.5.0 its sales tax. Sample S35 is the same app to copy and change.

For a restaurant, once the order is submitted, Desk shows *Send to kitchen* where the store has a register with Kitchen Printers: each station gets its ticket on its printer, its kitchen screen, or both.

## Limits
- An agent presses the button: an order is not routed on its own when it is saved. Pressed again, the order stays where it is, and its delivery fee is worked out again.
- The territory is the customer's: an order for another district needs its territory changed before the press.
- Drafts only, one order at a time; a submitted order is cancelled and amended to move it.
- The install gives the app's user read and write on every sales order and read on every customer, address, territory and warehouse (POS 2.1.0.691 or later): give its role to no one else. Each press sends the order to the app's service on CitiXsys hosting, which keeps none of it.
- The delivery fee is for orders entered in Desk; at the till the delivery plan carries it. *Tax on the delivery fee* on a district taxes it as the goods; a rate of its own for the fee still needs a tax template.
- A store's own tax or prices can change the total when the warehouse changes; the agent is told.
- A store with a User Permission on its warehouse still sees an order whose Set Source Warehouse is empty.
- No notice to the store: its filtered list is its inbox.
- *Send to kitchen*: a second press sends only what was added; a cancelled order, or a line cut with *Update Items*, sends the station a void ticket. A station whose printer is cabled to one till does not get the order: give it a network printer, or none for a screen only. Not run.

## Tell the customer
Your call centre enters each phone order once, presses one button, and the order ships from the store that serves the customer's district; a restaurant's order goes on to its kitchen with one more.
