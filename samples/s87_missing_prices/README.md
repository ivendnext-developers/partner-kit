# S87: Missing prices (`pp_msp`)

An item with no usable price on a store's price list rings at 0 at the till, and online nothing on the screen says so. Each night this app asks the till itself which items those are and lists them in iVendNext Desk: one line for each price list and item, with why it has no price and a link that opens a new price filled in. A line goes within about an hour of being put right. When there are new ones, the people who keep prices get one e-mail.

| Where | What happens |
|---|---|
| **Missing price** | one line for each price list and item with no price: *Why*, how many *Stores* hold it, how much is *On hand*, and *Add the price*. The items at the most stores come first. The service adds and removes the lines; nobody types in them |
| **Missing price check** | one record a night, from 02:00 on the site's own clock: when it ran, how many are missing, how many are new, and a note for a price list it could not check |
| **The e-mail** | after a check that found new ones, to the people with the role *Sales Master Manager* |

![The Missing price list on our test bench: a sourdough loaf and a house soup with no price on either price list, an orange juice priced only by the case, a cheddar priced lot by lot, and a Christmas pudding whose price has ended](screenshots/01_missing_prices.png)

![One line: why the orange juice has no price, the ways to clear the line, and the address that opens a new price](screenshots/02_one_line.png)

**Industries:** Grocery, Fashion and footwear, Thrift and resale, Hospitality

**When to use it:** the retailer has two price lists or more, or prices that end on a date, and wants to know which items have no price before a cashier meets one.

## Start from it

```bash
ivn new acme_prices --from s87
```

## What to change

What a partner usually changes:

- **What is worth asking about:** `msp.py` `FOR_SALE` (which items count as for sale), `questions` and `MOVED_DAYS` (how long after its last movement an item with no stock is still asked about).
- **When:** `NIGHT`, and `app.json`'s schedule for the hourly look.
- **How long a list may get:** `LINES_MAX`.
- **Who hears of it:** the notification's role in `manifest.json`.
- **The names:** the record types in `manifest.json`; `MSP_PREFIX` names them for the service.

More: the [recipe](../../recipes/missing_prices.md).

**Who needs a licence:** a Desk user for each person who reads the list. No till or Handheld licence is needed.

**The customer sets, in this order:**

1. Nothing to switch on. The next morning, **Missing price** opens for two roles: *Sales Master Manager*, who can add a price, and *Item Manager*, who can take an item off sale. Someone who holds *Sales Master Manager* alone also needs *Stock User*, which reads items and units: without it iVendNext's own price form says *No permission for Item*, and with *Sales User* it says *Insufficient Permission for UOM*.
2. On the first morning, an *Item Manager* unticks **Allow Sales** on the things that are never sold, such as ingredients and cleaning: in the Item list tick them, then **Actions** → **Edit**. The first click on **Value** can be lost: look at the tick before you press **Update**.

What the app's role may do, and no more:

- on the record types the app adds, read, write, create and delete the lines, and read and create the check records (`permissions` in `manifest.json`);
- from `role_rights`, read POS Profile, Item, Item Group, Item Price, Bin (stock), Selling Settings (whether the till falls back to the default price list) and System Settings (the site's clock).

It asks for price rows without their rate: the till says what it charges. It reads no customer, supplier, cost or sale, and keeps nothing between runs.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s87_missing_prices/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s87_missing_prices/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Make an item with no price, receive one at a store, then run `python3 service/app.py --check service/.env.local`: it is in **Missing price**, *No price on this list*.
- Open the line and click the address under **Add the price**. Type the rate, save, then run `--pass`: the line is gone.
- Add a price for the case only to another listed item and run `--pass`: its line now reads *Other unit or pack*.

## What it does not do

- It changes no price and no item, and it does not stop the sale: the till still rings the item at 0 until somebody adds the price.
- It checks the unit a tap rings, not every unit a barcode names.
- It leaves out items ticked *Is Gift Card*, *Open Price* or *Sold Only As An Option*, items with a price of 0, and it does not count a price made for one customer: an item with no other price is listed.
- It checks prices only, not barcodes or tax.
- A price list shows at most 500 lines at a time. The rest follow at the next night's check, as those are put right.
- An item with nothing on hand or on order, and no movement in 30 days, is not asked about until it moves again. One already listed stays.

## Make it your own

The app's prefix is a setting (`MSP_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. A copy moves no records: its first night makes the list again.

## Versions

### 0.1.1

- The help names the role that works beside *Sales Master Manager* (*Stock User*), and what to do when a tap rings a case priced only by several. The link names no unit: iVendNext's price form fills in the item's stock unit over it. Two of the *Why* texts are shorter (*Other unit or pack*, *Outside its dates*), so that the list shows them whole.

### 0.1.0

- First version in the kit: a nightly list of the items with no price at the till, by price list, with why, the stores and the stock; an hourly look that takes a line away once it is put right; one check record a night and one e-mail when there are new ones.
