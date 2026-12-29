# S80: Competitor prices (`pp_cpc`)

This app records competitors' shelf prices, scanned in the aisle, beside the retailer's own store price, and keeps a weekly price index. A price checker opens **Competitor prices** under **Apps** on iVendNext Handheld, signed in as themselves, with no Desk login: the page opens at the store they chose on the Handheld. Anyone with a Desk login opens the same page in Desk on a phone and picks their store once. They pick the competitor, scan the item (or type its code, or search it by name), see the store's own price, type the competitor's price and save: **the scan, the digits and one tap**. *Their promotion* and *Not stocked there* are one more tap. Each check keeps both prices, the gap, the item index and the margin at both prices, without the tax in them. Every hour, the index for each week is worked out by store and competitor, and for the whole chain: our total over theirs, times 100. Above 100, the store is dearer.

**Industries:** Grocery

**When to use it:** a chain's pricing team checks its competitors every week and wants to see, store by store, where it is dearer or cheaper and what that does to its margin, without a clipboard and a spreadsheet.

## Start from it

```bash
ivn new acme_prices --from s80
```

## What to change

What a partner usually changes:

- **What counts in the index:** `cpc.work_out` (both prices, stocked there, not their promotion) and `cpc.index_rows` (an unweighted basket). An index weighted by units sold is a partner's version.
- **Our price:** the till's own list price for the unit a tap rings, read with `ivendnext_mpos.api.v1.item_prices` (`Service.our`). A promotion price of ours is a partner's version.
- **The one question before a save:** `cpc.warning` (under half or over double ours) and its copy in `service/page.js`.
- **Online prices:** a partner's data service writes *PP CPC Check* rows with *Where it was seen* set to *Online* over the record API, with *Worked out* unticked, each under the store whose price it is compared with (*Your store*); the hourly pass works them out like the page's own, up to 2,000 an hour.
- **The week:** it starts on Monday (`cpc.week_of`). A chain whose promotion week starts on another day changes that one function.
- **The page:** `service/page.js` and `service/page.css`, drawn with the kit's design files.
- **The names:** the record types in `manifest.json`; `CPC_PREFIX` names them for the service.

More: the [recipe](../../recipes/competitor_prices.md).

**Who needs a licence:** a Desk user for price checkers; from release 27.1.0 their handheld works too, no seat of their own. A Limited user cannot open it. A Desk user for the pricing team and store managers.

**The customer sets, in this order:**

