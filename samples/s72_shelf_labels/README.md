# S72: Shelf labels (`pp_slp`)

This app gives each store a list of the shelf labels to reprint when prices change. The list is made every hour that prices change, and every morning that dated prices start or end. The store prints it from iVendNext Desk with the list's own **Print Labels**, the same way it prints labels from receiving.

The till charges a new price the moment it changes. Prices change in several ways: by hand in Desk, through an app such as *Derived price lists* or *Price change approvals*, or when a dated price starts or ends. Nothing tells a store which of its shelf labels now show the wrong price. iVendNext's label list (*Item Label Printing*) fills itself only from a goods receipt or a stock move.

Every hour this app's service reads each store's price list and makes one new **Item Label Printing** list for each store that has changes:

- **What it lists:** each item and unit whose price row changed since the store's last *Price changes* list, plus the dated rows that started or ended since then. A price on a variant's template lists its variants. A row for one customer, one supplier or one lot never counts, and the service never asks for one. A row dated for a later day counts on its day. A price that is already on an item's newest label of the last seven days is not listed again.
- **A wrong price taken back:** each pass also looks again at the labels of the store's lists of the last seven days. Where the price today is no longer the one on an item's newest label, the item is listed again. So the right label comes back whether somebody types over a wrong price, deletes its row, moves it to a later day or gives it to one customer.
- **Which items:** only items the store has a stock record for (even one now at zero).
- **The price:** what that store's till charges its walk-in customer today, before promotions. The unit a tap at the till rings (the item's *Default Sales Unit of Measure*, else its stock unit) takes the till's own answer. Each store's own till is asked for its own items: two stores on one price list can charge two prices, because each store's walk-in customer (**Cash Customer** on its warehouse) may have a price, or a whole price list, of its own. A store with no till takes the general price. For any other unit, it is the newest row in force today for that unit, else a row with no unit, else the unit price times the unit's size; a variant with no row takes its template's.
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
- **What counts as a change:** `slp.changes_for` (since the last list, a dated price on its day, a price that ended), and how far back labels are looked at again (`slp.LOOK_AGAIN_DAYS`).
- **The label row:** `slp.label_rows` (quantity 1; the barcode; the item's name).
- **The names:** `SLP_PREFIX` names the fields and roles for the service.

More: the [recipe](../../recipes/shelf_labels.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets, in this order:**

1. Give the role **Labels** (its full name is *PP SLP Labels*) to the people who print labels. Each needs a Desk login (*Is Desk User*), and a user permission on their own store: without it they see every store's lists. Head office gets the role with no store permission, to see every store's lists.
2. Give each store a label format. Set **Shelf label format** on the store (its warehouse): the label stock in that store's printer. If it is left blank, the app uses iVendNext Handheld's **Default Label Format** on the store; if that is blank too, it uses the site's only label format. A store with none of these gets no list: if a store gets no list, check its format first. Setting it needs a role that may change a warehouse, such as *Item Manager*: with *System Manager* alone, opening the warehouse shows *Page warehouse not found*.
3. Each morning, the store opens **Item Label Printing** (in the **Retail** side menu, or by a Desk search), opens each list marked **Price changes** since it last printed, oldest first (*Price changes up to* says when), and presses **Print Labels** on each. Each list holds the prices of its own hour, so printing an older list after a newer one would put an old price back. **Print Labels** sends the list to the **iVendNext Label Printing Utility** on that computer and shows nothing on screen: if no labels come out, start that program and press again. The [recipe](../../recipes/shelf_labels.md) shows each screen.

A store is a warehouse that an enabled POS Profile sells from, or one marked a retail store. Its price list is the one its POS Profiles sell from; where they sell from two, the warehouse's own *Selling Price List*, else the first profile's by name.

What the app's role may do, and no more (`role_rights`):

- read Warehouse, POS Profile, Item, Item Price, Bin (whether a store stocks an item), Thermal Label and System Settings (the site's time zone);
- read and create label lists.

It writes no price and no stock, and reads no customer and no sale. Every price row it asks for is a general one, never one for a customer, a supplier or a lot. The till's answer is what a store charges its walk-in customer, which is its shelf price. The role *Labels* may read and print the lists, and pick a store or a label format, but change nothing.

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
- A change to a price made for a store's own walk-in customer makes no list by itself: print that label from the till. The label carries that price when the item's general price changes.
- A walk-in customer with a price list of its own (or its customer group's) rings that list at the till. From iVendNext 27.1.0 the till's own answer is that list's price, in the till's currency, and that store's labels carry it. On 26.12.0 the till answers from the POS Profile's list, so that one store's labels show that list's price, **not** what its till charges: print them at its till. A change on the walk-in customer's list alone makes no list by itself.
- After an update from 26.12.0 to 27.1.0, or after you change a store's **Cash Customer** or that customer's price list, print that store's labels at its till: the prices did not change, so a list may not come, and its old lists carry the old prices.
- **A price list in another currency than the till's:** from iVendNext 27.1.0 the till's own answer is in the till's currency. On 26.12.0 it is the list's figure as it stands, so print that store's labels at its till. In a unit other than the one a tap rings, and at a store with no till, the label shows the list's figure on both.
- In a unit other than the one a tap rings, the label carries the general price, even where the store's walk-in customer has a price of its own for that unit.
- A pass has 15 minutes, and a store's list is written as soon as its till has answered: a pass cut short keeps the stores it finished, and the next one goes on. On the test bench, 30 stores with 200 changed prices took 7 seconds and 100 stores with 1,000 changed prices about two minutes. An hour with nothing to change took a few seconds and asked no till.
- A wrong price taken back more than seven days after its label was listed makes no list: print that label at the till. A chain with more than 200,000 labels in seven days looks back less far, its newest lists first.
- An item sold in a pack that has no price of its own (the till rings the unit price times its size) is listed in its unit when the unit price changes, not in its pack: print the pack's label at the till.
- An item left with no price at all gets no label: take its old one off the shelf.
- A weighed item's label carries a plain barcode here: the label that carries its price is printed at the scale, as today.
- With Selling Settings' fallback to the default price list switched on, a change on the default list reaches only the stores whose own list prices the item.
- A process that saves price rows again without changing them lists those items again, unless a list of the last seven days already holds them at that price.
- Electronic shelf labels need a partner's connector.
- Each store needs the label printer's desktop utility, as for any label printed from Desk.

## Make it your own

The app's prefix is a setting (`SLP_PREFIX`). `tools/manifest/rename.py` makes your copy in one step. The app keeps nothing of its own between passes, so a copy moves no records.

## Versions

### 0.4.0

- **Each store's own till is asked for its own items.** 0.3.0 asked one store's till for the whole price list, except for items that some customer has a price of its own for. A walk-in customer can also have a whole price list of its own (an airport store, a trade counter), and from iVendNext 27.1.0 the till answers from it. If that store was the one asked, every store on the price list got its prices. In a copy, take `slp.py` and `service/app.py` again before your retailers move to 27.1.0.
- **A wrong price taken back brings the right label back,** also when its row was deleted, moved to a later day or given to one customer. Each pass looks again at the labels of the last seven days.
- A store's list is written as soon as its till has answered. A till that does not answer leaves its own store for the next pass.
- A price saved again unchanged is not listed again when a list of the last seven days already holds it.
- The app is called **Shelf labels**, and its role reads **Labels**. The names in the system stay. No new right or field. The service brings the right labels to a site on an earlier manifest as well; the new title and the role's name come with manifest 0.4.0.

### 0.3.0

- The service asks for no price made for one customer, one supplier or one lot. Earlier versions asked for every price row on the list and dropped those after they had arrived.
- Each store's labels carry what that store's own till charges. Earlier versions asked one store's till for the whole price list, so where stores' walk-in customers have prices of their own, one store's labels could carry another's price. Labels already printed are not corrected by themselves: the [recipe](../../recipes/shelf_labels.md#print-a-stores-labels-again) shows how to print them again.
- An item sold in a pack takes the till's own answer for the pack too.
- The names in a read are cut by the length of the address as sent, which a site limits to 4,094 bytes.
- No new right, field or role; a list made by an earlier version is where a store's next one starts. The service brings all of it to a site on manifest 0.2.0 as well.

### 0.1.0

- First version in the kit. Every hour, one label list per store whose prices changed: the price that store's till charges today, only the items it stocks, each store's label format, and the *Price changes* mark.
- Manifest 0.2.0: the label list shows each list's **Store**, so head office tells the lists apart without opening them (`property_setters`: the engine's own field, put on its list; it shows on every label list, those made from a receipt too). The role **PP SLP Labels** has that one name everywhere: the install screen called it *Shelf label printing*. An update from manifest 0.1.0 brings both and asks nothing new. The service is unchanged.
