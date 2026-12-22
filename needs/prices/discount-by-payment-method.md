---
id: discount-by-payment-method
title: A discount for paying a certain way
area: prices
topic: promotions
asks: Five percent off when the customer pays by our own card, or two percent off for cash
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: split-payment, payment-methods-for-sale
verified: run on a sandbox 2026-12-22 · release 26.12.0 (POS 3.0.0.791), a cash sale rung and booked through the till's own calls: 5% on cash took 0.54 off a bill of 10.89, gave the change on 10.35 and booked the 0.54 as a write-off; the split, the return and card types read in the code and the help site's *Payment Types*
answer: standard
---
## What you build
A setting on the Mode of Payment in iVendNext Desk: tick *Enable Tender Discount* and give a percentage or an amount, with a ceiling for a percentage, a smallest and largest payment, and first and last dates where you want them. The Pay screen shows the discount on each payment method's button before the cashier picks one. The *Tender Discount Summary* report lists what was given.

## Limits
- Sales and returns only: an order's deposit or a layaway gets none. Gift cards on the sale are left out of the sum.
- On a split payment each method's discount is worked out on the part it pays; two payments by the same method count as one.
- It books as a write-off, not as a discount on the items: sales and sales tax stay on the full price, and *POS Sale Report* does not show it (seen on that sale). A return takes back its share.
- Where card types carry different discounts and the card is taken on the bank's own machine, the till asks which card it is first, and the cashier's answer decides.
- Do not use it on a method that customers use beside an insurer or another payer.
- It cannot be set on Loyalty, On Account or Gift Certificate.
- The ceiling applies to a percentage only.
- Some countries and card schemes limit discounts by payment method: the retailer checks its own rules.

## Tell the customer
A payment method such as cash or your own card can carry its own discount, with dates; the till shows it before the customer pays and collects the lower amount. It applies to sales, not deposits, and is booked as a write-off: sales and tax are recorded on the full price.
