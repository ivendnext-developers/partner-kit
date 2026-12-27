---
id: wine-club-shipments-and-allocations
title: A wine club's releases, members' allocations and shipments
area: customers
topic: loyalty-and-wallets
asks: Club members each get their allocation of a release, the orders are made and shipped to them at the club price, and nobody is sent twice
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/desk_action.md
sample: samples/s61_consignment_payouts
request: -
app: none
related: member-price-by-tier, price-list-for-a-customer-or-group, consignment-payouts, own-online-shop
verified: read 2026-12-27 · the Desk action's recipe and contract, the READMEs of S61 and S16, and the Sales Order, stock reservation and till price code in release 26.12.0; not run on a site
---
## What you build
A member and a release as your manifest's own record types: a member names a Customer; a release lists each member's allocation of each wine. A Desk button on the release calls your service, which answers at once and then makes one Sales Order per member, at the club's price list (*selling_price_list*), with the release's name in *po_no*. It looks each order up by customer and *po_no* and works on the button's *idempotency_key*, so a second press makes none that exists: S16 shows the key kept on the record, and S61 a line never paid twice. Your service or the carrier's own system prints the label and takes the shipment.

## Limits
- The club price at the till is a price list set as the *Default Price List* of the members' customer group (the card *price-list-for-a-customer-or-group*). Name the same list on each order, or the member sees two prices.
- A Desk button's service has 3 seconds to answer, 10 at most, and a retry is not made for it: a large club's orders are made after the answer, and the release shows what is done. On our hosting your service does that work later, in a scheduled run or a container, not while the button waits.
- An allocation is a count of your own until the order is submitted. With *Reserve Stock for Orders* on in Retail Setting and *Reserve Stock* ticked on the order, submitting it holds back what is in stock for that member, and only part of it when stock is short. Read in the code of release 26.12.0, not run: check it on a sandbox before you promise it.
- Where a store may ship wine to a member, and the carrier's adult signature, are the customer's and the carrier's to settle. The card names no state's rule. Sales tax on a shipment to another state is the customer's to settle.
- The kit has no stored-card door: a card kept on file and a charge each release are the payment provider's own tool.

## Tell the customer
Each release is allocated to the members, and the orders are made at the club price from one press; the shipping label and the member's card charge are your link's work.
