# S72: Shelf labels for price changes (`pp_slp`)

This app gives each store a list of the shelf labels to reprint when prices change. The list is made every hour that prices change, and every morning that dated prices start or end. The store prints it from iVendNext Desk with the list's own **Print Labels**, the same way it prints labels from receiving.

The till charges a new price the moment it changes. Prices change in several ways: by hand in Desk, through an app such as *Derived price lists* or *Price change approvals*, or when a dated price starts or ends. Nothing tells a store which of its shelf labels now show the wrong price. iVendNext's label list (*Item Label Printing*) fills itself only from a goods receipt or a stock move.

Every hour this app's service reads each store's price list and makes one new **Item Label Printing** list for each store that has changes:

- **What it lists:** each item and unit whose price row changed since the store's last *Price changes* list, plus the dated rows that started or ended since then. A price on a variant's template lists its variants. A row for one customer, one supplier or one lot never counts. A row dated for a later day counts on its day. What the last list already holds at the same price is not listed again.
- **Which items:** only items the store has a stock record for (even one now at zero).
- **The price:** what that store's till charges today. For an item sold in one unit, the price comes from the till's own pricer. For any other unit, it is the newest row in force today for that unit, else a row with no unit, else the unit price times the unit's size; a variant with no row takes its template's.
- **Each row:** quantity 1, the item's barcode for that unit (else its barcode with no unit), and the item's name.
- **The list:** the store's label format, and **Price changes up to**, the moment the list covers changes up to. The app never changes a list after it makes it, so a printed list never grows.

A blue **Price changes** mark labels the app's lists on the label list. Each list's **Store** shows beside it. Tapping the mark shows only the app's lists, and **Filter** with **Store** shows one store's.

![A list made by the app: the store, its label format, Price changes up to, and one label for each item at its new price](screenshots/03_list.png)

**Industries:** Electronics and phones, Grocery, Pharmacy

**When to use it:** a retailer with shelf labels and more than a few stores wants each store to reprint exactly the labels whose price changed, without anyone remembering to look.

## Start from it

```bash
ivn new acme_labels --from s72
```

## What to change

What a partner usually changes:

- **How often:** `app.json`'s `schedule` (every hour).
- **What counts as a change:** `slp.changes_for` (since the last list, a dated price on its day, a price that ended).
- **The label row:** `slp.label_rows` (quantity 1; the barcode; the item's name).
- **The names:** `SLP_PREFIX` names the fields and roles for the service.

More: the [recipe](../../recipes/shelf_labels.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets, in this order:**

1. Give the role **PP SLP Labels** to the people who print labels. Each needs a Desk login (*Is Desk User*), and a user permission on their own store: without it they see every store's lists. Head office gets the role with no store permission, to see every store's lists.
2. Give each store a label format. Set **Shelf label format** on the store (its warehouse): the label stock in that store's printer. If it is left blank, the app uses iVendNext Handheld's **Default Label Format** on the store; if that is blank too, it uses the site's only label format. A store with none of these gets no list: if a store gets no list, check its format first. Setting it needs a role that may change a warehouse, such as *Item Manager*: with *System Manager* alone, opening the warehouse shows *Page warehouse not found*.
3. Each morning, the store opens **Item Label Printing** (in the **Retail** side menu, or by a Desk search), opens each list marked **Price changes** since it last printed, oldest first (*Price changes up to* says when), and presses **Print Labels** on each. Each list holds the prices of its own hour, so printing an older list after a newer one would put an old price back. **Print Labels** sends the list to the **iVendNext Label Printing Utility** on that computer and shows nothing on screen: if no labels come out, start that program and press again. The [recipe](../../recipes/shelf_labels.md) shows each screen.

A store is a warehouse that an enabled POS Profile sells from, or one marked a retail store. Its price list is the one its POS Profiles sell from; where they sell from two, the warehouse's own *Selling Price List*, else the first profile's by name.

What the app's role may do, and no more (`role_rights`):

- read Warehouse, POS Profile, Item, Item Price, Bin (whether a store stocks an item), Thermal Label and System Settings (the site's time zone);
- read and create label lists.

It writes no price and no stock, and reads no customer and no sale. *PP SLP Labels* may read and print the lists, and pick a store or a label format, but change nothing.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s72_shelf_labels/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s72_shelf_labels/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Change an item's price on a store's price list in Desk.
- Within the hour, **Item Label Printing** has a new list for each store that sells from that list and stocks the item. The list is marked **Price changes** and holds the item at its new price.
- Make a price for an item that starts tomorrow. Tomorrow's first pass after midnight lists it, before the store opens.

## What it does not do

- A promotion is worked out at the till, so it is not on these labels.
- A price row deleted by hand leaves nothing to read: print that one label from the till, which uses the till's own price.
- A weighed item's label carries a plain barcode here: the label that carries its price is printed at the scale, as today.
- With Selling Settings' fallback to the default price list switched on, a change on the default list reaches only the stores whose own list prices the item.
- A process that saves price rows again without changing them lists those items again, unless the store's last list already holds them at that price.
- Electronic shelf labels need a partner's connector.
- Each store needs the label printer's desktop utility, as for any label printed from Desk.

## Make it your own

The app's prefix is a setting (`SLP_PREFIX`). `tools/manifest/rename.py` makes your copy in one step. The app keeps nothing of its own between passes, so a copy moves no records.

## Versions

### 0.2.0

- The label list shows each list's **Store**, so head office tells the lists apart without opening them (`property_setters`: the engine's own field, put on its list). It shows on every label list, those made from a receipt too.
- The role has one name, **PP SLP Labels**, on the install screen, in the user's roles and here. The install screen called it *Shelf label printing*.
- An update from 0.1.0 brings both and asks nothing new. The service is unchanged.

### 0.1.0

- First version in the kit. Every hour, one label list per store whose prices changed: the price that store's till charges today, only the items it stocks, each store's label format, and the *Price changes* mark.
