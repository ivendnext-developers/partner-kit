---
id: lucky-draw
title: A lucky draw for a campaign
area: customers
topic: loyalty-and-wallets
asks: One entry for every 200 spent in one sale during the campaign, then a fair draw of the winners
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/lucky_draw.md
sample: samples/s44_lucky_draw
request: -
verified: run on our test bench 2026-10-23 · the retailer's own till sales and a return counted, drawn once, the draw refused before the last day and not repeated, walked in a browser as the campaign's manager · run on our test bench 2026-12-22: 27 kinds of till sale, order, layaway, change, cancel and return counted against the entries worked out by hand · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
---
## What you build
<<<<<<< HEAD
A campaign record and two buttons on it: *Count entries* and *Draw winners*. Your service reads the campaign's till sales, counts each sale's entries net of its returns, an order once however it is changed or handed over, draws the winners and reserves, and writes the results on the campaign.
=======
**Where each entry is a coupon a promotion gives, no app is needed:** *Retail Coupon Draw* in iVendNext Desk picks the winners from the coupons issued, leaves out returned sales, and draws once for a coupon and a period (read in release 26.12.0's code, not run).

**For entries by spend:** a campaign record and two buttons on it: *Count entries* and *Draw winners*. Your service reads the campaign's till sales, counts each sale's entries net of its returns, draws the winners and reserves, and writes the results on the campaign.
>>>>>>> origin/main

## Limits
- Each sale is counted alone: small sales do not add up.
- An order counts on the day it is placed, at its whole total, a deposit paid or all of it.
- Till sales only: a Desk sale or a web order does not count.
- A sale counts only when the cashier has added the customer; a sale on a till's walk-in customer is never an entry.
- Draw once every till has sent its sales: a sale that arrives after the draw is not in it.
- One press reads the whole campaign: if a campaign is too large for one press, the press writes nothing; split it by till.
- A credit note made in Desk after the day closed takes no entries off; the till's own returns do.
- The app never draws a campaign twice, but someone with write on campaigns can still remove a result row or change a drawn one; its history shows it.
- A draw may need a permit where you sell, and some countries require a free way to enter: both are the retailer's.
- From release 27.1.0 the sample's service says at the till and on the receipt how many entries a sale earned, once its `earn` row is added (card *what-a-sale-earned*); on 26.12.0 the receipt footer carries the rule.

## Tell the customer
Every 200 you spend in one sale during the campaign is one entry; after the last day the winners are drawn, each entry with the same chance, and each winner wins once.
