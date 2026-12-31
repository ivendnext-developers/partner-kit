---
id: insurance-co-payment
title: An insurance co-payment at the till
area: till
topic: payment
asks: Insurance co-payment: the insurer pays part of a prescription and the customer the rest
status: ready-with-limits
door: payer
blocked-by: -
recipe: recipes/third_party_payer.md
sample: samples/s43_third_party_payer
request: -
verified: run by the product 2026-10-25 and 2026-10-26 (the product's own walks, phone, counter and tablet frames: the Payer tile, a cover taken, the payer's share billed to it and the rest paid in cash or by card, a line the payer refuses, the plan's prices, a return giving the payer's share back, the day closed); and by kit sample S43 0.2.0 on a POS 2.1.0 site (2026-10-28: an unlisted and a zero-priced line refused in the payer's words, a covered sale, a return giving the payer's share back, a rejected claim billed to the customer); from S43 0.5.5 (2026-12-03, kit tests) a line off the plan's list, or at zero on it, is answered as the customer's in full on the same sale (`cover`, the line uncovered, a payer share of 0) instead of refused, and a sale with no listed line is no cover · read 2026-12-18: release 26.12.0's notes (the lines marked 26.12.0, not run)
---
## What you build
A service for the *payer* extension point (`payer/1`). When the cashier presses **Payer** on a named customer's sale, the till asks your service which covers the customer holds, then what you pay on each line. Your share is booked as owed by your own customer record on the retailer's books, never taken as a payment, and the customer pays the rest with the till's other tenders. A return gives your share back, and `ivendnext_mpos.api.v1.payer_bill_back` bills a rejected claim back to the customer. Sample S43 (`samples/s43_third_party_payer`) keeps the payers, plans, members and claims as records; the contract and its sixteen samples are on the payer page (`contracts/pages/payer.md`).

## Limits
- **Online only:** the Payer tile is not offered offline, and a payer's sale is never queued.
- One payer per sale, and one payer service per POS Profile. No payment method that carries a discount of its own on a payer's sale.
- On a sale split between a payer and the customer, the till names each medicine the plan does not pay, with the payer's reason (release 26.12.0).
- A sale whose total carries a charge on the whole sale (a service mode's charge) is never asked about: the cashier is told to take the charge off.
- The retailer picks the clearing mode, a mode of payment of its own; a manifest cannot carry it.
- No deductible or limit carried across sales: those are your service's to do. To ask the insurer for its approval at the till, see *insurer-approval-at-the-till*. S43 counts two: a monthly allowance per customer (from 0.6.0) and units for each customer over time (from 0.8.0).
- One co-pay for a plan, or one of its own for an item or an item group (S43 from 0.8.0).

## Tell the customer
The cashier presses Payer, the insurer's share is billed to the insurer on your books, and the customer pays only their own share.
