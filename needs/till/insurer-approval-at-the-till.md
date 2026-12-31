---
id: insurer-approval-at-the-till
title: Ask the insurer at the till whether it approves the sale
area: till
topic: payment
asks: The insurer is asked online while the patient waits: is the member covered, which medicines are approved, and what is the approval number
status: ready-with-limits
door: payer
blocked-by: -
recipe: recipes/insurer_link.md
sample: samples/s43_third_party_payer
request: -
verified: run by kit sample S43 0.9.0 on a test bench of release 27.1.0's code (2026-12-31, through the till's own calls: approved, approved in part, refused, no answer, an answer that took its time, changed lines, a return, a sale never finished, an invoice made in Desk and canceled, the approval number on the claim and in the claims file), with the sample's pretend insurer, not a real one
related: insurance-co-payment, vision-plan-benefits-and-claims
---
## What you build
A small web service for one insurer, copied from the pretend insurer of sample S43 (`samples/s43_third_party_payer`). It takes three calls from *Third-party payer*, asks the insurer in the insurer's own format, and answers what it approves of each line. The app does the rest: the till's split, the cashier's words, one approval for one sale, the approval number on the sale and its claim, and telling the insurer of a cancel, a return and a sale never finished.

## Limits
- **Each insurer's link is a partner's work,** with the insurer's own test system and sign-in. None comes with the app.
- **Online only,** as every payer sale is.
- The till waits five seconds. For an insurer that takes longer, the partner's service answers that it is still deciding: the cashier reads *Waiting for ⟨insurer⟩ to decide*, and presses **Payer** again later.
- One insurer for a plan, and one payer per sale.
- A diagnosis, and the patient's name or date of birth, are not sent.

## Tell the customer
The cashier presses Payer, and in a few seconds the till says what the insurer approved, what the patient pays, and why.
