---
id: what-a-sale-earned
title: The till says what a sale earned
area: customers
topic: loyalty-and-wallets
asks: After Pay, tell the customer what this sale earned (a gift card, draw entries) or why not, and print it on the receipt
status: ready-with-limits
door: earn
blocked-by: -
recipe: none
sample: samples/s25_gift_on_spend, samples/s44_lucky_draw
request: -
verified: run at POS build 2.1.0.782 on v16 2026-12-07 (a gift card line about 3 seconds after Pay, a why-not line, an app 8 seconds late read as no answer); the kit's S25 1.2.6 and S44 1.1.5 answer it · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
related: gift-card-on-spend, lucky-draw
---
## What you build
A service on extension point `earn`: after a sale is booked, at any door (the till, the Desk, the API), iVendNext asks it once, and it answers *earned* or *none* with up to three short lines in the customer's words, such as *You earned 1 gift card, R100.* or *No entries: no customer on this sale.* The till shows them after Pay and prints them in the receipt's footer. The page and its stand-in: `contracts/pages/earn.md`.

## Limits
- From release 27.1.0; a site on 26.12.0 does not have it.
- It only says it: it adds no line, discount or payment and writes no balance, so your app makes the card or the entries itself (from the event feed). A return, an order, a layaway plan and a quote are not asked.
- The gift card on spend (S25) and lucky draw (S44) samples answer it from their services. Their manifests do not ask for it yet: on a site on release 27.1.0 or later, add the row their READMEs give. A site on 26.12.0 or earlier refuses an install that names `earn`.
- A receipt printed before your answer lands (a register that prints at once, or a sale taken offline) lacks the line; a reprint carries it.
- No retry: if you also register on the event feed, a sale you did not answer still reaches you (`sale.booked`), and the till tells the cashier to have the customer keep the receipt.

## Tell the customer
From release 27.1.0, after you pay, the till says what this sale earned you, such as a gift card or entries in a draw, or what is still missing, and your receipt prints the same lines.
