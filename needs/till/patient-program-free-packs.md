---
id: patient-program-free-packs
title: A drug maker's patient program: free packs after so many bought
area: till
topic: payment
asks: Patient support program: enrolled patients get a pack free after so many bought, up to a limit each, and the sponsor gets a report
status: ready-with-limits
door: payer
blocked-by: -
recipe: recipes/third_party_payer.md
sample: samples/s43_third_party_payer
request: -
verified: run by kit sample S43 0.8.0 on a test bench of release 27.1.0's code (2026-12-30, through the till's own calls and on the till's screen: two packs sold and the third free, three at once, a pack bought with no payer and one on an invoice made in Desk, a free pack returned and given again, a most units in so many days, the claims file and the sponsor's report)
related: insurance-co-payment, employer-monthly-allowance
---
## What you build
A payer service, from sample S43 (`samples/s43_third_party_payer`). The drug maker is a *Payer* with a *Plan*: *Units to buy*, *Units then free*, and a *Most units per customer* in so many days. Each patient is a *Member*, with a customer record of their own, and the products are the plan's *Formulary*. The cashier puts the patient's customer record on the sale and presses **Payer**: a free pack is paid whole by the maker, owed by its own customer record and put in the claims file. **Make a sponsor report** gives patients, units, free units and amount by month, with no patient named unless the plan says so.

## Limits
- **Online only,** as every payer sale is.
- Each item is counted by itself, in its stock unit; two strengths of a medicine are two items.
- The count is by customer record, from the day the patient joined, over purchases on this plan or with no payer. A pack bought before that day, or on another plan, does not count.
- Two sales open at the same time for one patient can both be given the same free pack.
- When a sale is paid whole by the payer and the till says *Split. Add at least two parts*, the cashier adds another payment left at 0.
- The report counts the plan's claims: packs that the patient paid in full are not in it.

## Tell the customer
When the cashier presses Payer for an enrolled patient, at any of your stores, the till knows which pack is free, and the drug maker is billed for it with a report by month.
