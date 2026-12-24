---
id: codes-from-our-own-stock
title: Top-up PINs, game cards and vouchers sold from the codes we bought
area: till
topic: payment
asks: Load the file of codes we bought (top-up PINs, game cards, another brand's vouchers) and print one code on the receipt for each one sold
status: ready-with-limits
door: fulfil-at-sale
blocked-by: -
recipe: recipes/digital_codes.md
sample: samples/s90_digital_codes
request: -
related: voucher-at-payment, sell-and-top-up-gift-cards
verified: 2026-12-24 · laptop (93 tests, 81 of 81 canaries RED) · our test bench, v16 (the service stopped after each of its calls, each reply lost, retries, cancels and other tills in between; a refund before and after the vendor's block; the workflow changed three ways; files a spreadsheet damaged; fourteen tills at once on 50,000 codes; the kit's conformance test)
---
## What you build
Record types of your own for the codes a retailer buys: a batch for each file, and one record for each code. When a code item is paid at iVendNext POS, your service gives that line one code from the stock and the receipt prints it, on reprints too. A code is never given twice, whatever is cut short. The codes with the earliest use-by date go first.

A refund of a printed code waits until head office records that the vendor blocked it, in a workflow the retailer can change. Head office is told when codes run low, when an item's price is not the face value of its codes, and when a loaded file looks damaged by a spreadsheet. Each night the codes given are compared with the sales.

## Limits
- One code for each line, sold and paid at the till, online. Not on a quote, an order, a layaway plan or a held sale.
- A line is refused after it is paid when no code is left, or when its list price is not the code's face value. The cashier refunds it.
- One item for each face value and currency. A line sold with a discount still gets a code worth its face value, so leave these items out of promotions and coupons.
- The service asks no vendor whether a code still works. When a vendor makes each code over its own live service, see *A partner's voucher or PIN made at payment*.
- Some vendors never block a code that was printed, and then there is no refund.

## Tell the customer
You load each file of codes once. The till prints one code for each one sold and never the same code twice, tells you when to buy more, and gives no money back for a printed code until the vendor has blocked it.
