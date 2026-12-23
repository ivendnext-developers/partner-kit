# A price list worked out from another price list

A retailer wants one price list to follow another: the selling list is one and a half times the buying list, or the wholesale list is nine tenths of the retail list, and when the source price changes, the derived price changes with it and stays in sync. iVendNext's price list has no formula, and a selling pricing rule is the wrong tool (it is a promotion, chapter 4). This recipe builds it as **an outside app on the event feed** that writes the derived list's item prices. It is for an iVendNext developer who has made an outside app before ([the event feed](event_feed.md)).

**Reference implementation:** `samples/s26_derived_prices/` (*Derived price lists*).

**When to use it.** A list that is a fixed multiple of another, plus an optional amount, rounded the way the retailer prices. Not for a price that depends on the customer, the quantity or the day: those are promotions and pricing rules.

**Who needs a licence** for *Derived price lists*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Keep the formula in the retailer's iVendNext. The record type that your manifest adds keeps one rule for each derived list (below). The retailer edits it in Desk; your service reads every rule at each pass.
2. **Follow Item Price on the feed** ([recipe](event_feed.md)). iVendNext's feed registration follows **Item Price**. An event carries the price's name and nothing else. One saved price writes several events (`item_price.after_insert`, `.on_update`, `.on_change`), so take a page of events, read the rows they name once, and write only when the target is wrong.
   **Never open a price by its own address.** The feed also announces prices made for one customer, one supplier or one lot. Ask the *Item Price* list for the names on the page, with a filter: *Customer*, *Supplier* and *Batch No* not set. The site then leaves those rows out, and no customer's price reaches your service. If you read a row and then drop it, it has already left the retailer. A name that does not come back was deleted, or is for one of those now: either way it is no source.
