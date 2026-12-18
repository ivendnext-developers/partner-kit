---
id: member-status-at-till
title: A member's status at the till
area: customers
topic: loyalty-and-wallets
asks: Show the member's tier and status when the cashier asks
status: ready-with-limits
door: till-key
blocked-by: -
recipe: recipes/customer_owned_loyalty.md
sample: samples/s22_customer_loyalty
request: -
verified: read 2026-12-18 · the App library's Customer-owned loyalty card (1.1.5) and sample S22's README; not run on a site
---
## What you build
The App library's Customer-owned loyalty answers it as listed: its Member key, on every till theme from the install, shows the customer's plan, cash back and what reaches the next plan. Sample S22 is the same app to copy and change; a programme of your own answers a till key from your service, with a message the cashier reads (recipes/point_handler.md).

## Limits
- Till keys answer online only: the key is dimmed on an offline till.
- A key of your own: its request carries no money and no serial numbers; read them from the booked sale, after it is booked.
- The key shows on the counter and tablet tills, not on the phone.
- Cash back is kept and shown, not spent at the till (the card *store-wallet-at-till*).
- Each Member press sends the sale, the cashier's e-mail and the customer's name to the app's service on CitiXsys hosting.
- Joining a plan sets the customer's group to the plan's, replacing any price list or terms the old group gave.
- Where the site also runs iVendNext Loyalty, the till shows its level, not the plan's.

## Tell the customer
The cashier presses the Member key on the counter or tablet till to see the customer's plan, cash back and what reaches the next plan, while the till is online.
