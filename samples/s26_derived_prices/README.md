# S26: Derived price lists

This app works out one price list from another and keeps the two in sync. For example, the selling list is 1.5 times the buying list, or the wholesale list is 0.9 of the retail list. A rule may name an item group, so dairy takes one mark-up and bakery another on the same list. When someone changes a price on the source list, the app changes the derived price within seconds. Nothing changes at the till: the cashier sells at the list's price as before. The app keeps and lists a price that a person set on the target list, and never overwrites it. When someone deletes a source price, the app ends its derived price from yesterday. A rule's target list can be another rule's source list.

![A derived price rule in Desk, as the App library's copy shows it: from the cost list to the shelf list, every item, 1.65 times the cost, rounded up to the next 1](screenshots/01_a_rule_by_item_group.png)

**Industries:** every industry

## Start from it

```bash
ivn new acme_prices --from s26
```

## What to change

What a partner usually changes:

- the rule's numbers, on the `PP DPL Rule` record type in `manifest.json`: `factor`, `offset`, `rounding_step`, `rounding`, `floor`, `decimal_places`, and `item_group`;
- which rule prices an item, in `prices.py` (`pick`: the rule of the nearest item group, starting with the item's group and then each parent group; a rule with no group prices the rest);
- the formula and its rounding, in `prices.py` (source × factor + amount, rounded to the step, never below the minimum, `floor`);
- how the service follows the feed and writes prices, in `sync.py`.

More: the [recipe](../../recipes/derived_price_lists.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets:** the rules (the source and target lists, the item group, the factor and the rest) and the decimal places to match its currency. One target list has one rule for each item group, and at most one with no group. The install and the manifest set the rights of the role **PP DPL Integration**; the retailer does not. The install gives it read on Item Price, the record type the feed follows, and `role_rights` give read on Price List, Item and Item Group and create and write on Item Price. With these rights the app's key can change any item price, so only the app's user has the role. **Needs POS build `2.1.0.691` or later:** on an earlier site, the install warns that `role_rights` is unknown and skips it. It then gives the feed's user no read right, so the events wait. The service's log names the record type that the site refused to let it read (`ivn logs`).

## Run it

```bash
ivn check
ivn try
```

The service runs on your server with the integration user's key in the environment: `sync.py run --base <site> --state state/dpl.sqlite --watch 5`, and `sync.py reconcile` reads every target price against its source and changes nothing.

**Hosted, for many retailers:** `service/app.py` with `app.json` is the same service as a function that runs a pass every minute. Each retailer's site connects automatically at install and hands over the key of the app's user (the app template's handshake). Each pass reads the rules and follows the feed first, so a price changed now never waits for a backfill. It then works out any new rule, or any rule whose numbers changed, over its whole source list. It writes each rule's *What the service says*, as `sync.py run` does for one site. Set `IVN_LIBRARY_APP`, `DPL_PREFIX` (your prefix) and `PP_STATE`. A backfill reads a page of the source list, then that page's target rows in one read, so a list of 30,000 items takes a few hundred reads. The App library's *Derived price lists* is this sample, hosted.

## Try it at the till

- Try installs the rule list but does not run the service. On the tried site, make a separate user for yourself and give it your app's role ending *Integration* (your prefix, then Integration). Press *Generate Keys* on that user, not on the app's user, whose key belongs to the hosted part. Then run the service from `service/dpl/` in the app you made, as [Run it](#run-it) says. Set `DPL_KEY` and `DPL_SECRET` to that key, and `--base https://<the tried site>`.
- In Desk, open your app's rule list (its name starts with your prefix and ends in *Rule*), make a rule from one price list to another and tick *Enabled*. Change an item's price on the source list: its derived price on the target list changes within seconds.

At the bottom of each rule, *What the service says*:

![What the service says: Running, worked out over the whole list](screenshots/02_what_the_service_says.png)

## Versions

### 0.3.0

- The rule's *Decimal places* label says *your currency's* (the walk on a demo site).

- **A rule may name an item group** (`item_group`). The group's items, including those in its sub-groups, take that rule. For each item, the rule of the nearest group wins, and a rule with no group prices every other item. One target list has one rule for each item group. The app refuses both of two rules for the same list and group, as it refused two rules for one list before. When an item moves to another group, the new group's rule works out its price at the next change of its source price, on the same row, because the feed follows prices, not items. In the same way, the app takes over a row that a rule made before someone switched the rule off or deleted it. It never keeps such a row as a person's price. The app's role reads Item and Item Group (`role_rights`).
- A backfill now reads each page's target rows and stamps in one read each, not two reads for each row. The writes are the same, and a test runs both.
- **Each rule says what the service did** (`service_note`, *What the service says*, read only). It says why a rule does not run: two rules for one list and group, a loop, or two currencies. After the app works out a rule over its whole list, the note lists the prices that the app kept because a person set them manually. The app's role may write a rule only for this note.
- A stamp names its whole rule: *Retail* never counts *Retail Dairy*'s rows.
- **The hosted form:** `service/app.py` and `app.json`, a function that runs a pass every minute for many retailers.

### 0.2.3

- *Try it at the till* names the rule list as your app has it (your prefix, ending in *Rule*), never the sample's `PP` name, which a tried or published app does not have. Words only.

### 0.2.2

- *Try it at the till* names the role as your app has it (your prefix, then Integration), never the sample's name, and points at *Run it* for the command. Words only.

### 0.2.1

- *Try it at the till* says Try does not run this part, gives the one command that runs it against the tried site, and what you then see. Words only; no service or rule changes.

### 0.2.0

- The role's rights move into the manifest (`role_rights`), and the install gives the feed's user its read on Item Price, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 0.1.1

- First version in the kit: a price list worked out from another and kept in sync.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
