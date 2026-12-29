# S72: Shelf labels (`pp_slp`)

This app keeps a store's shelf labels at the price its tills charge, in three ways:

- **It lists the labels to reprint when prices change.** Each store gets a list every hour that prices change, and every morning that dated prices start or end. The store prints it from iVendNext Desk with the list's own **Print Labels**, the same way it prints labels from receiving.
- **It checks the labels on the shelf.** Staff open the page **Shelf price check**, scan a label and see what the till charges. One tap says the label is right; if it is wrong, they type what it says. **Done** gives the round's pass rate and puts the wrong and missing labels on one list to print.
- **It keeps a price file for the systems that show prices.** A store that asks for one gets a CSV file for its electronic shelf labels, one for its counter scales, or both, brought up to date within the hour of a price change. The retailer's own computer collects them with a key.

## The lists

The till charges a new price the moment it changes. Prices change in several ways: by hand in Desk, through an app such as *Derived price lists* or *Price approvals*, or when a dated price starts or ends. Nothing tells a store which of its shelf labels now show the wrong price. iVendNext's label list (*Item Label Printing*) fills itself only from a goods receipt or a stock move.

Every hour the app's service reads each store's price list and makes one new **Item Label Printing** list for each store that has changes:

- **What it lists:** each item and unit whose price row changed since the store's last *Price changes* list, plus the dated rows that started or ended since then. A price on a variant's template lists its variants. A row for one customer, one supplier or one lot never counts, and the service never asks for its price. One exception: a price made for the store's own walk-in customer (**Cash Customer** on its warehouse) is what that store's till charges, so its change lists the unit a tap rings. The service asks which item and when, and the till says the price. A row dated for a later day counts on its day. A price that is already on an item's newest label of the last seven days is not listed again.
- **A store that moves to another price list:** no price row changed, yet its tills charge the new prices at once. Each list says the price list it was made from (*Price list*), so the store's next list holds every label whose price is not the same on both. It can also hold a few labels that read the same: items the walk-in customer has a price of its own for, and prices the old list changed just before.
- **A wrong price taken back:** each pass also looks again at the labels of the store's lists of the last seven days. Where the price today is no longer the one on an item's newest label, the item is listed again. So the right label comes back whether somebody types over a wrong price, deletes its row, moves it to a later day or gives it to one customer.
- **A pack at the unit's price:** a pack with no price of its own rings the unit's price times its size, so a change to the unit's price puts the pack's label out of date too. The pack is listed with its unit when it is the pack a tap rings (*Default Sales Unit of Measure*), or when a shelf price check has met its label at that store. Other packs, such as a supplier's outer case, get no label.
- **Which items:** only items the store has a stock record for (even one now at zero).
- **The price:** what that store's till charges its walk-in customer today, before promotions. The unit a tap at the till rings (the item's *Default Sales Unit of Measure*, else its stock unit) takes the till's own answer. Each store's own till is asked for its own items: two stores on one price list can charge two prices, because each store's walk-in customer (**Cash Customer** on its warehouse) may have a price, or a whole price list, of its own. A store with no till takes the general price. For any other unit, it is the newest row in force today for that unit, else a row with no unit, else the unit price times the unit's size; a variant with no row takes its template's. A price with a *Packing Unit* (26.00 a case by the five) is not the price of one: the row is passed over, as the till passes over it, and a unit priced only by the pack gets no label.
- **Each row:** quantity 1, the item's barcode for that unit (else its barcode with no unit), and the item's name.
- **The list:** the store's label format, and **Price changes up to**, the moment the list covers changes up to. The app never changes a list after it makes it, so a printed list never grows.

A blue **Price changes** mark labels the app's lists on the label list. Each list's **Store** shows beside it. Tapping the mark shows only the app's lists, and **Filter** with **Store** shows one store's.

![A list made by the app: the store, its label format, Price changes up to, and one label for each item at its new price](screenshots/03_list.png)

## The shelf price check

A page in iVendNext Desk, for any Desk user, on a handheld in its browser or on a PC. The person picks their store once on each handheld or PC.

1. **Scan the label.** The page shows the item, and in large figures **Price before promotions** with its unit. If the label is for another unit of the item, tap it beside **Other unit**. With no barcode, type the item's name.
2. **Tap one:** **Label is right**; **Label is wrong**, then type the price on the label and **Save**; **No label**; or **Promotion or markdown tag**. A label nobody answered waits under **Not answered**, and **Take back** undoes a slip.
3. **Done**, once. The page says how many labels were compared, how many were right, how often the till charges more than the label, and how many labels are on a list to print.

