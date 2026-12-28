# Bought together

Work out companion items from what customers buy together at the iVendNext POS, and let the retailer's merchandisers put the ones they accept on the till's *Goes well with* offer. Sample: [S77](../samples/s77_bought_together/README.md).

The till offers an item's companions when it is scanned: rows in the item's *Cross Selling Product Details* (`custom_cross_selling_product_details`: `item_code`, `qty`, `price_type`, `discount_type`, `discount`, `auto_add_to_transaction`). A merchandiser types them by hand. This app counts the till's sales and suggests them; the rows it writes are the same rows, so the till changes nothing.

**Who needs a licence** for *Bought together*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Add a field on Item Group, a tick, that makes its items (and those of the groups under it) **main items**: only they get suggestions. A main item rings each scan as a line of its own and offers its companions on every scan, so the retailer ticks considered buys, never staples. The retailer ticks it with a role that may change an item group, such as *Item Manager* (*System Manager* alone meets *Page item-group not found*).

   ![An item group of barbecues on a demo site (release 26.12.0), Suggest companions for its items ticked](../samples/s77_bought_together/screenshots/04_group_tick.png)
2. Make three record types of your own: a *Tally* per main item and week (its baskets, when it was last counted up to, and a child table of the most bought companions), a *Suggestion* per main item and companion (its figures), and a *Run* per count (what it read and whether it is *Done*).
3. Put a workflow on the suggestion: the merchandiser's *Accept* and *Reject* (and *Suggest again*), and two steps your app's own role takes: *Added* and *Refused*. The Administrator holds every role, so Desk offers them those two steps under **Actions** too: give each a condition only your service's save meets, or a hand *Added* marks a suggestion *Offered* with no companion row on the item. S77 gives each `doc.checked_move == "Added"` (or `"Refused"`) and the suggestion last saved by an installed app's own user (`doc.modified_by` ending `@integration.example` or `@integration.invalid`). A condition is read on the record as it was before the save, so the service writes the mark (and the reason) first, then takes the step in a second write carrying the first's `modified`; a person who saves the suggestion becomes its last saver and never meets it.
4. A hosted function on a 15-minute schedule (below).

## The count

Once a day, at an hour on the site's own clock (System Settings' time zone), or at any pass while it is behind:

1. Read the main items: the ticked groups with every group under them (`lft` and `rgt`), then their enabled items.
2. Read the baskets made since the last *Done* run's *Read to* and up to ten minutes ago, a day at a time: submitted till sales (`POS Invoice`, `docstatus` 1, not `is_return`, `transaction_mode` *Sale* or *Order*) holding a main item, one read per batch of items with the child table's filter. Then read all their lines. Read the orders changed or canceled in the same time as well: a change is a new order that names the old one in `custom_pos_recall_reference`, so the old one comes off the week that holds it; a cancel (`is_return` 1 in mode *Order*) takes off what it canceled (`put_right` in `btg.py`).
3. Add each basket into the tally of each main item it holds, for the week of its posting date, unless the basket was made before that tally's own *Counted up to*. Keep a tally's 100 most bought companions: a grocery basket's staples fill many places, and the third bar comes later. A count stopped half way never counts a basket twice, and the next run reads the same sales again.
4. For each main item counted, add up its tallies over 13 weeks and measure each companion: baskets with both, its share of the main item's baskets, and how many times as often as in all baskets (its baskets over the 13 weeks, `count(distinct …)` of the sales grouped by item, against all the baskets). Suggest those that pass the three bars, at most three open, the most bought first; never one on the item, one suggested before, or one the till will not offer.
5. Delete the tallies and runs older than 13 weeks, and write the run.

![A run on a demo site: read from 13 weeks back to ten minutes before it started, 6 sales read, 3 suggestions made](../samples/s77_bought_together/screenshots/03_run.png)

## The suggestions

The suggestion's list in Desk is the merchandiser's screen: filter *Suggested*, tick, **Actions** → **Accept**.

![The merchandiser's list on a demo site: three suggestions for a grill, with their sales, share and times](../samples/s77_bought_together/screenshots/01_suggested.png)
 Each pass reads the *Accepted* ones, reads each item's `modified` and its companion rows, appends a companion row after the rows already there (sent back as they were, the till's option rows included), and saves the item with the `modified` it read: a save someone made meanwhile is refused (`TimestampMismatchError`) and the suggestion waits for the next pass. A companion the till would not offer, or one the item refuses, goes to *Not added* with the reason; the merchandiser fixes it and takes *Accept* again.

**Read and save an item without receiving it.** An item's own record holds its cost, its suppliers and customers' own codes for it. Two calls bring all of that to your service: a read of the record (`GET /api/resource/Item/<code>`), and a save of it (`PUT`), which iVendNext answers with the whole record. So:

- read the item from its list, `fields` `name` and `modified`; then its companion rows from their own record type, `GET /api/resource/Cross Selling Product Detail` with `parent` *Item*, `fields` `["*"]` (a save sends every row back, so it needs them whole), `filters` on `parent`, `parenttype` and `parentfield`, and `order_by` `idx asc`. Read `modified` first: a save someone makes between the two reads then refuses yours;
- save it with `POST /api/method/ivendnext_mpos.api.v1.bulk_update`, `docs` the JSON text of a list of one: the rows, `modified`, `doctype` and `docname`. The answer holds `failed_docs` alone. ⚠ It is 200 for a refusal too: `failed_docs` then holds the reason (`exc`, whose last line names it), and the words for a person are the last of `_server_messages`; with no words there, or when the reason is `QueryDeadlockError` or `QueryTimeoutError` (another save held the item), try again at the next pass. ⚠ On release 26.12.0 a refusal that comes after the item was written leaves the write in place (an item that is a choice in an option group and is no longer sold gives one); from release 27.1.0 nothing is kept of a record that was refused. So after a refusal read `modified` and the companion rows again, and if yours is there, save the others without it.

## Limits

- Companion rows have no store column: an accepted companion is offered at every store.
- The till offers companions on every scan of a main item.
- Only POS Invoices are baskets: the till's sales and the Desk's own POS screen.
- The first count starts at the first pass after the first tick; a group ticked after it counts from that night on.

## Make it your own

The prefix is a setting (`BTG_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually tunes the bars, adds a discount on the companion row, or counts by region for a retailer whose stores sell differently.
