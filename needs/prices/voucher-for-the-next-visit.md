---
id: voucher-for-the-next-visit
title: A voucher for the next visit when the customer spends enough
area: prices
topic: promotions
asks: Spend a set amount today and get a voucher (a bounce-back coupon) to use next time
status: ready-with-limits
answer: standard
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: gift-card-on-spend, coupon-first-purchase-or-group, coupon-uses-per-store
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791), at the till: with vouchers at 50 and at 80, a sale of 54.95 earned the first, one of 87.92 earned both and one of 21.98 none; name, code and number printed on the receipt; a later sale used one by its number and a second use was refused; one unit returned took back the unspent voucher and left the spent one; an item bought three times earned one
---
## What you build
First make the *Coupon* in iVendNext Desk, with *Is Serial Managed* ticked: what it takes off, and where and when it may be used. Then make a promotion that gives it instead of a discount. Its *Buy Items* row names the items that count, with the spend in *Amount* and no quantity. Its *Get Items* row has *Product Type* *Coupon*, names the coupon and is not *Mandatory*. Set the promotion's *Get Optional Count* to 1. For a rising spend, make one promotion for each step. For a voucher earned by an item, the *Buy Items* row names the item with its quantity and unit, ticked *Mandatory*.

The till issues the voucher with the sale: its name, code and own number print on the receipt, and the cashier enters that number on a later sale. It is not a gift card: for that see the card *gift-card-on-spend*.

## Limits
- On release 26.12.0 a sale earns every step it reaches, each once: with vouchers at 100, 200 and 300, a sale of 300 earns all three. *Can Repeat In Transaction* does not give a second of the same voucher.
- From release 27.1.0 each item counts toward one voucher only, the lowest spend first: three items of 100 rung one by one earn the 100 and the 200. With *Can Repeat In Transaction* ticked, a voucher is given again for each new spend.
- On 26.12.0 a line with a coupon, a markdown or the staff rate on it earns no voucher. From 27.1.0 it counts at its list price, unless *Exclude Discounted Items* is ticked.
- Offline, the till promises a voucher only with *Promise Vouchers Offline* on, and never one with a cap on its uses, one per customer or one for a special day; one that cannot be issued when the sale arrives is flagged for review.
- A return against the sale, even of one line, takes back every voucher it earned that is still unspent. A spent one is not taken back.
- A voucher earned by an item is given once on a sale, however many of the item are bought.
- A voucher spent counts toward the store's *Cumulative Discount Threshold (%)*: past it, the till asks for a manager's approval. It is 15% as shipped, so a voucher of 5.00 on a sale under 33.33 asks.
- Offline: read in the code, not tried.

## Tell the customer
At a connected till, customers who spend enough today leave with a voucher for their next visit, printed on the receipt; you set the spend, the items and the dates.
