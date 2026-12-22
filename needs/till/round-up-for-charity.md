---
id: round-up-for-charity
title: Round up the bill for a charity
area: till
topic: payment
asks: Ask the customer at Pay for a donation: round up to the next whole amount and give the spare change to our charity
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: tips-at-pay, cash-rounded-to-the-coin
verified: run on a sandbox 2026-12-22 · release 26.12.0 (POS 3.0.0.791), a cash sale rung and booked through the till's own calls: a bill of 10.89 paid with 11.00 left the sale at 10.89 and put 0.11 on the round-up account; the paper, a card and a return read in the code and the help site's *Round up for charity*
answer: standard
---
## What you build
Settings on the POS Profile in iVendNext Desk: tick *Offer a Round-up at Pay*, choose the *Round-up Account* and type the *Round-up Question*. Pay then offers the rounded amount in one tap, and the difference books to that account, outside the sale: never taxed, never discounted, never counted in sales or loyalty.

## Limits
- Taken by cash, card or a Custom payment method; not on account or by cheque, and on a phone with no cash drawer by card only. On a split payment it is added to one of the payments.
- Online only (an offline till does not offer it), and only at a till that sells in the company's own currency.
- Not on a sale that an insurer or another payer pays part of.
- The account is Income (your own charity's stores; it also needs a cost center) or Liability (money you hand over to another charity), and belongs to the store's company.
- A return refunds the bill only; the round-up stays with the charity.
- End of day shows the day's round-ups by payment method, where the store shows expected figures; the X and Z papers do not list them. For a total by store, read the account's ledger by cost center.
- Our own receipt layout prints the round-up; a layout of the store's own prints it only if it is made to.

## Tell the customer
While online, Pay offers a round-up for your charity on cash and card sales, and one tap adds it. The money goes to its own account, never into your sales, and is not refunded with a return.
