---
id: supplier-returns-followed-to-the-credit
title: Each return to a supplier, and each claim on a delivery, followed until its credit arrives
area: stock
topic: moves-and-orders
asks: We record what happens after goods go back to a supplier (who collected them, what the supplier said, any dispute, the credit note) so no return is forgotten and every credit is chased; and when a delivery comes short, damaged or overcharged, the claim is followed the same way
status: ready-with-limits
door: manifest
blocked-by: -
recipe: recipes/supplier_returns.md
sample: samples/s81_supplier_returns
request: -
related: return-to-supplier-on-handheld
verified: 2026-12-24 · laptop (32 tests, every canary RED) · our test bench, v16: claims made by store staff limited to their store, one delivery short, damaged and overcharged at once, a claim credited in part, closed and opened again, the bell counted from the claim, *Rejected at receipt* opened with the buyer's role alone (rejected lines shown, returns left out), and the update leaving every open follow-up as it was · 2026-12-24 · laptop (20 tests, every canary RED) · our test bench, v16, with the retailer's own steps added in the workflow's form (a check before *Credited*, a state after it) · 2026-12-19 · our test bench, v16 (returns made with Purchase Return at two stores, a handheld-shaped one and one made over the API: the flow made one follow-up each as the app's user; store staff fenced to their store took Collected; the buyer took Dispute, Credited with a credit note number and with the debit note, and Close without credit; the bell on the 14th day for the open one only; the flow switched off made none; uninstalled clean)
---
## What you build
A follow-up record of your manifest's own, made by an automation flow when a return to a supplier is submitted, that fetches the return's supplier, store, date and value, moved by a workflow (*Raised*, *Collected*, *Disputed*, *Credited*, *Closed*) whose steps each need the field they record and which the retailer can change; a report of those that have not finished and a bell 14 days after the return. Beside it, a **delivery claim** that store staff, an accounts clerk or the buyer make from the goods receipt when a delivery is short, damaged or overcharged, with its own workflow, report and bell. The App library's *Supplier returns* is the same app, ready to use.

## Limits
- A person makes each claim: a delivery that comes in parts looks short.
- Version 16 only. An app brings its own automation flow from release 27.1.0: on 26.12.0 the install leaves the flow out, and the buyer adds each follow-up by hand. After the site moves to 27.1.0, the app's next update adds the flow and asks for consent.
- It books nothing: the accounts book the supplier's credit as before (a debit note made from the return), and the buyer picks it on the follow-up.
- A return made before the install gets its follow-up by hand.

## Tell the customer
Every return to a supplier, and every claim for a short, damaged or overcharged delivery, stays on the buyer's list until its credit arrives, with what the supplier said, and the buyer is reminded after two weeks.
