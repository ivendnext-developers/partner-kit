# S26 — Derived price lists (a price list worked out from another, kept in step)

One price list worked out from another: the selling list is 1.5 times the buying list, or the wholesale list is 0.9 of the retail list. A rule may name an item group, so dairy takes one mark-up and bakery another on the same list. When someone changes a price on the source list, the app changes the derived price within seconds. Nothing changes at the till: the cashier sells at the list's price as before. A price a person set on the target list is kept and listed, never overwritten. A deleted source price ends its derived price from yesterday, and a rule's target can be another rule's source.

![A derived price rule in Desk, as the App library's copy shows it: from the cost list to the shelf list, every item, 1.65 times the cost, rounded up to the next 1](screenshots/01_a_rule_by_item_group.png)

**Industries:** every industry

## Start from it

```bash
ivn new acme_prices --from s26
```

## What to change

What a partner usually changes:

- the rule's numbers, on the `PP DPL Rule` record type in `manifest.json`: `factor`, `offset`, `rounding_step`, `rounding`, `floor`, `decimal_places`, and `item_group`;
- which rule prices an item, in `prices.py` (`pick`: the nearest item group's rule, its own group first, then each parent; a rule with no group prices the rest);
- the formula and its rounding, in `prices.py` (source × factor + amount, rounded to the step, never below the floor);
- how the service follows the feed and writes prices, in `sync.py`.

More: the [recipe](../../recipes/derived_price_lists.md).

**The customer sets:** the rules (the source and target lists, the item group, the factor and the rest) and the decimal places to match its currency. One target list has one rule for each item group, and at most one with no group. The rights of the role **PP DPL Integration** are the install's and the manifest's, not the retailer's: the install gives it read on Item Price, the record type the feed follows, and `role_rights` give read on Price List, Item and Item Group and create and write on Item Price. With these rights the app's key can change any item price, so only the app's own user holds the role. **Needs POS build `2.1.0.691` or later:** on an earlier site the install warns `role_rights` as unknown and skips it, and gives the feed's user no read, so the events wait; the service's log says which record type was refused (`ivn logs`).

## Run it

```bash
ivn check
ivn try
```

The service runs on your server with the integration user's key in the environment: `sync.py run --base <site> --state state/dpl.sqlite --watch 5`, and `sync.py reconcile` reads every target price against its source and changes nothing.

**Hosted, for many retailers:** `service/app.py` with `app.json` is the same service as a function with a pass a minute: each retailer's site connects itself at install and hands over the app user's key (the app template's handshake); each pass reads the rules, follows the feed first (a price changed now never waits for a backfill), works out any new rule, or one whose numbers changed, over its whole source list, and writes each rule's *What the service says*, as `sync.py run` does for one. Set `IVN_LIBRARY_APP`, `DPL_PREFIX` (your prefix) and `PP_STATE`. A backfill reads a page of the source list, then that page's target rows in one read, so a list of 30,000 items is a few hundred reads. The App library's *Derived price lists* is this sample, hosted.

## Try it at the till

- Try installs the rule list but does not run the service. On the tried site, make a user of your own, give it your app's role ending *Integration* (your prefix, then Integration) and press *Generate Keys* on it (not on the app's own user: its key is the hosted part's). Then run it from `service/dpl/` in the app you made, as [Run it](#run-it) says, with `DPL_KEY` and `DPL_SECRET` that key's and `--base https://<the tried site>`.
- In Desk, open your app's rule list (its name starts with your prefix and ends in *Rule*), make a rule from one price list to another and tick *Enabled*. Change an item's price on the source list: its derived price on the target list changes within seconds.

At the foot of each rule, *What the service says*:

![What the service says: Running, worked out over the whole list](screenshots/02_what_the_service_says.png)

## Versions

### 0.3.0

- The rule's *Decimal places* label says *your currency's* (the walk on a demo site).

- **A rule may name an item group** (`item_group`): its items, its sub-groups' included, take that rule; for each item the nearest group's rule wins, and a rule with no group prices every other item. One target list has one rule for each item group: two rules for one list and group are both refused, as two rules for one list were. When an item moves to another group, its price is worked out by its new group's rule at its next source-price change (the feed follows prices, not items), on the same row. A row a rule since switched off or deleted made is taken over the same way, never held as a person's price. The app's role reads Item and Item Group (`role_rights`).
- A backfill reads each page's target rows and stamps in one read each, not two reads a row; the writes are the same (a test runs both).
- **Each rule says what the service did** (`service_note`, *What the service says*, read only): why a rule does not run (two rules for one list and group, a loop, two currencies), or, after it was worked out over its whole list, the prices it kept as set by hand. The app's role may write a rule for that alone.
- A stamp names its whole rule: *Retail* never counts *Retail Dairy*'s rows.
- **The hosted form:** `service/app.py` and `app.json`, a function with a pass a minute for many retailers.

### 0.2.3

- *Try it at the till* names the rule list as your app has it (your prefix, ending in *Rule*), never the sample's own `PP` name, which a tried or published app does not have. Words only.

### 0.2.2

- *Try it at the till* names the role as your app has it (your prefix, then Integration), never the sample's own name, and points at *Run it* for the command. Words only.

### 0.2.1

- *Try it at the till* says Try does not run this part, gives the one command that runs it against the tried site, and what you then see. Words only; no service or rule changes.

### 0.2.0

- The role's rights move into the manifest (`role_rights`), and the install gives the feed's user its read on Item Price, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 0.1.1

- First version in the kit: a price list worked out from another and kept in step.
- The set-up steps say the install makes the app's own user (POS 2.1.0.667 or later).
