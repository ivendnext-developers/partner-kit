---
id: limit-per-customer
title: An offer each customer may use only so often
area: prices
topic: promotions
asks: One piece per customer on the weekend offer, no more than so many of this item per customer, two per customer a day
status: ready-with-limits
door: check-before-payment
blocked-by: -
recipe: recipes/till_guard.md
sample: samples/s23_till_guard
request: -
verified: run on a bench 2026-12-24 · POS 3.0.0.827 (release 27.1.0's code), our listed app Checkout limits 1.5.0 through the till's own check before payment; the promotion's setting read 2026-12-24 in the engine's code of release 26.12.0, not run on a site
---
## What you build
Choose by what happens to the extra piece.
**It may be sold at full price:** a setting, no app. Make the promotion for one piece, tick *Apply Once Per Customer* and leave *Can Repeat In Transaction* off. The customer gets the offer once, and the next piece rings at its normal price.
**It must not be sold at all, or the limit is a number of units:** our listed app Checkout limits (free). Its record *Limit per customer* names the items, the most, and the offer's dates or in how many days. The till refuses what goes over, counting what the customer bought at all the retailer's tills, less what came back.

## Limits
- The promotion's setting is once **ever**, by promotion: next weekend needs a new promotion, and 20 items need 20. A sale on hold, a layaway deposit, a canceled sale and a returned one each use up the customer's one time. Walk-ins share one record, so after the first no walk-in gets the offer. It is not given offline.
- Checkout limits goes by the customer on the sale: staff who share one account, or a delivery platform's orders on one record, share one limit. It holds a walk-in to the limit on each sale alone. A chain that wants members only adds the card *members-only-items*.
- Nobody can approve the extra piece at the till. Offline, or if the app's service does not answer, the sale goes on and is flagged for review.
- On release 26.12.0, exchange a limited item as a return and then a new sale. A change to an order there is not checked.

## Tell the customer
An offer can be limited to one use per customer in iVendNext itself, with the next piece at full price. If the extra piece must not be sold at all, or the limit is so many units in so many days, our free app Checkout limits stops the sale at Checkout and tells the cashier what to take off.
