---
id: unit-code-at-scan
title: A unit's own code recognised at the scan
area: stock
topic: handheld-and-scanning
asks: Scan a unit's own barcode or a handset's tag, and refuse a unit already sold
status: ready-with-limits
door: scan-source
blocked-by: -
recipe: recipes/unit_codes.md
sample: samples/s19_unit_codes
request: -
verified: run on a sandbox 2026-12-22 · release 26.12.0 (POS 3.0.0.791), our listed app 1.0.3 through the till's own scan call: an available unit's code found its item, the same unit marked Sold was refused; read, not run: *Record the code as*
---
## What you build
The retailer declares a table of its units' own codes; the till's scan finds the unit, its batch and serial, and refuses one marked *Sold*. It is data: no code runs.

## Limits
- **Selling a unit does not mark it Sold by itself.** Choose *Record the code as* on the scan source, and the till also refuses a unit already booked on a sale; or mark it Sold in Desk, or have your service do it.
- A unit sold on another till a moment before: not run in the kit (the product's own tests cover it).
- When the code must be checked on Desk documents too (receipts, transfers, counts), make it a serial number instead: the card units-as-serial-numbers, sample S30. This card's scan source stays for codes a retailer keeps in its own table.
- A batch-and-serial unit is booked at the till with the batch its serial number carries.

## Tell the customer
Scanning a unit's own code finds that exact unit, and once the till is set to record each code sold, a unit already sold is refused.
