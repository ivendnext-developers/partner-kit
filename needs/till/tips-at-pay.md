---
id: tips-at-pay
title: A tip added at payment
area: till
topic: payment
asks: Customers add a tip when they pay, by card or in cash, kept apart from the sale; each guest at a table tips on their own share
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: pay-a-table-by-guest, share-tips-among-staff
verified: read 2026-12-13 · the help site's *What iVendNext offers a restaurant* and *a beauty chain*, and the till's code in the December release; not run on a site
---
## What you build
Tips switched on for a POS Profile with *Take Tips at Pay*, a *Tips Payable Account* (a Liability ledger, not a Payable or Receivable one) and *Tip Presets (%)* (10, 15 and 20 when blank). At Pay the customer picks a preset or the cashier types an amount. An integrated card reader is asked for the bill and the tip in one charge; on the bank's own machine the cashier types the slip's amount, which is checked against both. Cash covers both, and the change is right. A table paid by guest (the card *pay-a-table-by-guest*) and each payer of a split take their own tip.

## Limits
- Off by default, for each POS Profile.
- The tip is booked to the Tips payable account by its own journal, never to the sale: promotions, loyalty, the sales figures and commission never see it. A cash tip is also a Cash In on the shift, so the drawer count includes it and a Cash Out pays it to staff.
- A tip goes on cash, card or a Custom payment such as a room charge: none on a gift card, store credit, a sale made offline, a sale with a third-party payer, a deposit, an instalment, an account payment or a sale sent to another till.
- A return refunds the bill, not the tip; a cancelled sale keeps its tip booked.
- The close names the card tips beside the card total, not inside its expected figure, and the cash tips on the cash row.
- The receipt shows the tip and the total paid on the till's standard receipt; a print format of your own shows it only if it calls the tip line.

## Tell the customer
Customers add a tip at payment, each guest on their own share; it is booked apart from the sale, ready to pay out to staff.
