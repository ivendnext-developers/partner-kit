# S77: Bought together (`pp_btg`)

This app works out companion items from what customers buy together at the iVendNext POS, suggests them to the retailer's merchandisers, and puts the ones they accept on the item's companion rows, so the till offers them when the item is scanned (*Goes well with*). Nothing changes at the counter: the cashier gets the offer as for a companion typed by hand, at the item's normal price, and may skip it.

Once a day, at 01:00 on the site's own clock, the app's service reads the till sales made since its last count that hold a **main item** (an item of a group ticked *Suggest companions for its items*), each sale once, and counts, for each main item and week, its baskets and the baskets that hold each other item with it. The counts are kept on the retailer's site as *Tallies*, the 100 most bought companions per main item and week, for 13 weeks. Over those 13 weeks a companion is suggested when it was bought with the main item:

- in at least **5** baskets,
- in at least **5%** of the main item's baskets,
- and at least **twice as often** as in all baskets (a carrier bag is in nearly every basket, so it is never suggested).

Never the item itself, a companion already on its rows, one suggested before (accepted or rejected) or one the till will not offer: a disabled item, one not for sale, a template, a gift card, a serial or batch item, a weighed item or a set. At most three suggestions stand open per main item, the most bought first; an open one's figures are kept current.

The suggestions move by a workflow whose steps the retailer can change, in the workflow's own form (a check of their own goes before *Accepted*: an accepted companion is on the item within 15 minutes):

| State | When |
|---|---|
| **Suggested** | the count found it: the merchandiser decides |
| **Accepted** | the merchandiser's **Accept**: the next pass (within 15 minutes) adds it to the item |
| **Offered** | on the item's companion rows: the till offers it |
| **Rejected** | the merchandiser's **Reject**: never suggested again (**Suggest again** brings it back) |
| **Not added** | the item refused it, or the till would not offer it: *Why it was not added* says why; fix it and take **Accept** again |

**Industries:** Grocery, Hardware and DIY, Electronics and phones, Liquor and wine

**When to use it:** a retailer whose considered buys have natural companions (charcoal with a barbecue, a case and a screen protector with a phone, drill bits with a drill, glasses with wine) wants the till to offer them, chosen from its own sales rather than typed from memory.

## Start from it

```bash
ivn new acme_bought_together --from s77
```

## What to change

What a partner usually changes:

- **The bars:** `btg.py`: `FEWEST`, `SHARE`, `TIMES` (the companion's baskets against all baskets), how many stand open (`MOST`), the weeks read (`WEEKS`) and the companions a tally keeps (`TOP`, 100).
- **What a basket is:** `MODES` in `btg.py` (*Sale* and *Order* mode; a quote and an order's delivery visit are not baskets) and `sale_filters` in `service/app.py`.
- **The companion row:** `companion_row` in `btg.py` (one unit, the till's own price, never added by itself). A partner may add a discount or *Auto add* for a retailer that wants it.
- **The steps:** the workflow in `manifest.json`.
- **The names:** the record types in `manifest.json`; `BTG_PREFIX` names them for the service.

More: the [recipe](../../recipes/bought_together.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

![Three suggestions for a charcoal grill on a demo site (release 26.12.0): charcoal, cabbage and firelighters, each with its sales, share and times](screenshots/01_suggested.png)

![The till after the grill is scanned, once the charcoal was accepted: Goes well with, Add or No thanks](screenshots/02_till_offer.png)

**The customer sets, in this order:**

1. On **Item Group**, tick **Suggest companions for its items** on the groups of considered buys (barbecues, phones, drills, wine). A group under a ticked group is ticked with it. Tick them all at one sitting: the first count starts within 15 minutes of the first tick, and a group ticked after it counts from that night on. Never tick everyday staples: the till offers an item's companions on **every** scan of it, and rings each scan of it as a line of its own. This needs a role that may change an item group, such as *Item Manager*: with *System Manager* alone, Desk answers *Page item-group not found*.
2. Give the role **Merchandiser** (*PP BTG Merchandiser*) to whoever keeps your items' companions. They read and decide the suggestions and the counts; *Select* on Item comes with the role, for the list's filter.
3. Within 15 minutes of the first tick, the first count reads the last 13 weeks of till sales, a day at a time (a very large site's over a few 15-minute passes); after that, one count a night. A count reads the sales made up to ten minutes before it starts; later ones wait for the next count. A count that made suggestions sends each merchandiser one e-mail, through the site's outgoing e-mail account (with none, the suggestions are still made).
4. Open **Bought-together suggestion** (*PP BTG Suggestion*) in Desk (type *Bought-together* in Desk's search bar) and click *Suggested* in the list's **Status** column, tick the rows to keep and take **Actions** → **Accept** (or **Reject**). Within 15 minutes the till offers an accepted one; click *Not added* afterwards to see any the item refused, and why.

What the app's role may do, and no more:

- on the record types the app adds, read and write its suggestions, tallies and runs, and move a suggestion through the workflow's two service steps (*Added*, *Refused*). Each step needs the mark the service writes once the companion row is on the item or the reason is known (*Checked move*, hidden) and the suggestion last saved by the app's own user, so no person, the Administrator included, is offered them under **Actions**;
- from `role_rights`, read POS Invoice (the till's sales and their items' codes; never a customer, a price or an amount), Item Group, System Settings (the site's time zone), and read and write Item. The right covers the whole item; the service asks only for its group, its companion rows and the marks that say whether the till offers it, never for its cost, its suppliers or customers' own codes. To add a companion row it saves the item (the item is saved with the `modified` it was read at, so a save someone made meanwhile refuses and the next pass tries again).

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s77_bought_together/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s77_bought_together/tests/canaries.py` (each check that can fail, removed one at a time).

`python3 service/app.py --count service/.env.local` runs a count now, whatever the hour.

## Try it

- Tick **Suggest companions for its items** on a group of barbecues, and give yourself **Merchandiser** (*PP BTG Merchandiser*).
- Ring a few sales of a barbecue with a bag of charcoal at the till (five or more).
- Run a count (`--count`), or wait for 01:00: *Bought-together run* shows what it read, and the charcoal is **Suggested** for the barbecue.
- Take **Accept**. Within 15 minutes the barbecue's *Cross Selling Product Details* hold the charcoal, and the till offers it when the barbecue is scanned.

## What it does not do

- Companion rows have no store: a companion accepted from the whole chain's sales is offered at every store.
- The till offers companions on every scan of a main item, even when the companion is already in the basket. That is why only the ticked groups' items get suggestions.
- Companions are counted and offered per item sold: a phone sold in several colours gets its suggestions per colour.
- It does not take a companion off an item: a merchandiser removes the row on the item, as today. The suggestion stays *Offered* and is not suggested again.
- A companion that drops out of a week's 100 most bought loses that week's count: in a grocery basket the staples fill many of those places.
- A group ticked, or an item moved into one, after the install counts from that night on: its first suggestions take a few weeks of sales.
- It does not change a price or a promotion: an offered companion sells at its own price.
- Only POS Invoices are baskets (the till's sales, and the Desk's own POS screen): a Sales Invoice made in Desk or a web store's order is not read.

## Make it your own

The app's prefix is a setting (`BTG_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. A copy moves no records: its first count reads the last 13 weeks of till sales again.

## Versions

### 0.2.2

**Manifest 0.3.0** (27 December; the service stays at 0.2.2):

- *Bought-together suggestion* is on Desk's *Planning* page (from release 27.1.0), with one line: *Suggestions to decide: 5*. A site on release 26.12.0 has no such page: the install's window there lists `'planning_screens' is not a kind this product installs`, and nobody has anything to do. An update that opens no window shows nothing. The manifest only: the service, the rights and every step are as they were.

**0.2.2:**

Manifest 0.2.2 (the description only).

- **A changed order counts once, and a canceled one not at all.** The till books a change as a new order beside the old one, so an order changed twice was three visits, and a canceled order was one. When a count reads the change, the order it replaced comes off the week that holds it; when it reads a cancel, what was canceled comes off (`put_right` in `btg.py`). Visits counted twice, and canceled orders counted, before 0.2.2 stay until their week is 13 weeks old.
- *Times as often* still compares with every till sale of the 13 weeks, changed and canceled orders included, so that figure can be a little off for a store that changes many of its orders.

### 0.2.1

- **An item's cost, its suppliers and customers' own codes for it stay on the retailer's site.** To add an accepted companion the service read the main item's whole record, and iVendNext answered the save with the whole record again. Now the service reads the item's companion rows alone and saves through a call that answers with nothing of the item. It kept nothing of what it received, and no suggestion, companion row or count changes.
- **Companions accepted for several items at once are added in one pass.** The service saved four items at the same time, and iVendNext can refuse one of two saves that each add a companion row at once; the refused one waited for the next pass, 15 minutes later. It now saves one item at a time.
- **Long names no longer stop the count.** A read names up to 50 items or item groups in its address, and an iVendNext site refuses an address over 4,094 bytes. With item codes of some 60 letters, or about 35 group names in Arabic, Thai or Chinese, the count failed every night. The service now cuts such a list by its length. In a copy of this sample, take `service/app.py`, `btg.py` and `tests/` again.
- The app is called *Bought together*, and its role reads *Merchandiser*. Manifest 0.2.1: the title, the description and the names.

### 0.2.0

- *Added* and *Refused* are the service's alone. The Administrator holds every role, so 0.1.0 offered them both under **Actions** on an accepted suggestion: a hand *Added* left it *Offered* with no companion row on the item, so the till never offered it and it was never suggested again. Each step now needs the service's mark and its own save; the service moves a suggestion in two writes (the mark, then the step).
- The merchandisers' e-mail names the list's **Status** column.
- Deploy the 0.2.0 service before you update a site's manifest: the 0.1.0 service moves a suggestion in one write, which the new conditions refuse (it stays *Accepted* until the new service's pass). The 0.2.0 service moves suggestions on a site still on 0.1.0 as before.
- An update brings the two conditions with the workflow. On release 26.12.0 it writes the workflow again, so a change you made in the Workflow Builder is replaced; from 27.1.0 a workflow you changed is left as it is and **What changes** names the two steps: give *Added* and *Refused* their conditions yourself, as the recipe shows.

### 0.1.0

- First version in the kit: a nightly count of the till's sales holding a main item into weekly tallies on the retailer's site (each sale once), up to three suggestions per main item by three bars, the merchandiser's *Accept* or *Reject* (a workflow), and an accepted companion added to the item's companion rows at the till's own price, never added by itself.
