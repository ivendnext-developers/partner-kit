# S32: Coupon rules

This sample is a check before payment for coupons. The retailer adds rules to their coupons, and the check runs when the cashier presses **Checkout**. The retailer writes one rule record for each coupon in Desk. Each rule is off until the retailer ticks or sets it:

- first purchase only;
- only for customers in one group;
- only for the customers of a segment, a list of the app *Customer segments* ([S79](../s79_customer_segments/README.md)): a code the retailer mails works for that list only;
- once for each customer, at any store;
- a sale of a set amount, before its discounts, for each use.

When a rule fails, the till refuses with *"This sale can't be paid"* and says why. The cashier removes the coupon, or adds the customer, and taps **Checkout** again. With a customer on the sale, the till asks as soon as the coupon is entered; from release 27.1.0 it asks then without a customer too, and a coupon that is refused stays off the sale. For a rule that needs a sale of a set amount, ring the goods first and then the coupon. The check never refuses a coupon that has no rule.

![A rule with Sale needed for each use set to 50.00](screenshots/coupon-rules-sale-needed-rule.png)

**Industries:** Electronics and phones, Fashion and footwear, Pharmacy

## Start from it

```bash
ivn new acme_coupons --from s32
```

## What to change

What a partner usually changes:

- **The rules:** `on_check` in `coupons.py`, and `rules_of`, which reads the retailer's rule records.
- **The rule's fields:** the record type `PP CPN Rule` in `manifest.json`, one for each coupon, found by its coupon. Desk shows it as *Coupon rule* through the manifest's `translations` block.
- **The words the cashier reads:** the messages in `coupons.py`. Each message ends with what the cashier does next, and `coupons.py` names each next step once at the top (`IN_GROUP`, `ADD_CUSTOMER`, `NEW_CUSTOMER`, `ADD_TO_SALE`, `ON_REFUND`, `ON_REFUND_MANY`, `SENT_TO`, `USED`, `TELL_OFFICE`). The tests check each refusal's facts, not its sentence: its next step, the coupon, the group, the amounts in order, and that the whole refusal fits in the till's 140 characters. So a new wording keeps the tests green. The till shows 140 characters at most, and the coupon, the group and the amounts take part of them. So keep each next step to about 40 characters, as they are now (30 to 46). If a wording is too long, the tests turn red with a message. The message names the word to shorten and how many characters its refusal leaves for it.
- **The app's id:** `IVN_LIBRARY_APP` in `app.json`.
- **If the service is down:** the sale goes on with its coupon, and *Sales to review* lists it. A retailer who must never give a restricted coupon during an outage sets *When the service is down* to refuse on the check's record. The same setting decides while the app has no key that the site takes: the service answers 403, never a refusal of its own. A sale with no coupon needs no key and goes on. For an app that CitiXsys hosts, **Test connection** on the check's record then tells the administrator to press **Connect again**. On your own server, correct `IVN_SHOP_KEY`.

More: the [recipe](../../recipes/coupon_rules.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the managers who set it up.

**The customer sets:** a *Coupon rule* (`PP CPN Rule`) for each coupon to restrict, and the customer group or the segment a coupon is for.

**For a segment's coupon,** in this order:

1. Install *Customer segments*. In **Role Permissions Manager**, choose *Segment member* and give the role **PP CPN Integration** (*Coupon rules service*) **Read**. The package cannot give it: a site may not have the record type. Without it **Test connection** fails, in the site's own words about the secret or *Connect again*.
2. Make the list and activate it. On the day the code goes out, **Pause** it, and only then export its members: while it is Active, customers join and leave it, and one who left is refused the code they were sent.
3. Make the coupon an amount off. A till that is offline takes a percentage coupon unchecked where *Take Coupons Offline* is on.
4. On the rule, type the segment's name, tick *Once for each customer* if each may use it once, save, and press **Check the list**: it says how many customers can use the coupon, or what to put right. A *System Manager* sees the button, and a *Sales Manager* once the retailer gives that role rights on *Coupon rule*. Another role needs those rights and a row on the button's **Retail Desk Action** record.

`CPN_SEGMENT_PREFIX` names the segments app the retailers installed: `IVENDNEXT SEG`, the App library's, unless you set another (`PP SEG` for the kit's S79). On your own server, set `IVN_LIST_SECRET` for the button (the secret `pp_cpn:sub:list` that the install hands back); without it the button alone does not answer.

The app's feed (the Registered Application *PP CPN Rules*, shown as *Coupon rules feed*) is the app's door to the site. It gives the app its user and key. The app reads no events from the feed (its manifest marks the feed `"reads_events": false`), so a connection test that shows *Last read: never* is expected.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- In Desk, write a rule for a coupon: First purchase only.
- Use that coupon for a customer who has bought before; the till refuses it as you enter it.
- Write a rule with *Once for each customer* for another coupon, and use it twice for one customer; the till stops the second.
- Close the till day when you are done.

## Versions

### 1.5.1

- **A rule stays with its coupon when the coupon is renamed in Desk.** iVendNext moves the rule's *Coupon* to the new name and leaves the rule's own name. A record type named by a field (`"autoname": "field:coupon"`) writes its own name back into that field at each save, so the first save after a rename pointed the rule at a coupon that no longer existed, and anybody could use the coupon, with no word to anyone. A property setter in the manifest now names each new rule by a number (`format:RULE-{#####}`), and `title_field` heads it with its coupon. Rules that a site already has keep their names.
- **Put right a rule that was lost:** its *Coupon* names one that is gone. After the update, open it, pick the coupon and save.
- The manifest alone (manifest 0.4.2): the service is unchanged. In a copy, take the title and the property setter, and never read a rule by its record name.

### 1.5.0

- **A coupon no longer counts against its own minimum where tax is added on top of the prices.** The check added the line discounts back to the total without the tax they took off. An article of 47.00 with 8% tax comes to 50.76; with a coupon of 15.00, a rule of 50.00 refused it at *this sale is USD 49.56*. `with_tax` in `coupons.py` now brings that tax back at the sale's own rate. Prices with the tax in them are answered as before.
- The check is sent one tax for the whole sale, and a delivery charge or a bottle deposit is in it. Where a sale mixes rates or has such a charge, and the tax is added on top, the figure can be a little off: the coupon's tax comes back at the sale's average.
- **The help under *Once for each customer* says whose use a sale with no name is:** the store's own walk-in customer's, so once in each store that has its own.
- Manifest 0.4.1: the help under two fields. No new right. In a copy, take `coupons.py`, `tests/` and `manifest.json` again.

### 1.4.0

- **Only for the customers of this segment.** A rule can name a *Customer segment*; the check then lets the coupon through only for a customer on that list. The service asks how many *Segment member* records match, never for a member, and the cashier never reads the segment's name.
- **Once for each customer.** Refused when an earlier sale or order of the customer carries the coupon, at any store. An order is one use however it is changed, and none once it is canceled; a sale returned whole still counts.
- **A refusal stands whatever else could not be read.** A code used before is refused although the app has no *Read* on *Segment member* yet; only a coupon with nothing against it follows the retailer's *When the service is down*.
- A change to an order is not judged again on these two rules, from release 27.1.0. On release 26.12.0 every change to an order that carries a once-each code is refused: cancel the order and place it again.
- **Check the list,** a button on a rule in Desk, says how many customers the segment holds, or what to put right. It is a service of its own: a site that updates is asked to agree to it, and the check, its consent and its settings stay as they are.
- The app's menu and its role have plain names: *Coupon rules* and *Coupon rules service*.
- Manifest 0.4.0. No new right in the package. A retailer on an earlier version is answered as before.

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
