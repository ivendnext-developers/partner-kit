---
id: exchange-in-one-visit
title: An exchange in one visit: the goods back, the replacement out, the difference settled
area: till
topic: cash-voids-returns
asks: Swap an item for another size, colour or product in one visit, and pay or refund the difference
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: return-with-or-without-the-receipt, refund-to-store-credit
verified: read 2026-12-22 · release 26.12.0's code (POS 3.0.0.791) and the help site's *Exchanges*; not run on a site
---
## What you build
Nothing to build: the till's exchange. The cashier finds the sale, picks the lines coming back, scans the replacement, and the till says *Customer pays*, *Give the customer* or *Even swap* with the amount. Any item may replace any other. The return becomes store credit that pays for the replacement; a difference owed is taken by card or cash, a difference due is paid from a till's drawer or kept on store credit.

## Limits
- From release 26.12.0 *Exchange Replacement Price* in Retail Setting decides the replacement's price. *Price paid*, the default: a swap for the same item or one of its variants keeps the discount given on the item or the sale, though not a promotion's, a coupon's or a payment method's. *Today's price*: no discount is kept.
- Store credit must be allowed for returns on the till's profile, or an exchange that costs the same or more cannot finish on that till.
- On a phone, or a till without a drawer, a refund of the difference is paid at a register.
- If the replacement's payment fails, the customer's store credit is kept and the exchange can be resumed.
- Needs a connection. Not run on a site.

## Tell the customer
An exchange is one visit at one till: the goods come back, the replacement goes out, and the customer pays or receives only the difference.