1. The role **Pricing** (*PP CPC Pricing* in the system) for the pricing team and the store managers who read the index (the install makes it with no user). A store manager limited to their store by a User Permission on Warehouse sees only their store's checks and index rows, and the whole chain's. Anyone who checks prices needs a Handheld login, or a Desk login with any role the site already gives store staff (such as *Stock User*): the page needs no role of its own, but the site lets a user with no role at all into neither Desk nor the page (*Not Permitted*). Each handheld signed in uses one handheld licence.
2. **Competitor** (iVendNext's own list of competitors): add each competitor once, by the name staff call it. The page offers every competitor on the list; each competitor's checks are listed under it.
3. Nothing on each handheld (iVendNext release 27.1.0 or later): once the app is installed, **Apps** on iVendNext Handheld's home lists **Competitor prices**. A partner running the service for one retailer sets `IVN_HANDHELD_SECRET` and `IVN_DESK_SECRET`, handed back at install as `pp_cpc:sub:handheld` and `pp_cpc:sub:desk`.
4. Open the page with a signal before leaving for a competitor's store: checks made without one are kept on the device and sent with **Send again**.

What the app's role may do, and no more:

- on the record types the app adds, read, write and create the checks and the index (`permissions` in `manifest.json`);
- from `role_rights`, read Competitor (the page's list), Item (the scanned item, its units and cost, and the till's price read, which asks for it), POS Profile (each store's till profile: a store is a warehouse an enabled till profile sells from), Bin (the store's stock valuation of the item, for the margin), System Settings (the site's time zone) and, for the tax in a price, Sales Taxes and Charges Template, Item Tax Template, Item Group and Warehouse. Each read of a record names the fields it uses (the site gives its System Settings whole) (`ITEM` and `ASKED` in `service/app.py`), so an item's suppliers and customers' own codes, and a warehouse's address and phone, stay on the retailer's site.

*PP CPC Pricing* reads and exports the checks and the index, and keeps the competitor list (read, write and create on Competitor). The app writes no price, posts nothing and reads no customer.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s80_competitor_prices/tests -p 'test_*.py'` (laptop tests, against a stand-in site; the page's under node) and `python3 samples/s80_competitor_prices/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- In Desk, add a competitor (search *Competitor*, **Add Competitor**, *FreshMart*).
- On iVendNext Handheld, tap **Apps**, then **Competitor prices**; or in Desk type *Competitor prices* in the search box at the top and pick the store (on release 26.12.0 the search finds only *Partner page*: open it and tap *Competitor prices*). Pick *FreshMart*, scan an item with a price on the store's till, type a lower price and save: the list under the scan box says *we are … dearer*.
- Scan the same item again and type another price: only the newest check of the week counts.
- Within the hour, *Price index by week* has a row for the store and one for the whole chain (its **Store** is blank and **Whole chain** is ticked).

![The page in Desk on a phone, on a demo site (release 26.12.0): an item found, our price for its unit, their price typed, Their promotion, Not stocked there and Save](screenshots/01_phone_check.png)

![The checks under the scan box on the phone: theirs, ours and how much dearer or cheaper](screenshots/02_phone_list.png)

![Price index by week after the hourly pass: the whole chain's row, with Whole chain ticked, and a row for each store](screenshots/03_index.png)

## How it knows who is checking

The site opens the page with a context it signs with the page's secret, and puts the signed-in user in it (`page_send_user`); on iVendNext Handheld the context also names the store the person chose there, and every check is made at that store. The service checks the signature before it reads anything. It then gives the page a session of its own (twelve hours, signed with the same secret), so a shift's checks still go. Every check is written under that person's name (*Checked by*). The page has no secret.

## Our price, and the figures

- **Our price** is the till's own list price at the store's till profile, for the unit a tap rings (an item's Default Sales UoM, else its stock unit; a barcode of another unit, such as a single's code on a pack-sold item, says which unit to price), for the store's walk-in customer, with no pricing rule and no price row written: what a cashier's tap would ring before promotions. It is read when the check reaches iVendNext and kept on the check: a later price change never rewrites a past check.
- **A check that arrives with the code of another unit** (scanned with no signal, so the page could not say which unit to price, or written by a partner's service) is kept, and compared with nothing: no gap, no index, no margin, never *In the index*, and the note names both units. A right check of the same item that week keeps its place.
- **Our cost** is the store's stock valuation of the item, else the item's own, for that unit; with none, the margins are blank. It is kept in the company's currency: where the store's tills sell in another one, the cost and the margins are left out and the note says why. The site itself fills in the company and its currency on each check (`fetch_from`), so the app needs no right to read a company.
- **The margins are without the tax in the price**, as the cost is: 24.90 with 15% tax in it is 21.65, and at a cost of 17.93 the margin is 17.19%, not 27.99%. The tax is read as the store's till picks it (`cpc.tax_in`): the item's own tax, else its item group's, up the tree, else the store warehouse's own default, over the rows of the tax template on the store's POS Profile. Their price is taken to hold the same tax as ours. A tax that is added on top of the price is not in it.
- **Never a guess:** where the tax cannot be known for sure there is no margin, *Margin worked out* is unticked and the note says why. That is so when the store's POS Profile names no tax template and one of the company's templates puts its tax in the price, the store's tills are taxed differently, the item's tax goes by the tax category of the sale (the customer's, or a service mode's) or by its price, or a tax in the price is worked out on another tax. The gap and the index stay.
- **The gap** is their price less ours: below 0, we are dearer. **The item index** is ours ÷ theirs × 100.
- **The week's index**, for a store and a competitor: of each item's checks that week, the newest (never one kept apart for another unit); of those, the ones with both prices, stocked there and not their promotion; our total ÷ their total × 100. Their promotions, items not stocked there and items with no price of ours are counted beside it; a week with no item compared reads 0 (*Items compared* 0). The whole chain's row adds the stores' of one currency.

## Correcting a check

What was checked (the store, the competitor, the item, their price and the two ticks) is fixed on the form once the check is worked out: a price changed by hand would leave the gap, the margins and the index on the old one. Make the check again on the page: the newest one that week counts, never one kept apart for another unit. A check a person or a partner's service writes with *Worked out* unticked stays open until the pass works it out.

## When something is down, and offline

- A check is kept on the device before it is sent, and taken off only once iVendNext kept it or said why not. With no signal, the page says how many checks are not sent yet, and **Send again** sends them. A check sent twice (its answer lost) is kept once.
- A check made with no signal keeps the time it was made (the page sends it in UTC, read on the site's clock), so it counts in its own week; its note says our price is that of the day it reached iVendNext. A call with no answer in ten seconds is taken as no signal, so the next scan is never held up.
- The page needs a connection to open, and to show our price at the scan.
- The device keeps unsent checks under the person who made them: on a shared handheld, the next person never sends them as theirs.

## What it does not do

- It changes no iVendNext Handheld screen: *Competitor prices* is the app's own page, framed under **Apps**.
- It writes no price: changing a price stays *Price approvals* or the retailer's own Item Price.
- It does not collect prices from competitors' websites: a partner's data service writes those as checks.
- It does not read a phone's camera: a handheld's scanner, a code typed, or a name searched.

## Make it your own

The app's prefix is a setting (`CPC_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. The competitors are the site's own list; the checks and the index belong to the site they were made on.

## Versions

### 0.3.0

- **A price typed for another unit no longer counts in the index.** With no signal the page shows only the code, so a checker who scanned a single's code typed the single's price; it was compared with the price of our pack of four (480 against 130: item index 369.2) and took the place of that week's right check. Such a check is now kept out of the index and says so, on the page too. Checks kept before the update stay as they are: check the item again this week, and the new check takes the old one's place. **What to copy:** when your page works without a signal, keep what it could not tell the person, and judge by it when the check arrives.
- **No margin where the tills sell in another currency than the company's:** the cost was set against the price as if both were in one currency. It needs the new manifest, and holds for the checks made after the update: earlier ones keep their figures.
- In a copy, take `cpc.py`, `service/`, `manifest.json` and `tests/` again. No new right.

### 0.2.0

- **Both margins read too high where shelf prices include tax** (since 0.1.0): they set a price with its tax against a cost without. They are now without the tax, as the till charges it, and left out, with the reason, where that tax is not known for sure. The hourly pass works the margins of earlier checks out again, once, with the tax of the day they arrived, up to 2,000 an hour.
- What was checked is fixed on the form once the check is worked out.
- Only the fields used are asked for; the whole item record no longer reaches the service.
- The page says *Sending* until the answer comes, and *Not sent yet* only when none did. The price reads *Ours: 8.95 (Each)*. *Price index by week* has a *Whole chain* column.
- Four new rights, all *Read*, for the tax: Sales Taxes and Charges Template, Item Tax Template, Item Group and Warehouse. Until a retailer agrees to them in the update, the checks and the index work as before, both margins read 0% and the note says why; those checks get their margins within the hour after the update.
- The app is called *Competitor prices* and its role *Pricing*; its id, its record types and its address stay.

### 0.1.0

- First version in the kit: *Competitor prices* under Apps on iVendNext Handheld and in Desk; a check per item with both prices, the gap, the item index and both margins; only the week's newest check of an item counted; the hourly index by week, store and competitor, and for the whole chain; online prices from a partner's service worked out the same way.
