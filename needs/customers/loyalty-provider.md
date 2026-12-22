---
id: loyalty-provider
title: The customer's loyalty provider earned and spent at the till
area: customers
topic: loyalty-and-wallets
asks: Our loyalty provider's members earn on every sale and spend their balance at the till
status: ready-with-limits
door: outside-app
blocked-by: -
recipe: recipes/loyalty_provider.md
sample: samples/s22_customer_loyalty
request: -
app: none
verified: read 2026-10-22 in the event feed, wallet and capture recipes and contracts · the three together not run; the listed app read 2026-12-22 in the App library's Customer-owned loyalty card (1.2.0); airline limit added 2026-11-22, not run
---
## What you build
**Our listed app earns, it does not spend.** Customer-owned loyalty links the retailer's own loyalty system by its https address and key: it reads the member's loyalty points and sends each sale's cash back, and what a return takes back. It does not let members spend at the till; for that, build the wallet below.

**A provider with another interface needs your outside app** between iVendNext and the provider: earning from the event feed, spending through the wallet, and a one-time code where the provider asks for one. The provider's account and keys stay on your server.

## Limits
- The three together are not run against a provider.
- An airline's frequent-flyer miles are a provider like any other: the member's number is a sale detail or the code field, and the airline decides whether members may spend with a retailer. Not run.
- A sale earns seconds after it books, not inside it.
- The wallet is online only: an offline till does not offer it.
- Going live needs a CERTIFIED conformance report: ask CitiXsys first (the wallet recipe, *Certification*).

## Tell the customer
Every booked sale of a member earns in your provider's programme. With the wallet built, members spend their balance at any till that is online.
