# S22: Customer-owned loyalty (`pp_lyl`)

This sample is for a retailer who runs a loyalty program and sets its tiers, cash back and rules. Your service keeps the rules, outside iVendNext. iVendNext keeps the members, tiers and cash back. Staff see them on iVendNext's screens, and the till shows a member's status on a **Member** key. The sample also carries *Member cash*, for spending the cash back at the till, which has not yet been run on a till (below).

**What is in it:** members, cash back, a till key, a wallet.

**Industries:** Hospitality, Liquor and wine

**When to use it:** the customer owns the rules (you write them in your service), but staff should see the members, tiers and cash back on iVendNext's screens, and the till should show a member's status.

## Start from it

```bash
ivn new acme_loyalty --from s22
```

## What to change

What a partner usually changes:

- **The tiers and rules:** the `records` in `manifest.json`: a customer group and a plan per tier (rank, spend, discount, cash back) and the program's default settings (the return window, and the days of spend that count). The sample has Bronze, Silver from 1,000 and Gold from 2,500. The currency, the walk-in customers and Member cash's payment method differ per retailer, so they stay in `config.json`.
- **What earns:** `earn_base` and `goods_value` in `service/money.py`.
- **The member key's answer:** `service/app.py`.
- **Member cash:** `service/wallet.py` and `wallet_mode_of_payment` in `config.json`, which must be the exact name of the payment method.
- **A loyalty system the chain already runs:** `service/outside.py`, off until you set its address.
- **The records:** the record types and the Member key in `manifest.json`.

More: the [recipe](../../recipes/customer_owned_loyalty.md).

**Who needs a licence:** cashiers need only their till; a Desk user for managers; members none.

**The customer sets:** the tiers and thresholds. `config.json` leaves out a check on goods receipts (`receipt_workflow`, [the recipe](../../recipes/check_by_workflow.md)). So nothing changes when a receiving clerk submits a receipt, until the customer adds the check.

**The app's role needs:** nothing from the retailer's administrator. The install makes the role *PP LYL Integration* and the app's one user, `pp_lyl@integration.example` (or `@integration.invalid` where an install before POS build 2.1.0.769 made it). It gives the role read rights on every record type that the feed follows: Customer, POS Invoice and Purchase Receipt. The manifest's `role_rights` give the rest: write on Customer, and read on Purchase Order and Supplier (the receipt check reads the supplier that a receipt names). The app needs POS build `2.1.0.691` or later. On an earlier site, the install warns that `role_rights` and `records` are unknown and skips them. The feed's user then has no read right, and the events wait: the service's log names the record type that the site refused to let it read (`ivn logs`). Run `python3 apply_config.py prepare` after the install. It only checks that the role exists and, when `config.json` has a receipt check, grants the rights that check needs; it makes no user ([What goes where](../../guide/07_manifests.md#what-goes-where)).

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Choose a member, press Member; the till shows their tier and cash back.
- We have not yet run Member cash on a till. Its set-up is on screens, with the payments team.
- Close the till day when you are done.

## Versions

### 1.3.2

- Desk shows plain names (Customer loyalty plan, Customer loyalty member, Cash back) through the manifest's `translations` block, so a search for *loyalty* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.5.1.

### 1.3.1

- A sale with a total and nothing paid on it earns no cash back. Such a sale is an order placed for another store, and it takes no payment at the till. The sale record that takes the payment earns the cash back. No change to a sale paid in any tender, a gift card included.

### 1.3.0

- The tiers' customer groups and plans, the program's default settings, and the role's rights beyond the feed's reads move into the manifest (`records`, `role_rights`), so the install makes them. `apply_config.py` keeps only what differs for each retailer: each tier's promotion, the receipt check and the switches. The install gives the feed's user its reads, so the retailer's administrator has nothing to grant. Needs POS build `2.1.0.691` or later.

### 1.2.1

- `receipt_workflow` leaves `config.json`. So nothing changes when a receiving clerk submits a receipt until the customer adds the check, and until then the app's user has only a read right on receipts.

### 1.2.0

- We host it on a schedule as a function, paid per call, instead of an always-on container.
- An optional link to a loyalty system that the chain already runs. The Member key shows that system's points and offer, and the app posts each sale's earning to it.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

### 1.1.0

- First version in the kit: loyalty whose logic runs in your service and whose records are kept in iVendNext.
- A member earns cash back on what they bought, so a gift card earns once.
- It serves many retailers. The app keeps each retailer's daily balance rows under the app's name, and tries a daily background task once a day.
