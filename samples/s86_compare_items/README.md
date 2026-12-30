# S86: Compare items (`pp_cmp`)

This app shows two or three items side by side at the till. A salesperson presses **Compare** on iVendNext POS and scans or types the items a customer is choosing between. Each column shows the picture, the list price, how many are on hand here, the warranty in days, a variant's own attributes, and the details the retailer typed on the item. The first item's alternatives that the store has on hand open beside it by themselves. The app writes nothing and adds nothing to the sale: the salesperson closes the page and scans the item the customer chose.

| Where | What happens |
|---|---|
| **Item** → **Compare at the till** → **Details to compare** | an Item Manager types one detail a line: its name, a colon, its value (*Screen size: 6.1 in*). A template's lines show on its variants |
| the till → **Compare** | the page opens as a sheet over the till, also with nothing rung up. Tap it once, then scan or type |
| the first item | its alternatives on hand in this store open beside it, closest match first, three columns at most |
| the next item | gets a column of its own; with three on the screen it takes the place of an alternative the app had added |
| **Close**, then scan | sells the item |

![Compare on a counter till, on a demo site (release 26.12.0): two phones of one template and an alternative, with price, on hand here, warranty, storage, colour and the typed details](screenshots/01_compare_on_the_till.png)

![Details to compare on an item, one detail a line](screenshots/02_details_on_the_item.png)

**Industries:** Electronics and phones

**When to use it:** customers choose between two or three items, and the details are on the box or in a colleague's head.

## Start from it

```bash
ivn new acme_compare --from s86
```

## How it lines items up

- **A line** is split at its first colon, or at the tab between two cells pasted from a sheet. A line with no value is skipped (a supplier's sheet has gaps); a line with no colon (*Water resistant*) reads *Yes*. One name typed twice shows both values.
- **Names match** whatever their capitals and spaces, and one name is one row: *Storage* as an attribute of one phone stands beside *Storage* typed on another. *Display* and *Screen size* are two names, so two rows, each with a dash.
- **A variant takes from its template** what it does not have: the picture, the details, the alternatives. Its own line of the same name replaces the template's. A line named as one of its attributes (*Storage*) is left out, because the attribute is shown.
- **The warranty** is the item's own *Warranty Period (in days)*. On a site that copies it from templates (*Item Variant Settings*, on by default), each save of a template writes its warranty over the variants', an empty one too: type it on the template.
- **The alternatives** are the retailer's own **Item Alternative** rows, both ways for a two-way row, in the till's order: the higher match factor, then more on hand, then the item code.
- **On hand here** is the till's own figure: the shelf, less what the tills sold today and the site has not booked, less what orders hold.
- **The price** is the till's own list price for the unit a tap rings. Offers, a customer's own price and any added tax are worked out at the till, and the page says so.

`cmp.py` holds the rules for the lines, the stock and the alternatives; `service/page.js` holds the rows and which columns show.

## What to change

- **The rows:** `rows` in `service/page.js`, and what a column holds: `Service.columns` in `service/app.py`.
- **Fixed rows for each item group:** a record type of your own that lists the names in order.
- **Another source of details:** a product data service, read in `Service.columns`.
- **The names:** `CMP_PREFIX` names the box on the item for the service.

More: the [recipe](../../recipes/compare_items.md).

**Who needs a licence:** a Desk user for whoever types or imports the details, sets up alternatives or changes the till theme. Salespeople need none beyond the till's.

**The customer sets, in this order:**

1. **Details to compare** on the items (an Item Manager). To load many, import items with that column; whoever imports needs both roles, System Manager and Item Manager.
2. For items that open together, **Allow Alternative Item** on each, then an **Item Alternative** row, with **Match Factor** to order them. A template's row serves the variants with no row of their own; the alternative must be an item, not a template.
3. **Compare** is on the tills from the install on release 27.1.0. On release 26.12.0, or when the app was installed there: in **POS Studio**, open the till theme the stores use, tick **Compare** under **Apps** and save; each till shows the key at its next sign-in. A theme that came with the till cannot be changed: **Save as a new theme** first, then **Apply to…** for the POS Profiles.

A partner running the service for one retailer sets `IVN_PAGE_SECRET`, handed back at install as `pp_cmp:sub:compare`.

What the app's role may do, and no more: *Read* on Item, Item Alternative and Bin, and the report *Stock Projected Quantity*. Every read names its fields. No customer, cashier, sale, supplier or cost is asked for.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s86_compare_items/tests -p 'test_*.py'` (laptop tests, against a stand-in site; the page's under node) and `python3 samples/s86_compare_items/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it at the till

- Type *Screen size: 6.1 in* on one item and *screen size: 6.6 in* and *Stylus* on another.
- On release 26.12.0, or when the app was installed there, switch **Compare** on in the till theme. Open the till and press it. On a tablet the key may be under **More**.
- Tap the page and scan both items: *Screen size* is one row, and *Stylus* reads *Yes* beside a dash.
- Press **Close** and scan one of them: the till rings it.

## How it knows who is asking

The till opens the page with a context it signs with the page's secret: the store and the POS Profile, for fifteen minutes. The manifest asks for no user and no sale, so no cashier or customer leaves the site. The page sends the context, and what was scanned or typed, with each call, and the service checks the signature and the time before it reads anything. The page has no secret and keeps nothing.

## When something is down

- With no answer in 15 seconds the page says so, and the scan can be made again. If only the alternatives fail, the item stays.
- If the *Stock Projected Quantity* report does not answer (a retailer switched it off), the row *On hand here* is left out and the rest shows.
- After fifteen minutes the page asks for **Compare** to be pressed again.

## What it does not do

- It adds nothing to the sale, and it cannot start from the item last rung up: the sale is not sent.
- A scan made before the page is tapped goes nowhere: a browser gives a framed page the cursor only once it is touched. The page asks for the tap.
- It works on counter and tablet tills. The till on a phone has no app keys, and a page on iVendNext Handheld needs release 27.1.0.
- It is not the energy label a country may require on display: *Energy class* is a typed detail.
- It does not follow the item groups a till is limited to: there the till refuses the scan in its own words.
- The page's own words are in English.

## Make it your own

The app's prefix is a setting (`CMP_PREFIX`); `tools/manifest/rename.py` makes your copy in one step.

## Versions

### 0.1.1

- **On hand here stays when iVendNext moves *Stock Projected Quantity* to the background.** It does so after one run of over 15 seconds, anyone's, and the row then left the page for every item. The app now asks for the rows at once (`ignore_prepared_report`, [the recipe](../../recipes/shop_reports.md#1-run-a-report)). The manifest is unchanged: in a copy of S86, take `service/app.py`.

### 0.1.0

- First version in the kit: two or three items side by side at the till, from one box on the item, the site's own alternatives, and the till's own price and stock.
