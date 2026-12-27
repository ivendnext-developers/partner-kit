---
id: pay-a-bill-at-the-till
title: Customers pay their power, water or phone bill at the till
area: till
topic: payment
asks: Take a customer's payment for a power, water or phone bill at the till, tell the company it is paid, and print its reference on the receipt
status: ready-with-limits
door: fulfil-at-sale
blocked-by: -
recipe: recipes/bill_payments.md
sample: samples/s96_bill_payments
request: -
related: hold-bill-money-for-the-biller, codes-from-our-own-stock, voucher-at-payment
verified: 2026-12-27 · laptop (116 tests, 72 of 72 canaries RED) · our test bench, v16 (bills in full, in part, alone and beside goods, by hand to the cent in the ledger, the day's record and the biller's own list; the biller down, silent and slow, then back; eight asks at once; a paid sale whose ask never arrived; refunds given back, kept and answered by head office; an exchange; the workflow changed three ways; a cashier's walk on the till's own screen)
---
## What you build
A page on the till that looks the customer's account up with the company they owe, a check that stops a slip before money is taken, and a service that pays the company once the sale is booked. Its reference prints on the receipt under the bill's line. The money is booked to a liability account you name for that company, with no tax, apart from your sales income.

A bill is paid once, for the amount on the receipt, whatever is cut short. If the company does not answer, the receipt waits and the payment is tried again. If it refuses, the cashier refunds the line. A paid bill is refunded only when the company gives the money back, or head office records that it did.

You connect each company, or an aggregator that serves many, with a service of yours that answers three calls. The sample has a simulator to try it with.

## Limits
- One bill a sale, with or without other goods, online, at a counter or tablet till. Not on a held sale, a quote, an order or a layaway plan.
- The kit connects no real company: you write that service.
- No discount can be taken with a bill.
- Reports that total sales count the bill lines; the ledger does not.
- The till pays no company from your bank. A record for each day says what each one is owed.

## Tell the customer
Your cashiers take a bill payment with the rest of the shopping, see what is owed before taking money, and hand over a receipt with the company's own reference. The money is kept apart from your sales, and each day's record says what you owe each company.
