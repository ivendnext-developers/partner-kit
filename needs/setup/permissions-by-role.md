---
id: permissions-by-role
title: Permissions by role
area: setup
topic: roles-and-data-rules
asks: Each role sees and does only what it should
status: ready-with-limits
door: configure
blocked-by: -
recipe: none
sample: none
request: -
related: field-only-some-roles, till-fields-shown-renamed-hidden
verified: run on a sandbox 2026-12-13 · POS 2.1.0.749 · a role made in Desk, given read on one record type at level 0 and at level 1, read back as set, then removed; not run: a user holding the role refused what it lacks, the till's and Handheld's rights · read 2026-12-18: release 26.12.0's notes (the lines marked 26.12.0, not run)
---
## What you build
Roles in iVendNext Desk, each with its rights per record type in the Role Permissions Manager, given to users. At the till and on Handheld, each person's *Retail Permission* sheet ticks what they may do, with their discount and price caps; *Cashier* and *Manager* ship ready.

## Limits
- A Desk field is limited by role with a permission level on the field (Customize Form) and a rule at that level; a till field is shown or hidden with field rules (the card *till-fields-shown-renamed-hidden*).
- The till and Handheld go by the person's sheet, never a role name: two people with one role can hold different rights. A right left off asks for a manager at the till.
- Starter profiles (Cashier, Store Manager, Buyer, Accounts, Stock Controller, Admin) each carry the roles that job needs, so adding a person takes one choice, and a person can hold several; an owner can invite a person by e-mail with a role (release 26.12.0).
- After install, six till rights reach nobody until ticked, a return with no receipt among them: tick them before go-live.

## Tell the customer
Each role sees and changes only the records it needs in iVendNext Desk, and each person's till rights, discount caps included, are ticked on their own permission sheet.
