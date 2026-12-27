---
id: voucher-for-the-next-visit
title: A voucher for the next visit when the customer spends enough
area: prices
topic: promotions
asks: Spend a set amount today and get a voucher (a bounce-back coupon) to use next time
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: gift-card-on-spend, coupon-first-purchase-or-group, coupon-uses-per-store
verified: read 2026-12-27 · release 26.12.0 (POS 3.0.0.791)'s code, the voucher earned by a spend and the one earned by an item; not run on a site
---
## What you build
A promotion in iVendNext Desk that gives a coupon instead of a discount: one row for the items that count, with the amount to spend and no quantity, and only coupons as the reward. Several can ask a rising spend on the same items. A voucher can be earned by an item instead of a spend: a *Buy Items* row for the item, with its quantity and unit, ticked *Mandatory*, and a *Get Items* row whose *Product Type* is *Coupon*. The till issues the voucher with the sale: its name and code print on the receipt, and the customer uses it as any coupon on a later sale. It is not a gift card: for that see the card *gift-card-on-spend*.

## Limits
- On release 26.12.0 a sale earns every step it reaches, each once: with vouchers at 100, 200 and 300, a sale of 300 earns all three. *Can Repeat In Transaction* does not give a second of the same voucher.
- From release 27.1.0 each item counts toward one voucher only, the lowest spend first: three items of 100 rung one by one earn the 100 and the 200. With *Can Repeat In Transaction* ticked, a voucher is given again for each new spend.
- On 26.12.0 a line with a coupon, a markdown or the staff rate on it earns no voucher. From 27.1.0 it counts at its list price, unless *Exclude Discounted Items* is ticked.
- Offline, the till promises a voucher only with *Promise Vouchers Offline* on, and never one with a cap on its uses, one per customer or one for a special day; one that cannot be issued when the sale arrives is flagged for review.
- A return against the sale, even of one line, takes back every voucher it earned that is still unspent. A spent one is not taken back.
- A voucher earned by an item is given once on a sale, however many of the item are bought.

## Tell the customer
Customers who spend enough today leave with a voucher for their next visit, printed on the receipt; you set the spend, the items and the dates.