![A label scanned on a phone: the item, its price before promotions with its unit, and the four answers; under it the round's checks, each with Take back](screenshots/04_check_scan.png)

![What Done says: the share of labels that were right, how often the till charges more, and how many labels are on a list to print](screenshots/05_check_done.png)

What it counts, and what it does not:

- **The rate** is right ÷ (right + wrong), of the labels they chose to check. It is not the rate of the store. Every scan is one label: an item on two shelves is two labels.
- **Counted beside the rate, not in it:** a missing label, a promotion's or markdown's tag, and a label whose price the app cannot be sure of.
- **A wrong label stays counted** after it is printed again. The next round sees the new one right.
- **Not compared.** The price of the unit a tap rings is the till's own answer. For any other unit the app works the price out from the price rows, and compares the label only when those rows give the till's own answer for the unit a tap rings, and the store's walk-in customer has no price of its own on the item. Where the price list is in another currency than the till and the till's answer is not converted (release 26.12.0), no unit is compared. Otherwise the page says *Not compared* and sends the person to a till.
- **The list** holds the wrong and missing labels that stand, at the till's price at **Done**. Done twice makes one list. It is marked **Shelf check** on the label list, and it leaves *Price changes up to* blank: that field is where the store's next hourly list starts, so a round never hides a price change.
- **A round** is one person's, at one store. It ends at **Done**, or two hours after its last check reached iVendNext, when the hourly pass ends it and makes its list.
- **With no signal** a check waits on the device. **Send again** sends it, and a check made before **Done** and sent after it is added up in its own round.

![The label list of one store: the round's lists marked Shelf check, the hourly ones marked Price changes](screenshots/06_two_marks.png)

Two reports read the checks: *Shelf price checks by store* (one line a round, with its rate) and *Shelf labels found wrong* (which items, where, by how much).

## The price files

Two ticks on a store's warehouse, both off: **Shelf label file** and **Scale file**. Each ticked store has a record, **Price file**, for each kind. The record holds the file, when it was made, how many rows it has and what was left out. It is made once and changed in place, so there is nothing to delete, and a system that was off for a week takes the newest.

**⛔ The scale file is money.** A scale prints its price into the pack's barcode, and the till charges the price on the label, less any promotion, without looking the price up. So a price is in a scale file only where it is certain:

- **The till says it.** Each price is the store's own till's answer in that pass, never a price row.
- **Only a till of release 27.1.0 or later.** Its answer names the currency of the price list it used (`price_list_currency`). Release 26.12.0's answer has no such key, and may be another price than that till charges a walk-in customer. There the record stays empty and says why, and after the update the file starts by itself.
- **Only in the till's own currency,** and only where every till of the store sells from one price list in one currency.
- **Only items the till charges by their label:** ticked *Is Weighted Item*, or linked to a barcode mask. Each is kept by the kilogram, the pound or the piece.
- **Only a price the till can keep.** The till rounds a price to its currency's decimals before it multiplies by the weight. So a price with more decimals than that (12.346) is left out, and the app rounds nothing.
- **One item a number.** Two items with one **Scale number** (a field the app adds to the item) are both left out. So are an item and another whose code or barcode is that number.

**Left out** names each item that is not in the file and says what to do. An item that was in the file and is gone is named first, for seven days, because the scale may still hold it. The person named in **Tell** gets a bell in Desk when a line is added.

**A file with no rows never reaches a scale.** The script writes nothing for it, and ends with an error.

The columns of a scale file: `store, plu, item, barcode, name, unit, price, currency, shelf_life_days`. `plu` is the **Scale number**, blank where the item has none; `unit` is `kg`, `lb` or `pc`; `shelf_life_days` is the item's *Shelf Life In Days*.

**The shelf label file** holds what the store would get a label for if every price had changed: the unit a tap rings, and every other unit with a price of its own on the store's price list. It is made anew each morning, by the function that makes the lists, and brought up to date each hour. Its columns: `store, item, barcode, name, unit, price, currency`. `currency` is blank where the till did not say it (release 26.12.0, a store with no till, a price list in another currency). The till charges its own price, whatever an electronic label shows.

**The collecting script** is [`collect/price_files.py`](collect/price_files.py), about 100 lines of plain Python, with its settings in [`price_files.example.json`](collect/price_files.example.json) beside it. It signs in as a user with the role **Price file reader**, whose role gives it the price files and nothing else (like every Desk user, it can also list the names, groups and descriptions of items, and the names of users). It writes each file whole, in one step, and ends with an error when a file has no rows, did not arrive whole, or has not been made anew for 26 hours.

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
- **The check:** `shelf.py` says what an answer counts as (`judge`), what the rate is (`tally`) and what the round's list holds (`to_print`). The page's words are in `service/page.html` and `service/page.js`.
- **The files:** `pricefiles.py` says which stores and items a file holds (`scale_store`, `not_on_a_scale`, `clashes`) and its columns (`COLUMNS`). A label maker's or a scale maker's own format is a partner's version. Keep the rules on the scale file: each one stops a pack from being charged at a price the till would not ring.
- **The names:** `SLP_PREFIX` names the fields and roles for the service.

More: the [recipe](../../recipes/shelf_labels.md).

**Who needs a licence:** a Desk user for each person who uses it: who checks labels, who prints, who reads the reports, who looks after a price file. The user that the collecting script signs in as takes one too; one serves the chain.

**The customer sets, in this order:**

1. Give the role **Labels** (its full name is *PP SLP Labels*) to the people who print labels and to the store managers. Each needs a Desk login (*Is Desk User*), and a user permission on their own store: without it they see every store's lists and checks. Head office gets the role with no store permission, to see every store's lists. The role opens both reports too, for the same stores.
2. Give each store a label format. Set **Shelf label format** on the store (its warehouse): the label stock in that store's printer. If it is left blank, the app uses iVendNext Handheld's **Default Label Format** on the store; if that is blank too, it uses the site's only label format. A store with none of these gets no list: if a store gets no list, check its format first. Setting it needs a role that may change a warehouse, such as *Item Manager*: with *System Manager* alone, opening the warehouse shows *Page warehouse not found*.
3. People who check labels need a Desk login, with any role you give store staff. On each handheld or PC, open Desk, search *Partner page*, choose **Open Partner page**, open **Shelf price check** and bookmark it.
4. Each morning, the store opens **Item Label Printing** (in the **Retail** side menu, or by a Desk search), opens each list marked **Price changes** or **Shelf check** since it last printed, oldest first, and presses **Print Labels** on each. Each list holds the prices of its own hour, so printing an older list after a newer one would put an old price back. **Print Labels** sends the list to the **iVendNext Label Printing Utility** on that computer and shows nothing on screen: if no labels come out, start that program and press again. The [recipe](../../recipes/shelf_labels.md) shows each screen.
5. **For price files:** tick **Shelf label file** or **Scale file** on the store's warehouse. A person with a role such as *Item Manager* gives each counter item its **Scale number**, one for every store. Name a person in **Tell** on the store's scale file. Make a user with the role **Price file reader**, press **Generate Keys** on it, and give the key to whoever sets up the script. In the script's settings, `record` is the full name of the record type: `PP SLP Price file` here, `IVENDNEXT SLP Price file` for the app from the App library. The [recipe](../../recipes/shelf_labels.md#the-price-files) has the steps.

A store is a warehouse that an enabled POS Profile sells from, or one marked a retail store. Its price list is the one its POS Profiles sell from; where they sell from two, the warehouse's own *Selling Price List*, else the first profile's by name.

What the app's role may do, and no more (`role_rights`):

- read Warehouse, POS Profile, Item, Item Price, Bin (whether a store stocks an item), Thermal Label and System Settings (the site's time zone);
- read and create label lists;
- read, write and create its own three record types: the rounds, the labels checked and the price files.

It writes no price and no stock, and reads no customer and no sale. Every price it asks for is a general one, never one for a customer, a supplier or a lot. Of a price made for a store's own walk-in customer it asks which item and when, and never the price: the till's answer is what a store charges its walk-in customer, which is its shelf price. The service never reads **Tell**. The role *Labels* may read and print the lists, read and report on the checks, pick a store or a label format, and read a price file and name a person in **Tell**. It changes nothing else.

The page's address goes in the manifest twice, in `allowed_urls` and in the page's entry (`extension_subscriptions`): a Desk page that sends the signed-in user. The page holds no secret. The site signs who opened it, and the service gives the page a session for a shift.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s72_shelf_labels/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s72_shelf_labels/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Change an item's price on a store's price list in Desk.
- Within the hour, **Item Label Printing** has a new list for each store that sells from that list and stocks the item. The list is marked **Price changes** and holds the item at its new price.
- Open **Shelf price check**, scan two labels, call one wrong and tap **Done**: the rate is 50.0%, and one list marked **Shelf check** holds the wrong label at the till's price.
- Tick **Shelf label file** on a store. Within the hour its **Price file** holds every item it stocks that has a price.
- Make a price for an item that starts tomorrow. Tomorrow's first pass after midnight lists it, before the store opens.

## What it does not do

- A promotion is worked out at the till, so it is not on these labels, and a shelf price check does not compare a promotion's or a marked-down batch's tag. To check one, scan the item or its batch at a till: **Print label**, on the item's card there, prints one at the till's price.
- The shelf price check cannot tell which of the two is wrong. If the till's price is the wrong one, tell the pricing team before you print.
- A label with its price inside the barcode (a scale's label) is not read: search the item by name.
- A price list ticked *Price Not UOM Dependent*, and a set whose default sales unit is a pack, can show a price the till does not charge.
- The page lists every store, whatever user permission the person has on one.
- A walk-in customer with a price list of its own (or its customer group's) rings that list at the till. From iVendNext 27.1.0 the till's own answer is that list's price, in the till's currency, and that store's labels carry it. On 26.12.0 the till answers from the POS Profile's list, so that one store's labels and shelf price checks go by that list's price, **not** by what its till charges: print and check them at its till. A change on the walk-in customer's list alone makes no list by itself.
- After an update from 26.12.0 to 27.1.0, or after you change a store's **Cash Customer** or that customer's price list, print that store's labels at its till: the prices did not change, so a list may not come, and its old lists carry the old prices.
- **A price list in another currency than the till's:** from iVendNext 27.1.0 the till's own answer is in the till's currency, at the rate in *Currency Exchange*. Where the site has no rate for that currency, the answer is the list's figure and nothing says so: enter the rate first. After you change a rate, print that store's labels at its till: only labels of the last seven days are looked at again. On 26.12.0 it is the list's figure as it stands, so print that store's labels at its till; the shelf price check says *Not compared* there. In a unit other than the one a tap rings, and at a store with no till, the label shows the list's figure on both.
- In a unit other than the one a tap rings, the label carries the general price, even where the store's walk-in customer has a price of its own for that unit.
- A pass has 15 minutes, and a store's list is written as soon as its till has answered: a pass cut short keeps the stores it finished, and the next one goes on. On the test bench, 30 stores with 200 changed prices took 7 seconds and 100 stores with 1,000 changed prices about two minutes. An hour with nothing to change took a few seconds and asked no till.
- A wrong price taken back more than seven days after its label was listed makes no list: print that label at the till. A chain with more than 200,000 labels in seven days looks back less far, its newest lists first.
- A pack with no price of its own that a tap does not ring is listed with its unit only once a shelf price check has met its label at the store. Until then, print it at the till.
- An item left with no price at all gets no label: take its old one off the shelf.
- A weighed item's label carries a plain barcode here: the label that carries its price is printed at the scale, as today.
- With Selling Settings' fallback to the default price list switched on, a change on the default list reaches only the stores whose own list prices the item.
- A process that saves price rows again without changing them lists those items again, unless a list of the last seven days already holds them at that price.
- **Electronic shelf labels that must confirm each change** need a partner's connector. The label file is one CSV file a store, collected from a folder.
- **A scale file needs release 27.1.0 or later.** One known case is wrong there: where a price list is switched off but still set on a store's walk-in customer, the till charges that list and tells the app the store's price. Take a price list off the customer, and its customer group, before you switch it off.
- **The scales hold what was last loaded.** Load each file as the whole list, so an item that is gone comes off. Unticking **Scale file** does not clear a scale. A pack that is already labelled is charged at its label, so give a new counter price a start date of tomorrow or later, and label what is left over again.
- **Promotions, lot prices and quantity prices are in neither file.** The till takes a promotion off a scale label's price by itself. Label a marked-down lot at its own price by hand.
- **The scale prints the item's barcode or its item code** as the item part of the label, because the till finds the item by that part. Where a scale can print only its own number there, add that number to the item as a barcode, exactly as the label has it, with any zeros in front.
- The till reads a scale's label through a *Barcode Mask* that matches it. The retailer makes that mask; the app does not.
- A till whose POS Profile lists item groups refuses an item outside them: keep such items off that store's scales.
- **Print the weight on a counter label as well as the price:** a label with a price and no weight takes one whole unit from stock.
- When a price row is deleted, the shelf label file is right again within the hour where that price came in the last seven days, else the next morning.
- A site with more than 50,000 items on sale gets no shelf label file; the record says so. Its scale files are not affected.
- Each store needs the label printer's desktop utility, as for any label printed from Desk.

## Make it your own

The app's prefix is a setting (`SLP_PREFIX`). `tools/manifest/rename.py` makes your copy in one step. The app keeps its shelf price checks on the retailer's site; `tools/deploy/copy_records.py` moves them to a copy's record types.

## Versions

### 0.7.0

- **A store that moves to another price list gets the labels that changed.** The service looked for price rows that had changed, and a move changes none: the tills charged the new prices at once and no list came. Each *Price changes* list now says the price list it was made from (`pp_slp_price_list`, a new field on *Item Label Printing*). When the store sells from another one, the service reads both lists whole and lists every price that is not the same on both (`slp.moved`), each price that the old list changed after the store's last list, and each item for which the store's walk-in customer has a price of its own on either. Measured: a store of 20,000 items with 5,000 prices that differ, one list of 5,000 labels in 17 seconds. The stock records of the chain's other stores are dropped as they arrive, so one store of 200 that moves stays far inside a small function's memory.
- **From the first list after the update:** a list made before it says no price list, so a move before the store's next list is not seen. If a store moved before then, print its labels at its till, or check them with *Shelf price check*.
- In a copy, take `slp.py`, `service/`, `manifest.json` and `tests/` again. No new right.

### 0.6.1

- **Labels and price files are never made without the items' units.** When the app's role loses *Read* on Item, iVendNext gives no error: it lists the items without their stock unit, and barcodes without their item. A scale file then lost every item, and labels carried a price row's price with no barcode. A field that does not come back is now a right that is missing: the page says so, and a pass leaves each file as it is and writes in its *Left out* which rights to give back, so the person in *Tell* gets the bell. The next pass with the right makes the file again. ⚠ Until then the file holds the last prices it had. The page's **Test connection** reads one item, so it fails too.
- The service alone: in a copy, take `pricefiles.py`, `service/` and `tests/` again, with the kit's `tools/app_template`. The manifest is unchanged.

### 0.6.0

- **Price files for electronic shelf labels and counter scales:** two ticks on a store's warehouse, a scale number on the item, the record *Price file* with a bell to one person, the role *Price file reader*, and a script that collects the files. No new right on the retailer's own records. The update asks for consent once, for the new fields, record type, role and bell.
- A site that has not taken the update keeps its label lists as they were.
- The service, in a copy: take `pricefiles.py`, `service/filepass.py`, `service/app.py` and `slp.py`, and add the first two to `app.json`'s `package`.

### 0.5.1

- A scan is never lost when the cursor is outside the scan box (after a second tap where a button stood): the first key typed goes to the box. The service alone; the manifest stays 0.5.0.
- A call that names no site is refused (401) and no longer ends in an error.

### 0.5.0

- **Shelf price check:** a page to scan a store's shelf labels and compare them with the till, a pass rate for each round, one list of the wrong and missing labels, and two reports. The manifest gains two record types, the page, a field and a mark on the label list. No new right on the retailer's own records; the update asks for the page.
- **A label for one unit never carries a price by the pack.** An Item Price can carry a *Packing Unit*: 30.00 a case, and 26.00 a case by the five. In a unit other than the one a tap rings, and at a store with no till, the label took the newer row, 26.00, where the till rings 30.00 (since 0.1.0). In a copy, take `slp.py` again.
- **A pack at the unit's price** is listed when the unit's price changes, where a tap rings the pack or a shelf price check has met its label.
- **A change to a walk-in customer's own price** makes that store's list. The service asks which item and when, never the price.
- The service brings the three label fixes to a site on an earlier manifest as well.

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
