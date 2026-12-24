# Missing prices

List the items that ring at 0 at the till because their price is missing, before a cashier meets one. Sample: [S87](../samples/s87_missing_prices/README.md).

An item with no usable price on a store's price list sells at 0, and online nothing on the till's screen says so. With one price list, iVendNext's *Item Prices* report shows the gaps (sort its *Sales Price List* column). With two lists or more it shows a price as soon as one list has one, and it does not know what a store holds. This app asks the till.

**Who needs a licence** for *Missing prices*: the app itself needs none. Its people: a Desk user for each person who reads the list. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Read the POS Profiles that are not disabled: each names a store, a price list and the item groups its till sells (none named: all of them). A group brings those under it.
2. Read the items for sale and each list's price rows, a page at a time, in the order of their name, each page from where the last ended.
3. Leave out the items whose rows already say enough, and ask the till about the rest (below).
4. Add a line for each item the till prices at 0; bring the others up to date; take away the ones put right.
5. Write one check record last. Your notification goes by it, and a night with no record is tried again an hour later.
6. Every hour, ask again about the lines there are, and nothing else: someone who has just added 40 prices sees them go.
7. Share one run's time between your retailers (`pass_all`). Keep the time for the last record once off the run, never off each share: with ten retailers a share is 90 seconds. Stop a list you could not finish without writing any of it.

## Ask the till, don't work it out

`item_prices` (`/api/method/ivendnext_mpos.api.v1.item_prices`) answers what the till charges for 1 to 500 items at one POS Profile, and 0 for an item with no price. It knows what is easy to get wrong:

- a row for one customer, one supplier or one lot is no price for everybody;
- a row with a *Packing Unit* of 6 is no price for one, and it also hides the stock unit's row when a tap rings that pack;
- a tap rings the item's *Default Sales Unit of Measure*, and the stock unit's price counts for it;
- a price ends, or starts next week.

Use the price rows only to ask less: an item with a general row valid today, in its stock unit or with no unit, and no row by the pack beside it, has a price (`sure` in `msp.py`). We ran both on the same 17 items, on releases 26.12.0's and 27.1.0's code: the rows never skipped one that the till prices at 0, except the one priced at 0 on purpose.

**Read which list the till spoke of.** From 27.1.0, at a store whose walk-in customer has a price list of its own, the till answers for that list and names it in `price_list`. The store's list may still lack the item, and every other customer falls back to it. So where the name differs from the list you asked about, go by the rows.

## The list

![The Missing price list on our test bench, the items at the most stores first](../samples/s87_missing_prices/screenshots/01_missing_prices.png)

A line is there or it is gone: no *Open* and *Closed*, so the list in Desk is the answer with no filter to set. **Take a line away only on an answer about that very item:** the till gives it a price, it has a price of 0 on purpose, or it is no longer for sale at any store of the list. Never because its stock went (an unpriced item that sells out at 0 is the one to hear about), and never because a run stopped.

*Why* says which of four things is wrong, and its help names every way out, because the person who reads it may not be the one who can add a price. The link opens the price form with the item and the list filled in: `/app/item-price/new?item_code=…&price_list=…`, each value URL-encoded. The form fills in the item's stock unit by itself, over any unit you put in the address. So where the stock unit is priced already and a tap rings a pack with a price only by several packs, the help has the person choose the pack under **UOM**.

The people who read it are the two standard roles that can act: *Sales Master Manager* adds prices, *Item Manager* takes an item off sale. Someone who holds the first alone also needs a role that reads items and units, such as *Stock User*: iVendNext's price form reads both as it opens. *Sales User* reads items, not units.

## The night's check

One *Missing price check* a night says when it ran, how many are missing and how many are new, by price list. It tells an empty list from a night that never ran. A list whose reads failed keeps its lines, says *Not finished last night*, and goes first the next night.

## Limits

- At most 500 lines on a price list at a time; the rest follow at the next night's check, as those are priced.
- One night for 30,000 items in 40 stores on 4 price lists, with 1.2 million stock records, took about two minutes on our test bench. The slowest read was 7 seconds.
- It does not stop the sale. To refuse a line at 0 at the till, add a rule to [a check before payment](rule_guard.md).
- A site refuses a request line over 4,094 bytes: cut a read by name by its length as sent (`chunks`), not by a count.

## Make it your own

The prefix is a setting (`MSP_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually changes what counts as for sale, or adds a check of the retailer's own beside the price.
