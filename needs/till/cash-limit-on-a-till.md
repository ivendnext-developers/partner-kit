---
id: cash-limit-on-a-till
title: A till that warns, then stops taking cash, when its drawer holds too much
area: till
topic: cash-voids-returns
asks: Warn the cashier when the drawer holds too much cash, and stop cash sales until some is moved to the safe (a cash drop, a skim, a limit on the float)
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: cash-in-cash-out-and-expenses, cash-office, drawer-counted-mid-day
verified: run on a sandbox 2026-12-30 · release 26.12.0 (POS 3.0.0.791): with a lock-out level 60.00 above the drawer, a 3.49 sale paid with a 50.00 note and one paid with a 20.00 note locked the till, though the drawer had gained 6.98; a cash sale was refused and a cash out of 40.00 cleared it. On 2026-12-27, with exact amounts: the warning, the refusal (*This till is over its cash limit.*) and the cash out. Read in the code: the other refusals, and offline
---
## What you build
Settings in iVendNext Desk. On the *POS Shift Profile* the cashier works under, set *Warning Level* and *Lock Out Level* (0 is off). On the cash payment method tick *Affects Tipple Point*, and keep cash the POS Profile's default method. At the warning level the till tells the cashier to ask about moving cash to the safe, and goes on selling. At the lock-out level it refuses cash until a cash out brings the drawer back under it.

## Limits
- Counted as the opening cash, plus cash taken and cash in, less cash out and expenses.
- On release 26.12.0 cash taken is the notes customers hand over, before change: a 20.00 sale paid with a 50.00 note counts 50.00. A till that gives much change warns and locks early, and a cash out may not clear it, because it cannot take more than the drawer really holds. Set both levels high. From release 27.1.0 the change is taken off.
- The check comes before each sale, so the sale that crosses a level goes through.
- At lock-out the other payment methods still pay a sale. An account payment, a layaway payment and an order's balance are refused whatever the method, and so are cash in and an expense. Cash out stays open, with its right or a manager's approval (the card *cash-in-cash-out-and-expenses*).
- Without the tick on the cash method, or with another default method, nothing is checked and nothing says so.
- Only the cashier is told. The X-read board shows each open till's cash; an alert to named people is the card *cash-office*.
- With no connection the levels are not checked (read, not run).

## Tell the customer
While it is connected, each till warns its cashier at a first cash level and refuses cash at a second until enough is moved out. On release 26.12.0 change given is not taken off, so a till can lock early and a cash out may not clear it: set both levels high.
