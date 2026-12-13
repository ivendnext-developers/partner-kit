# A coupon or promotion for a parent item group

A retailer sets up a coupon for *Supplements* and expects it to cover every supplement. The till's coupon and promotion engines match only the item group set on the item itself, so a row naming the parent *Supplements* never matches an item in *Supplements > Protein*. This recipe is for an iVendNext Partner who builds for a retailer whose item groups form a tree (a parent group with child groups under it).

**Reference implementation:** `samples/s31_parent_groups/`: a manifest with one event-feed registration, and a small service that writes the parent group out as its child groups and keeps it that way.

**The rules, here.** Your service runs outside the retailer's iVendNext. It reads the feed, and writes only the rows it adds to coupons and promotions, through the record API, with its key and rights. A row appears a few seconds after the save, not in the same save.

## What the retailer sees

| A person | The service |
|---|---|
| saves a **coupon** whose get rows name a parent group | adds a get row per child group (children, their children, and so on), each copying the parent row's quantity, discount and flags |
| saves a **promotion** whose exclusion rows name a parent group | adds an exclusion row per child group |
| adds an **item group** under a listed parent | adds it to every coupon and promotion that lists the parent |
| removes the parent row, or moves a group out from under it | removes the rows it added that no listed parent covers any more, and only those |
| removes a child row the service added | leaves it removed while the parent is listed |
| names a parent group in a **promotion's buy or get row** | reports it, and changes nothing: each buy and get row is counted by itself, so a child row there would change the offer |

## Steps

1. **Declare the feed registration** in your manifest (S31's `manifest.json`): one registration on Coupon, Promotion Bonus Buys Master and Item Group.
2. **Name the role the service needs** ([the integration user recipe](integration_user.md)): an integration role, with read and write on Coupon and Promotion Bonus Buys Master and read on Item Group. From POS version 2.1.0.667, the install makes a separate user for the app and names it on the registration. The user is `<app>@integration.example` (or `@integration.invalid` where an install before POS build 2.1.0.769 made it), with that role alone, for the API only. The site hands a hosted app the user's key. The install gives the role read on the three record types the feed follows, and your manifest's `role_rights` give the write: the retailer's administrator grants none. This needs **POS build `2.1.0.691`** or later.
3. **Run the service** where you run services ([the event feed recipe](event_feed.md)): `reconcile` once for what exists, then `run`, which reads the feed's events in order.
4. **Write with the row as read.** Send the `modified` you read, so iVendNext refuses your write when a person saved meanwhile. Your service retries the event on the next pass and reads the person's version.
5. **Keep a list of the rows you added**, in the same transaction as the event (S31 keeps it in its state file). The rows carry no marker field. Your service never removes a row that is not on your list, because a person added it. When a person removes a row that you added, your service records that and does not add it back.
6. **Test it** with S31's tests and canaries, then on a sandbox: install, the user and its rights, then a coupon on a parent group.

## Limits to tell the customer

- **A row appears later:** a few seconds after the save, not in the same save. A sale in between gets the old rows.
- **Buy and get rows stay as they are:** the service reports a parent group there and never changes the row. List the child groups, or set the offer on the items.
- **A coupon has no item-group exclusions** at this version: its exclusion rows name customer groups only.
- **While the service is down,** it writes nothing. When it is back, it reads the feed's events in order, and `reconcile` catches up everything at once.
- **Each item group save** reads every coupon and promotion. That is quick for tens of them; with thousands, run `reconcile` on a schedule and leave Item Group off the registration.
- **Keep the service's state.** Lose it, and the service takes every child row for a person's: it adds none twice, but removes none when the parent goes.
- **Not walked on a till:** a sale applying a written-out coupon.