3. Work the price out in **decimal arithmetic**. Use `rate = round(source × factor + offset)`, rounded to the rule's step (0.01, 0.05, 0.5 or 1) in its direction (nearest, half up; up; down). Then keep it at or above the rule's minimum price (*never below*), at the rule's decimal places. The decimal places are the retailer's currency precision. iVendNext sizes every price from that system-wide setting, and your service's user may not be able to read it, so the rule carries it. Never use binary floating point: 66.67 × 1.5 is 100.005, which rounds to 100.01, but a float rounds it to 100.00.
4. **Stamp what you write.** The target row your service makes carries `PP-DPL ⟨rule⟩ ⟨source row⟩` in its *note*. Find the row by that stamp before every write: a replayed event updates the same row, and an unchanged price is not written at all.
5. **Never overwrite a person's price.** A row on the target list without your stamp is a person's price, and so is a stamped row that someone other than your service changed last (its *modified by*), or a person's copy of one. The till takes the price with the newest start, so end a row of your own that starts after theirs and would sell in its place, and name the item on the rule. When theirs has an end date, write yours ahead, from the day after it: the site then changes over at its own midnight, whatever your service's clock says. When theirs is deleted, work the item out again. A stamped row that nobody else changed is yours, whichever of your rules made it. Find your row by its stamp alone, so that when someone corrects the source's item or unit your row moves with it.
6. **Carry a change down a chain yourself.** The writes your service makes send no event back to it (the feed's contract), so after writing list B, apply the rules whose source is B. Refuse a rule that would close a loop, and two rules writing one list.
7. **Read the items saved since your last pass**, when a rule may name an item group: an item moved to another group has another rule, and no price event says so. Ask for *Item* with *modified* after the newest one you have read, less ten minutes (an item saved in a long import carries the time it was saved, not the time it was committed). This needs only the role's read on Item. The feed can follow *Item* too, but an update may not add a record type to a feed that customers already have.
8. When a source price is deleted, end its rows. **Never delete them.** A source price made for one customer, supplier or batch is no longer a source either. The feed sends `item_price.deleted` (read on a sandbox, 2026-10-16). Give each row made from that source an end date of yesterday (*valid upto*), moving its *valid from* back when it is later, and carry the end date down the chain.
9. **A price no rule makes any more** (its item's new group has no rule, or its rule was switched off, deleted or given other lists): end it when the item has another price on that list for the same days, in the same unit. When it is the item's only price there, leave it and name it on the rule: a till with no price for an item sells it at 0. A rule that cannot run is another matter: leave its items alone until it is put right, and never let a wider rule take them.
10. **Expect a refusal.** The site refuses a second price of one item, list, unit and packing unit that starts on the same day, whether or not the first has ended. Write over your own row that holds the day; where a person's ended price holds it, start yours the day after theirs ended, and when two costs would then start on one day, write the newer one's alone. When a price is refused all the same (its unit was taken off the item, for example), name the item on the rule, go on to the next, and try it again the next day.
11. Work every price out again when a rule is new, changes, or is switched on again. Keep a fingerprint of each rule's numbers **with a mark**: when the numbers differ from the last ones you worked with, make a new mark and save it before you write a price, and drop it while the rule is off. Page through the source list, saving the page cursor under that mark after each page, so a crash resumes where it stopped. A fingerprint alone is not enough: when someone types a factor wrong and puts it right a minute later, the numbers are the old ones again, and a service that compares only those leaves the prices it has already written at the wrong figure. If several copies of your service may run, keep the marks where every copy reads them (S26's `Marks`, in the table of connected retailers), not in a copy's own folder. Read the rules again between pages, and stop when one was edited.
12. **Reconcile every night, read-only.** Compare every target price with its source. List a missing price, a wrong price, and a row that still sells after its source is gone, and list every person's price separately. The reconcile never changes anything: a difference in price is a person's decision.

### The rule

Each rule is one record for a derived list and an item group, of your record type `⟨PREFIX⟩ Rule`. Its name is a short name, which the service writes in each price's note. A rule has these fields:

- enabled;
- the source price list and the target price list;
- the item group (blank means every item; the nearest group's rule wins);
- the factor, and an amount added after it (it may be below 0);
- round to (0.01, 0.05, 0.5, 1) and rounding (nearest, up, down);
- never below (the minimum price);
- decimal places (the retailer's currency precision, 2 by default).

The service refuses and reports three kinds of rule: a rule whose lists are in two currencies, a rule whose step or minimum is finer than its decimal places, and a rule whose target another rule writes for the same item group. It says why in the rule's *What the service says* field. The same field names the items whose price it kept as set by hand, no longer works out, ended, or could not write, ten names of each at most.

![A derived price rule in Desk: from the supplier cost list to the retail list, for power tools, 1.5 times the cost, rounded up to the next 1](../samples/s26_derived_prices/screenshots/01_a_rule_by_item_group.png)

## What iVendNext needs from you

- **The role's rights:** read on Price List, Item and Item Group; read, create and write on Item Price ([the integration user recipe](integration_user.md)). Say what they reach: the key can change **any** item price in the retailer's iVendNext.
- **A separate user for the app** on the feed registration (from POS version 2.1.0.667 the install makes it, `<app>@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it), and names it; the manifest's `role_rights` give its role the rights above from 2.1.0.691, so the administrator gives none). A key registered to two applications is refused.
- **The rule filled in and enabled**, after the service runs: its first pass writes every target price no person has set. A target list that already has prices keeps them (each is a person's price): to hand an item to the rule, give the price a person set an end date of today (yours takes over tomorrow, with no gap; deleting it leaves the item with no price until your next pass), or derive into a new list.

## Limits to tell the customer

- **Seconds, not instantly.** The new price arrives seconds after the source is saved (14 seconds on a sandbox, polling every 5; about a minute at worst when the retailer's background worker is busy; [the event feed](event_feed.md)). A sale in those seconds is priced at the old price; a price is never changed after the cashier has seen it.
- **Tills take it at their next sync.** An offline till sells at the list it has.
- **Only the item price rows.** A promotion or a member discount still applies on top, as always.
- **Prices for everyone only.** A price for one customer, one supplier or one batch is not derived, and the service never reads it.
- **One copy of the service at a time per retailer.** Two at work at once can both write a new row before either sees the other's. If you run several copies, let one at a time claim a retailer, as S26's hosted form does.
- **A person's price is kept.** It is never silently replaced; the rule names it, and the retailer decides. An end date, or deleting it, hands the item back to the rule.
- **The decimal places are the rule's.** Set them to the retailer's currency precision.
- **The minimum wins over the step.** A minimum (*never below*) of 4.99 with a step of 1 gives 4.99 when the worked-out price is lower.
- **Following stops** when you switch a rule off, change its lists or uninstall the app. A price the rule made stays at its last value while it is the item's only price on that list, and the rule names it; where the item has another price there, it ends. After an uninstall nothing follows or checks them: end those prices or hand the list to a person.
- **A moved item follows within a pass or two.** An import that moves thousands of items, or a cost file of thousands, is written one price at a time, so the last of five thousand follow some minutes later.
- **The end date is the service's day.** A deleted source ends its rows from yesterday by the service's clock, not the store's.

## Tell the customer

Before you build, settle these points with the retailer in writing: the formula (factor and amount), the rounding step and direction, the minimum price, and who may overwrite a derived price manually. A person's price is kept until they remove it.

## Technical notes

- Proven on a sandbox site (2026-10-16, POS 2.0.0.648, `samples/s26_derived_prices/README.md`): install, a 1.5× rule, a source change followed in 14.2 seconds, the retailer's pricer (`ivendnext_mpos.api.v1.get_item_details`, its `args` sent as JSON text) returning the new price, a repeated event writing nothing, both kinds of person's price kept, a deleted source ending its row in 15.3 seconds, the nightly reconcile reading 0, and the uninstall leaving the site as found. A second run after the review (manifest 0.1.1): a change in 12.6 seconds, an ended person's price not blocking, a source moved to another item moving its made row, reconcile 0.
- The service reads which user it is once a pass (`ivendnext_mpos.api.v1.get_logged_user`); everything else is the record API (`/api/resource/…`).
