---
id: imei-per-phone-sold
title: The IMEI of every phone sold, once
area: stock
topic: handheld-and-scanning
asks: Record the IMEI of every phone sold, never sell one twice, and scan the unit that goes out for a web order
status: ready-with-limits
door: configure
blocked-by: -
recipe: recipes/configure_no_code.md
sample: samples/s5_config_pack
request: -
verified: read 2026-12-13 · the help site's *What iVendNext offers an electronics chain* and the till's code in the December release; not run on a site
---
## What you build
The item's Has Serial No: the IMEI is the serial number, received with the stock. The till asks for the serial of each unit before Pay, one unit to a line, and checks each serial as it is scanned and again when the sale is saved. iVendNext needs a default Company.

## Limits
- Refused, with the reason: a serial that is not in stock, already sold, on another open sale, at another store, expired, a unit of a different item, or scanned twice on one sale. There is no override for a double sale.
- The till checks the IMEI against your stock, not its check digit.
- A phone that also has a batch (a lot): the till books each phone with the batch its serial number carries, and refuses one whose serial number has no batch (the card *units-as-serial-numbers*, sample S30).
- The serial prints on the receipt, with *Warranty until* where the item has a warranty period.
- Find a sale, and a return, search by serial number; a serial line returns in full, against its sale. The Serial No Ledger in Desk lists each movement of one unit.
- A web order's phone on the till's pickup board: marking it *Ready* takes the scan of the unit that goes out. Not run.
- Offline: not run.

## Tell the customer
The till asks for the IMEI of each phone sold, refuses one already sold or not in this store's stock, and prints it on the receipt; a web order's phone is scanned before it is handed over.
