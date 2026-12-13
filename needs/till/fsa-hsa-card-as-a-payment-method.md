---
id: fsa-hsa-card-as-a-payment-method
title: An FSA or HSA card taken as a payment method of its own
area: till
topic: payment
asks: Patients pay with their FSA or HSA card, and the sale shows it as FSA/HSA, apart from ordinary cards
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: payment-methods-for-sale, card-payments-stripe-terminal, vision-plan-benefits-and-claims
verified: read 2026-12-13 · the help site's *What iVendNext offers an optical chain* and *Cash and Card*, and the till's payment code in the December release; not run on a site
---
## What you build
Nothing to build. In Desk, a Mode of Payment named, say, *FSA/HSA card*, of type Custom, with its account, *Reference Box Words* set to "Approval code" and *Require Reference* ticked, added to the payment methods of the optical stores' POS Profiles (or their Payment Template). At Pay the till shows it as a tile of its own: the cashier runs the card on the bank's own machine and types the approval code. The sale and the day's closing list it as its own payment method.

## Limits
- The till does not know which items an FSA or HSA plan pays for and sends no item list with the card: the card's own approval decides.
- The tile books exactly the amount stated, with no change. It is not charged through the till's card connector: a card run there books as an ordinary card.
- Name it as type Custom: a second method of type Credit Card or Debit Card gets no tile, because the till's one Card key books the first card method of the type picked.
- Offline the till takes only cash and card: take the FSA or HSA card as an ordinary card then.
- A refund to it: not run.
- Not run on a site.

## Tell the customer
FSA and HSA cards are a payment method of their own on your optical tills: the card is run on your bank's machine, the cashier records its approval code, and the sales show FSA and HSA payments apart from other cards. The till does not check which items the plan covers.
