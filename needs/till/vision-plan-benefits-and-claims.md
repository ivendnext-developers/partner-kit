---
id: vision-plan-benefits-and-claims
title: A vision plan's own rules, eligibility check and electronic claims
area: till
topic: payment
asks: A customer has a US vision plan: it pays a frame allowance and a fixed co-pay, the store checks the member is covered, and the claim goes to the plan electronically
status: ready-with-limits
door: payer
blocked-by: -
recipe: recipes/third_party_payer.md
sample: samples/s43_third_party_payer
request: -
app: none
verified: read 2026-12-13 · the help site's *What iVendNext offers an optical chain*, the App library's Third-party payer card and kit sample S43; not run on a site; *Tell the customer* re-read 2026-12-14 (one claims file per payer)
related: insurance-co-payment
---
## What you build
The App library's Third-party payer on the till's *payer* extension point (`payer/1`). In Desk the claims clerk keeps each plan as a payer of the kind *Optical plan*, its plans (a plan price list, a co-pay percentage, a limit the plan pays on one sale, a cap on the co-pay) and its members (policy and member number, valid from and to). At Pay the cashier presses **Payer** on a named customer's sale: the plan's share is billed to the plan, the customer pays the rest with the till's tenders, and the receipt shows *Billed to*. Claims go in one file per payer (a CSV the clerk sends), are matched to the plan's remittance, and a rejected claim is billed back to the customer. A plan's own rules, its live eligibility check and its electronic claims link are a partner's version of sample S43.

## Limits
- Cover is checked against the members kept in Desk, not asked of the plan: a live eligibility check with the plan is a partner's version, run in its service. Not run.
- A co-pay is a percentage with a cap, and the limit is per sale: a fixed co-pay for each service, or a frame allowance, is a partner's version. Not run.
- The claims file is sent by your claims clerk: sending claims to the plan's own electronic connection is a partner's version. Not run.
- A plan's share is taken at Pay on a sale: an insured job is rung up on the day the glasses are ordered, and a deposit and a plan's share never sit on the same order.
- Online only: the Payer tile is not offered offline, and a payer's sale is never queued. One payer per sale.
- The plan's share is booked as owed by the plan's own customer record, never as money taken; a return gives it back.

## Tell the customer
The cashier presses Payer, the plan's share is billed to the plan, and the customer pays the rest; your claims clerk sends one claims file per payer and matches what each paid. Each plan's own rules, a live eligibility check and an electronic claims link are added by your partner.
