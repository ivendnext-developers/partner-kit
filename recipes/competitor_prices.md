# Competitor prices on a handheld

A chain's pricing team checks its competitors' shelf prices every week and wants an index against its own prices and margin. This recipe builds it as a page that opens under **Apps** on iVendNext Handheld, as the person signed in there, and in iVendNext Desk on any phone or PC: the checker picks the competitor, scans the item, sees the store's own price, types theirs and saves. Sample: [S80](../samples/s80_competitor_prices/README.md).

**Doors it uses:**
- one page in two places (the partner page extension point, placed *Handheld page* and *Desk page*, sent the signed-in user; the Handheld page also the store chosen there), neither limited to POS Profiles;
- a hosted service with an hourly schedule;
- the record API, and the POS app's `scan_barcode` and `item_prices`;
- a manifest with two record types that the app adds, two reports and a link; the competitors are iVendNext's own *Competitor* list.

It changes no iVendNext Handheld screen: *Competitor prices* is the app's own page, framed under **Apps**.

**Who uses it:** price checkers (store clerks or head-office checkers) on the Handheld or a phone, weekly, in a competitor's store; the pricing team and store managers read the index in Desk.

**Who needs a licence** for *Competitor prices*: the app itself needs none. Its people: a Desk user for price checkers; from release 27.1.0 their handheld works too, no seat of their own. A Limited user cannot open it. A Desk user for the pricing team and store managers. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record types, the role *Pricing* (*PP CPC Pricing*), a separate user for the app, and the page in both places, and hands the service their secrets.
2. **Give the role *Pricing*** to the pricing team and the store managers who read the index. Anyone who checks needs a Handheld login, or a Desk login with any role the site already gives store staff (such as *Stock User*): the page needs no role of its own, but a user with no role at all is not let into Desk (*Not Permitted*). Each handheld signed in uses one handheld licence.
3. **Add the competitors** once, for the whole chain, in *Competitor*.
4. **On each handheld**, nothing (iVendNext release 27.1.0 or later): **Apps** on the Handheld's home lists *Competitor prices*.

## Competitors

Use iVendNext's own **Competitor** list (a name and a website), which a retailer that quotes against competitors may already keep: give the app's role read on it and the pricing team read, write and create (`role_rights`), and a `links` entry shows each competitor's checks under it. No store: a competitor is checked from any store.

## Checks

One record per item checked, never a table inside another record, so a store's checks can be fenced by the retailer's own User Permissions on Warehouse with no code. The page sends the store (the Handheld's, held in the page's session), the competitor, the item or the code scanned, their price, *Their promotion* and *Not stocked there*, the device's own time, and a key it made for the check. Make that key a unique field: a check sent again after its answer was lost is then refused as a duplicate, and the service answers with the first one.

The service works the check out at once:
- **Our price** with `/api/method/ivendnext_mpos.api.v1.item_prices` (`pos_profile`, `items`): the till's own list price for the unit a tap rings, for the store's walk-in customer, with no pricing rule and no price row written. The store's till profile is an enabled POS Profile whose warehouse is the store. ⛔ Never send a `rate` to a pricer: given one, it may write a price row.
- **The unit** the till rings: the item's Default Sales UoM when it is not weighed, not serial-numbered and in the item's own unit table, else its stock unit. Show it on the page, so the checker types their price for the same unit. With no signal the page cannot: when such a check arrives, compare the unit on the code (`scan_barcode` answers it) with the till's, and where they differ keep the check out of the index and say so on it (`cpc.OTHER_UNIT`).
- **Our cost:** the store's Bin `valuation_rate` for the item, else the item's, times the unit's conversion factor. It is in the company's currency. Where the till sells in another one, keep no margin: a hidden link to Company on the check with `fetch_from: "store.company"`, and a field that fetches its `default_currency`, tell your service with no right to read a company. ⚠ Do not name that link `company`: iVendNext checks every record that has a field of that name against the item's *Restricted to Companies*, and refuses the save. Give it `ignore_user_permissions`, or a user kept to one company loses sight of the records.
- **The tax in the price:** take it out of both prices before you work a margin out, because the cost has none (`Service.tax` and `cpc.tax_in`, to copy into any app that works out a margin). The till takes the item's own tax rows, else its item group's, up the tree, else the store warehouse's `custom_item_tax_template`, over the rows of the POS Profile's tax template, and only the rows *included in the price*. Four rights, *Read* on Sales Taxes and Charges Template, Item Tax Template, Item Group and Warehouse; no sale and no customer is read. Where more than one answer is possible (the item's tax goes by the tax category of the sale, which a customer's address or a till's service mode can bring, or by its price), keep no margin and say why. A POS Profile that names no template is not a store without tax: a Tax Rule can bring one. Only when none of the company's templates puts its tax in the price is there none to take out.
- The gap, the item index (ours ÷ theirs × 100) and both margins; and the ticks the index sums (*counted*, *dearer here*, *cheaper here*, *same price*, *no price of ours*), so a week's index is one grouped read.

![The page on a phone, on a demo site (release 26.12.0): the item found with our price for the unit, their price typed](../samples/s80_competitor_prices/screenshots/01_phone_check.png)

The service works a check out once, when it arrives, so make what was checked read only from then on (`read_only_depends_on: "eval:doc.worked_out"` on each field a person fills): a price changed by hand would leave the gap, the margins and the index on the old one. A correction is a new check, and the newest counts.

Name the fields in every read. A record read whole brings everything on it: an item's suppliers and customers' own codes, a warehouse's address and phone. A table's rows come in a list read as `taxes.tax_rate as line_tax_rate`, one table a read. A site can leave out a field your role may not read and say nothing, so check that each field you decide by is in the answer.

Of one week's checks of an item at a store against a competitor, keep only the newest (by when it was made, and never one kept apart for another unit) *In the index*: each save reads them all and keeps the newest, so two checkers saving at once settle on the same one.

A check made with no signal keeps the device's time (sent in UTC, read on the site's clock) when it is a real time within the last week and not ahead of the site's clock, so it counts in its own week. Our price is still the one of the day it arrived: say so on the check.

## The index

Every hour, for each week with a check changed in the last 26 hours, read the week's checks in the index with the record API's own sums (`sum(counted) as n_counted`, `sum(our_counted) as n_our_counted` …, grouped by `store, competitor, currency`), work out one row per store and competitor, add the stores' rows of one currency for the whole chain, and write only the rows whose figures changed. Name each row by its key (week, store and competitor; or week, *Whole chain*, competitor and currency), so two passes make one row. A row whose checks are all gone is set to nothing.

![Price index by week on a demo site: the whole chain's row (Store blank, Whole chain ticked) and a row for each store](../samples/s80_competitor_prices/screenshots/03_index.png)

The pass also works out checks someone else wrote (*Worked out* unticked): a partner's data service that collects competitors' published prices online writes them as checks with *Where it was seen* set to *Online*, each under the store whose price it is compared with, and one index covers both. The pass works out up to 2,000 such checks an hour (200 at a time).

## Limits

- The page needs a connection to open, and to show our price at the scan; checks made without one wait on the device.
- The index is an unweighted basket of the items checked.
- A phone's camera is not read: a handheld's scanner, a code typed, or a name searched.
- A store with no enabled till profile has no price of ours.

## Make it your own

The prefix is a setting (`CPC_PREFIX`); `tools/manifest/rename.py` makes your copy. The competitors are the site's own list.
