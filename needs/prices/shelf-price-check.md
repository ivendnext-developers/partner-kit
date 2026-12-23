---
id: shelf-price-check
title: Check shelf labels against the till's price
area: prices
topic: price-lists
asks: Staff scan the labels on the shelf before trading and compare each with the price the till charges; the store gets a pass rate, and the wrong labels go on one list to reprint
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/shelf_labels.md
sample: samples/s72_shelf_labels
request: -
related: shelf-labels-for-price-changes, price-checker-on-floor
verified: 2026-12-24 · laptop (145 tests, 114 of 114 canaries RED) · our test bench (rounds worked out by hand to the cent: right, wrong and missing labels, a six-pack, a case, a price by the pack, a store on its own list, a promotion, an item with no price, one item on two shelves, an hourly list in the middle of a round, Done twice, a late check, a round nobody ended) · a 26.12.0 test site (a round on a phone screen beside a paid sale: 9 compared, 6 right, 4 labels on its list, every price the till's; no signal; the manager of one store sees that store's alone)
---
## What you build
A page in iVendNext Desk, on a handheld in its browser or on a PC. Staff scan a shelf label and see what the till charges before promotions. One tap says the label is right; if it is wrong, they type what it says. **Done** gives the round's pass rate and how often the till charges more than the label, and puts the wrong and missing labels on one *Item Label Printing* list at the till's price. Two reports show each finished round that compared something, by store, and which labels were wrong.

## Limits
- It is the rate of the labels the staff chose to check, not of the whole store.
- A label for a promotion or a marked-down batch is counted apart and not compared.
- Where the app cannot be sure of the till's price for a unit, the page says *Not compared*.
- The page needs a connection to open. After that, a check made with no signal waits on the device.
- Everyone who checks needs a Desk login.

## Tell the customer
Each morning a colleague walks an aisle, scans the labels and taps once for each right one. The store sees its pass rate, and the wrong labels are on one list to replace.
