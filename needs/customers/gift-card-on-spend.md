---
id: gift-card-on-spend
title: A gift card for a big spend
area: customers
topic: loyalty-and-wallets
asks: A gift card for a spend over a threshold, spendable after a hold, with its number sent to the customer by e-mail or text
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/gift_card_on_spend.md
sample: samples/s25_gift_on_spend
request: -
verified: read 2026-12-14 · the gift card on spend recipe and S25 1.2.6's README; the message limit added 2026-11-22, not run · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
---
## What you build
An outside app reads booked sales from the feed and issues the retailer's own gift card, released after the hold.

## Limits
- The card is made after the sale. From release 27.1.0 the sample's service says at the till and on the receipt whether the sale earned one, once its `earn` row is added (card *what-a-sale-earned*); on 26.12.0 the receipt footer carries the rule.
- The kit has no way yet to send the number to the customer (the recipe, step 10). A route to try: a record of yours holding the customer's mobile number or e-mail, and the retailer's own Notification, as the card *post-sale-feedback* does by SMS. Not run for a gift card, and a Notification fires when your app writes the record, not at the till.
- An order earns once its goods have left and are paid for, counted by its Sales Invoices (the recipe, step 6): at the till's hand-over within a minute, for a delivery that the back office bills the next night.
- A sale with no customer on it earns nothing: the app reads each store's walk-in customer from its Warehouse (step 7).
- A return without the receipt names no sale, so it voids nothing.
- The hold runs from the card's issue.
- Read the event feed scoped to your app (the card *own-events-feed*); the kit's older samples read the shared feed, whose key is not limited to one app.
- Offline, gift cards wait for a connection: the card cannot be spent on an offline till.

## Tell the customer
A qualifying sale earns a gift card shortly after it is booked; it can be spent once the hold is over.
