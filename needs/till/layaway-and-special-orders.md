---
id: layaway-and-special-orders
title: Layaway and special orders, a deposit now and the goods later
area: till
topic: payment
asks: Customers put goods on layaway with a deposit, pay in instalments and take them home when paid, or order goods with a deposit and pay the balance at pickup
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: delivery-or-collection-order-at-the-till
verified: read 2026-12-14 · the help site's *What iVendNext offers* an optical, hardware and electronics chain, and the till's code in the December release, *What's new* for build 2.1.0.785 and the POS train notes for build 2.1.0.801; not run on a site · read 2026-12-18: release 26.12.0's notes and the till's changelog at its tag (which release carries each line)
---
## What you build
Layaway at the till, set up in iVendNext Desk on the Layaway tab of Retail Setting: the minimum deposit, the number of instalments, the cancellation fee and the days after the last due date before a plan is forfeit. The cashier takes the deposit, then each instalment, and the last payment hands the goods over.

A special order, such as glasses from the lab: the till's order takes a deposit of any amount up to the total, and the balance is paid when the customer collects (*Store Pickup*) or the goods are delivered (*Home Delivery*). Each store names its default order plan in Desk (a Fulfillment Plan on its warehouse).

## Limits
- Layaway is on by default: Retail Setting *Layaway Enabled*, the POS Profile's *POS Layaway*, and the cashier's *May Take Layaway* right; switch any off to refuse it. The minimum deposit is 20% when none is set.
- An order needs the cashier's Retail Permission *Order* (off by default) or a manager's approval.
- Both need a named customer and a connection, and an order needs the customer's address. On 26.12.0 an order for a customer with no address is refused: add it first (it can be typed at the till). From release 27.1.0 the till asks for it before any money is taken.
- A layaway payment is one payment, by card, or in cash at a till with a drawer. An order's deposit and balance are cash, card, gift card, cheque or your own payment methods, one or split; never on account, store credit or loyalty points.
- A deposit is the customer's advance, not a sale: no revenue and no stock move until the goods go out.
- A layaway cannot hold an order from another store, a gift card or a quote being converted; a quote converts on its own screen, not as an order.
- From release 27.1.0 a *Not for layaway* tick on an item or an item group keeps it off a layaway (a catalog sync may set it); not run.
- On 26.12.0 do not build a list of overdue instalments on the instalment's status: one paid in Desk still reads as owed until a till opens the plan (read, not run).
- Not run on a site.

## Tell the customer
Customers pay a deposit and instalments at the till and take the goods at the last payment, or order goods with a deposit and pay the balance at pickup; the deposit is held as their advance until then.
