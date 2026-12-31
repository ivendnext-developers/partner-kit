---
id: same-medicine-from-another-maker
title: The same medicine from another maker, cheaper or in stock
area: till
topic: till-screen
asks: The pharmacist sees the other medicines with the same active ingredient, strength and form that this store has, and sells one instead
status: ready-with-limits
door: manifest
blocked-by: -
recipe: recipes/pharmacy_counter.md
sample: samples/s39_pharmacy_counter
request: -
related: find-a-medicine-by-generic-or-maker, prescription-before-payment, lost-sale-when-out-of-stock
verified: run on a bench 2026-12-31 · 30 medicines matched, listed at the till with price and stock, and one sold in place of the medicine prescribed, with sample S39 1.6.0
---
## What you build
Our app *Pharmacy counter*: fill *Active ingredients*, *Strength* and *Dosage form* on the medicines, by hand or from a file. Within 15 minutes the ones that share all three are each other's alternatives, and the till lists those that this store has in stock, with the price of each. On a prescription, a pharmacist may sell one in place of the medicine prescribed where the drug schedule ticks *Substitution allowed*; the dispensing record keeps both names.

## Limits
- The retailer types the facts: the app has no drug database, checks no interactions and gives no medical advice.
- The same words each time: *Tablet* and *Tablets* are two forms, and a prolonged-release tablet must say so. A medicine with a fact missing is never offered.
- Without *Substitution allowed* the till still lists the others for a prescription medicine, and Pay refuses the swap.
- A long list of medicines takes a few hours to match the first time.
- One pack stands for one pack: where pack sizes differ, the pharmacist sets the quantity.
- On a phone the list opens from the line: three presses. A till without **↔ Alternatives** opens it only when an item is out of stock.
- With no connection the till shows no alternatives.

## Tell the customer
A pharmacist asked for a cheaper or a missing medicine sees the same medicine from the makers you have on the shelf, and sells it in a few seconds.
