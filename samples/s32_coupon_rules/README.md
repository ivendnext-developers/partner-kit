# S32: Coupon rules

This sample is a check before payment for coupons. The retailer adds rules to their coupons, and the check runs when the cashier presses **Checkout**. The retailer writes one rule record for each coupon in Desk. Each rule is off until the retailer ticks or sets it:

- first purchase only;
- only for customers in one group;
- a sale of a set amount, before its discounts, for each use.

When a rule fails, the till refuses with *"This sale can't be paid"* and says why. The cashier removes the coupon, or adds the new customer, and taps **Checkout** again. The check never refuses a coupon that has no rule.

![A rule with Sale needed for each use set to 50.00](screenshots/coupon-rules-sale-needed-rule.png)

**Industries:** Electronics and phones, Fashion and footwear, Pharmacy

## Start from it

```bash
ivn new acme_coupons --from s32
```

## What to change

What a partner usually changes:

- **The rules:** `on_check` in `coupons.py`, and `rules_of`, which reads the retailer's rule records.
- **The rule's fields:** the record type `PP CPN Rule` in `manifest.json`, one for each coupon, named after the coupon. Desk shows it as *Coupon rule* through the manifest's `translations` block.
- **The words the cashier reads:** the messages in `coupons.py`. Each message ends with what the cashier does next, and `coupons.py` names each next step once at the top (`IN_GROUP`, `ADD_CUSTOMER`, `NEW_CUSTOMER`, `ADD_TO_SALE`, `ON_REFUND`, `ON_REFUND_MANY`). The tests check each refusal's facts, not its sentence: its next step, the coupon, the group, the amounts in order, and that the whole refusal fits in the till's 140 characters. So a new wording keeps the tests green. The till shows 140 characters at most, and the coupon, the group and the amounts take part of them. So keep each next step to about 40 characters, as they are now (35 to 43). If a wording is too long, the tests turn red with a message. The message names the word to shorten and how many characters its refusal leaves for it.
- **The app's id:** `IVN_LIBRARY_APP` in `app.json`.
- **If the service is down:** the sale goes on with its coupon, and *Sales to review* lists it. A retailer who must never give a restricted coupon during an outage sets *When the service is down* to refuse on the check's record. The same setting decides while the app has no key that the site takes: the service answers 403, never a refusal of its own. A sale with no coupon needs no key and goes on. For an app that CitiXsys hosts, **Test connection** on the check's record then tells the administrator to press **Connect again**. On your own server, correct `IVN_SHOP_KEY`.

More: the [recipe](../../recipes/coupon_rules.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the managers who set it up.

**The customer sets:** a *Coupon rule* (`PP CPN Rule`) for each coupon to restrict, and the customer group a coupon is for.

The app's feed (the Registered Application *PP CPN Rules*, shown as *Coupon rules feed*) is the app's door to the site. It gives the app its user and key. The app reads no events from the feed (its manifest marks the feed `"reads_events": false`), so a connection test that shows *Last read: never* is expected.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- In Desk, write a rule for a coupon: First purchase only.
- Use that coupon for a customer who has bought before; the till stops it at Pay.
- Close the till day when you are done.

## Versions

### 1.3.0

- **When the site refuses the app's key, the retailer's own setting decides.** With the key withdrawn, the app's user switched off or a right taken away, the service refused every sale with a coupon itself, so *When the service is down* could not let one go on. It now answers 403, before the key arrives too, and the site treats that as the service being down. ⚠ With the setting that the manifest ships (the sale goes on, flagged), a coupon is then given unchecked until somebody presses **Connect again**: *Sales to review* lists each one.
- **Test connection** passes only where a sale could be judged: it reads the rules, and the sales of a customer that nobody has. Before, it passed with a refused key.
- The service alone: in a copy, take `service/app.py` and `tests/` again, with the app's own `tests/test_app.py`. The manifest is unchanged (0.3.4).

### 1.2.7

- **A customer who canceled their first order keeps the first-purchase coupon.** A canceled order stays a submitted document at the till, so *First purchase only* counted it as a purchase, and refused the coupon when the order was placed again. The same went for a layaway plan canceled and paid back, and for money paid in on an account with nothing bought. An order counts while it stands: a changed order once, and an order with one line canceled still. A sale returned whole counts, as before; so does a layaway plan that the store forfeits, since nothing at the till cancels its order.
- The service alone changed: in a copy, take `coupons.py` and `service/app.py` again.

### 1.2.6

- **A new customer can change their first order and keep the coupon, from release 27.1.0.** *First purchase only* counted the customer's own order as an earlier purchase, so any change to it was refused. The till now names the order that a change replaces (`changes_order`). The check then reads the customer's oldest sales: the order must be their first, whatever they bought since. A change to a second order is refused as before.
- A site on release 26.12.0 is answered as before. The service alone changed: in a copy, take `coupons.py` and `service/app.py` again.

### 1.2.5

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 1.2.4

- The README says how long the cashier's next steps may be: the till shows 140 characters at most, so keep each to about 40, as they are now. If a wording is too long, the tests turn red with a message. The message names the word to shorten in `coupons.py` and how many characters its refusal leaves for it, or says that the refusal left out the coupon's name to fit. No service, rule or manifest change (manifest 0.3.3).

### 1.2.3

- The check now judges *Sale needed for each use* on the sale before its line discounts, so a coupon no longer counts against its minimum. A $5.00 coupon that needs $30.00 is accepted on a $33.63 sale, where 1.2.2 refused it at *this sale is USD 28.65*. A promotion's free or two-for-one article and a discount on the whole sale still reduce the figure. The check adds a cashier's line discount back, with the coupon's discount, because the till never sends the check a coupon's amount. Tax stays in, and the check does not add back the tax that a discount took off. The refusal says *before discounts* and names that figure.

### 1.2.2

- Desk shows the rules as *Coupon rule* (and the feed as *Coupon rules feed*) through the manifest's `translations` block. No name changed: installed rules keep theirs.
- The tests check each refusal's facts, not its sentence: a partner who rewords what the cashier reads keeps them green. Each next step is named once in `coupons.py`, and the tests check that each refusal ends with the right one. The cashier's words are unchanged.
- The README says the feed reads no events, so *Last read: never* on a connection test is expected.

### 1.2.1

- The refusal says *cannot read your site*, and the manifest's Registered Application line says *your rule records*, where both said *shop*. No logic changed.

### 1.2.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.1.0

- A rule can ask for a sale of a set amount for each coupon used; the till refuses a smaller sale at Pay.
- The service reads the rules with every field, so it still answers retailers on the earlier version.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

### 1.0.0

- First version in the kit: a coupon for a first purchase only, or for one customer group.
