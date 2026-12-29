# Customers by store

This recipe sets at which stores each customer group may buy. A till puts any customer on any store's sale. Retailers ask for less:

- **account customers** buy only at the store that has their account;
- **a trade group** buys only at the trade counters;
- **staff** buy only at the staff store.

Your service adds that rule from outside iVendNext, through the capture on customer select. The retailer writes one rule per customer group in Desk, and your service answers each pick of a customer with *on the sale* or *off it, and why*. The retailer's server then stops every way of taking payment until your service has let that customer on. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s47_customers_by_store/` (*Customers by store*).

**When to use it.** Use it when who the customer is decides where they may buy. A rule about the till alone (this till sells to trade only) still needs a customer to judge, so it uses this recipe too: the place is the till's POS Profile.

**Who needs a licence** for *Customers by store*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the cashier sees

- A customer the rule lets buy here: on the sale, nothing shown.
- A customer it does not: *"This customer can't be on this sale"*, your sentence and *"Sell without a customer, or pick another one."*, then back to the transaction without the customer.
- A customer put on a sale without a pick (an answer lost, a sale picked up hours later): at payment, *"This customer has not been checked. Pick them again, or sell without a customer."*
- The store's walk-in customer: never asked.

![At Store 1 on a demo site: a customer whose group buys at Store 2 only, taken off the sale with the rule's words](../samples/s47_customers_by_store/screenshots/04_refused.png)

![A customer in a group whose rule allows this store stays on the sale](../samples/s47_customers_by_store/screenshots/05_allowed.png)

## Rules

1. Declare the rule record and the capture in **your manifest** (`samples/s47_customers_by_store/manifest.json`):
   - a record type `<PREFIX> Rule`, one record per customer group (a **Link** to *Customer Group*, unique): *Switched on*, the places (a **Table** of `<PREFIX> Rule Place`, not required: Desk drops a row left blank, so a rule with no row is how a retailer stops a group; each row a **Link** to *Warehouse* named *Store*, never a warehouse group, and a **Link** to *POS Profile*, neither required) and the cashier's words (a **Data** field of at most 120 characters). Give **System Manager** the rights to edit it and your integration role **read only**; name the role `<PREFIX> Integration`, so the install makes it. Number the records and head them with their group (`"title_field": "customer_group"`, and in `property_setters` an `autoname` of `format:RULE-{#####}`; in the sample the type still says `field:customer_group`, because an update cannot change what a type was first installed with, and the setter wins), and find a rule by its *Customer Group*, never by its name: a record type named by a field writes its own name back into that field at each save, so after a retailer renames a group, the next save would take the rule off it;
   - one `capture` subscription with `"settings": {"event": "customer_select"}` at your service's address, and that address alone in `allowed_urls`;
   - a feed registration, one per app, with no user named (its description at most 140 characters, the limit iVendNext's install keeps): from POS version 2.1.0.667 the install makes a separate user for your app, `<app>@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it), and names it, and the retailer's site hands that user's key to your hosted service after the install or an update (*Connect again* only if the site could not reach the app, or a key was lost or changed);
   - a help address on the rule record type (a `documentation` property setter).

2. Choose what happens when your service is down. Customers by store declares `allow_and_flag`: an outage never stops a retailer from selling. The customer stays on, and iVendNext flags the sale on *Sales to review*. A retailer who must never sell to a customer outside their stores changes their subscription to `refuse`, once the site has handed your service its user's key. Every pick of a customer then waits on your service. A key withdrawn or a user disabled (401 or 403) also means your service cannot read iVendNext: log it apart from an outage.

3. Check every call with **the capture's secret** (`<app>:sub:<key>`; the sample's key is `on_select`), and refuse a timestamp more than five minutes from yours.

4. Read the retailer's rules and group tree **at the same time**, with your integration user's key, and keep them a minute (a rule changed, or a group made, reaches you within that minute): `GET /api/resource/<PREFIX> Rule` with `fields` `["name","customer_group","words","places.store","places.pos_profile"]` (iVendNext answers one row per place), `filters` `[["enabled","=",1]]` and `limit_page_length` 0; and `GET /api/resource/Customer Group` with `["name","lft","rgt"]`. Each read has a separate timeout, so two reads in a row could take longer than the select's 3 seconds. iVendNext gives your role a plain **read on Customer Group**; the role already has the rule records that your app adds. If either read fails, answer 503 (the down answer applies), never a decision on half the rules. You never need the customer record: the call carries `customer.customer_group`, which the retailer's server reads from the record.

5. **Find the rule that decides.** Use the rule of the customer's group. If it has none, use the nearest group above it with a rule: the groups whose span contains the group's (`lft` below and `rgt` above), the innermost first. With no rule up the tree, allow. One rule decides, whole: a group's rule replaces the rules above it. Answer iVendNext by that one rule.

6. **Match the place on each side it fills.** A row with a store alone names every till at that store (`context.store`, the warehouse of the till's POS Profile); a row with a POS Profile alone names its tills (`context.pos_profile`); a row with both matches only when that POS Profile's store is that store. Any row that names this till: `{"verdict":"allow"}`. None: `{"verdict":"refuse","reason":"…"}`, a plain reason of 1 to 140 characters. A rule with no place names nowhere: refuse, never allow. If the tree you kept does not know the customer's group while iVendNext has rules, answer 503 and drop what you kept, so that the next pick reads iVendNext again (a group made within the minute, or a tree read cut short). Never allow past a rule further up.

7. **Check the tills it asks at.** The capture asks only at the POS Profiles its subscription answers: with none chosen, every one. A POS Profile left off a list never asks, and every customer buys there.

8. **Say what the pass covers.** The retailer's server records your *allow* for the cashier, the customer and the POS Profile, for twelve hours or until a booking uses it; your *refuse* withdraws an earlier one. A POS Profile has one store, so the pass never carries to another store (unless the retailer changes the POS Profile's store within those twelve hours).

## Limits

- Only the till asks: nobody asks about a sales order or invoice made in iVendNext Desk. A document check (`recipes/document_check.md`) can stop those.
- What the customer already has is not a new pick, and the till does not stop it: a layaway plan's later payment and its settlement, an order's balance, a payment on their account.
- While any customer-add app is switched on for a POS Profile, a customer the cashier added in the last ten minutes goes on the sale without your service being asked, whatever group the cashier gave them.
- One app answers each capture event on a POS Profile: this one takes *customer select* there.
- Offline, the till does not call your service: the down answer applies, and a sale paid offline books when it syncs and is flagged.
- There is one rule per customer group. For a rule for one customer, put that customer in a group alone.

## See also

- [Capture: a value at the scan, a code for a customer](capture.md): the capture's events, its answers and its code check.
- [Payment method rules](payment_method_rules.md): the same rule records and group tree, at Pay.
- The capture's page, `contracts/pages/partner_capture.md`: the select's context, the pass and the down answers.
