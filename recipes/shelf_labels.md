# Shelf labels

When a price changes, each store has to reprint the shelf labels that now show the wrong price. A store does not know which labels those are unless something tells it. This recipe builds a label list for each store, made on a schedule from the price changes, ready to print from iVendNext Desk. It also builds the check the other way round: a page where staff scan a shelf label, see what the till charges and say whether the label is right. And it keeps a file of each store's prices for the systems that show or print them: electronic shelf labels and counter scales. **Reference implementation:** `samples/s72_shelf_labels/`.

**Doors it uses:**

- a hosted service that runs on a schedule;
- the record API, read and written as the app's own user;
- the till's own price for an item, `/api/method/ivendnext_mpos.api.v1.item_prices`;
- a Desk page (`extension_subscriptions`, *Desk page*) that sends the signed-in user, and the till's own lookup of a scanned code, `/api/method/ivendnext_mpos.api.v1.scan_barcode`;
- a manifest (a file of data, not code) with three record types (a round of checks, each label checked, and a store's price file), two reports, two fields on the label list, three on Warehouse and one on Item, a notification, three list marks, the label list's own *Store* field shown on its list (`property_setters`), the app's roles and rights, and a feed registration that makes the app's user (it follows only label formats, saved now and then, and reads none of it).

It adds nothing to the till.

**Who meets it:** whoever prints labels in each store (a few taps each morning); whoever walks the aisles to check them (one scan and one tap a right label); the store manager, who reads each round's rate; head office, who taps the *Price changes* mark to see the app's lists, each with its *Store* beside it.

**Who needs a licence** for *Shelf labels*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the fields *Price changes up to* and *Price list* on Item Label Printing, the field *Shelf label format* on Warehouse, the *Store* column on the label list, the role *Labels* (its full name is *PP SLP Labels*), and a separate user for the app with a role of its own.
2. **Give the role *Labels*** to the people who print labels: each needs a Desk login and a user permission on their own store (without it they see every store's lists).
3. **Give each store a label format.** Set *Shelf label format* on the store, as a user who may change a warehouse (*Item Manager*; with *System Manager* alone, opening the warehouse shows *Page warehouse not found*). If it is blank, the app uses iVendNext Handheld's *Default Label Format*, else the site's only label format.

   ![A store's warehouse with its Shelf label format set](../samples/s72_shelf_labels/screenshots/01_store_format.png)
4. **Each morning,** open *Item Label Printing* (the **Retail** side menu), open each list marked *Price changes* or *Shelf check* since you last printed, oldest first, and press **Print Labels** on each. It sends the list to the **iVendNext Label Printing Utility** on that computer and shows nothing on screen: if no labels come out, start that program and press again.

   ![A store's label list with the Price changes mark, its format, its store and Price changes up to, for a user with that store's permission](../samples/s72_shelf_labels/screenshots/02_store_lists.png)

   ![A list made by the app: the store, its label format, Price changes up to, and each item at its new price](../samples/s72_shelf_labels/screenshots/03_list.png)

5. **Check the labels on the shelf.** Open Desk, search *Partner page*, choose **Open Partner page** and open *Shelf price check* (bookmark it on each handheld). Scan a label, tap what you see, and tap **Done** at the end.

   ![A label scanned on a phone: the item, its price before promotions with its unit, and the four answers](../samples/s72_shelf_labels/screenshots/04_check_scan.png)

   ![What Done says: the share of labels that were right, and how many labels are on a list to print](../samples/s72_shelf_labels/screenshots/05_check_done.png)

## The check

**The price beside the label is the hard part.** `price_check` is the call made for a scanned label, and on 26.12.0 it refuses an app's user. Two reads do work there:
- **the unit a tap rings:** the till's own `item_prices`;
- **any other unit** (a six-pack scanned by its own code): the dated rule on the general price rows, as the hourly lists use it. It cannot see the default price list, a list of the walk-in customer's own, or another currency. So the service also works out the unit a tap rings by the same rule and compares that with the till's answer (`slp.sure`). Where the two differ, or the walk-in customer has a price of its own on the item, the page says *Not compared*. **A check that is sometimes wrong is worse than one that says it cannot tell.**

From release 27.1.0 [`price_check`](../contracts/pages/price_check.md) answers an app's user too, and names the offer on the item. A new call, [`unit_price`](../contracts/pages/one_figure.md#one-units-price), answers what a till rings for one unit now, today's promotion on the item included, for a pack too.

Use one function for the lists and the check. With two, a label could be printed at one price and called wrong at the other every morning.

**The rate** is right ÷ (right + wrong). Keep missing labels, promotion tags and labels you could not compare beside it, and say that it is the rate of the labels they chose. A wrong label stays counted after it is printed again, or every store would report 100%.

**The round's list:**
- ⛔ leaves *Price changes up to* blank. The hourly pass takes a store's newest value of that field as the start of its next list, so a round that filled it would hide every price changed before it;
- carries the till's price at **Done**, not at the scan;
- has one row an item and unit, with the number of labels as its quantity. The label printer adds rows of one item and unit together and prints one price;
- holds only what the round's earlier lists do not, so **Done** twice, or a check that arrives late, never prints a label twice. Add up one round at a time (`store.claim`): a page that gave up waiting may send a second **Done** while the first still runs.

**What a round printed is a label too.** A price typed wrong, printed by a round and put right before the next pass leaves nothing among the changes. So the hourly pass counts a round's label as the item's newest where its price differs from the last one listed.

**Every check has a key of its own,** made on the device before it is sent, and a unique field on the record: a check sent twice is kept once. A check made before **Done** and sent after it opens its round again.

**Keep the cursor for the scanner.** A scanner types where the cursor is. Put it back in the scan box after every button, and send the first key typed outside a box there too: a second tap where a button stood takes the cursor away, and the next scan would go nowhere.

**A round nobody ended** is ended by the hourly pass, two hours after its last check arrived. The pass does this before it looks at prices, so it happens on a day with no price change too.

## The price files

A store that asks for one has a CSV file of its prices in a record on the retailer's own site (*Price file*): one for its electronic shelf labels, one for its counter scales. The service writes it; a computer of the retailer's collects it with a key. The script talks to the retailer's own site and to nothing else.

**The setup, in this order:**

1. An *Item Manager* gives each counter item its **Scale number**: one number an item, for every store. An item on the scales is ticked *Is Weighted Item* or linked to a *Barcode Mask*, and is kept by the kilogram, the pound or the piece.
2. On the store's warehouse, tick **Shelf label file**, **Scale file** or both. Search Desk for **Price file**: the store's files come within the hour.
3. Name a person in **Tell**: they get a bell in Desk when an item drops out of the file.
4. Make a user with the role **Price file reader** (a Desk user). On its **Settings** tab, under **API Access**, press **Generate Keys**.
5. Put [`collect/price_files.py`](../samples/s72_shelf_labels/collect/price_files.py) and its settings file, `price_files.json` ([an example](../samples/s72_shelf_labels/collect/price_files.example.json)), on the computer beside the scales, with the site, the key, the folder and the files that computer collects. `record` is the full name of the record type: `PP SLP Price file` in the sample, `IVENDNEXT SLP Price file` for the app from the App library. Run it every hour, and let the scheduler tell somebody when it ends with an error.
6. Load each file as the whole list, so an item that is gone comes off. Load the scales in the morning, before opening, from a file made that day: a price dated for a day starts at midnight on the site's clock, and the service and the script each run on an hour of their own.
7. Set the scales to print the item's barcode or its item code as the item part of the label, because the till finds the item by that part, and the weight as well as the price. Where a scale can print only its own number there, add that number to the item as a barcode, exactly as the label has it. The till reads the label through a *Barcode Mask*, which the retailer makes first. Keep items off a store's scales that its tills refuse (a POS Profile that lists item groups).

⛔ **A scale file is money.** The till charges the price inside a scale's barcode without looking it up, so a wrong price in the file is a wrong price on the receipt. Five things to copy:

- **Ask the store's own till, in the same pass,** and never fall back to a price row. A label list may use the rows where the till was not asked; a scale file may not.
- **Know which till answered.** From 27.1.0 `item_prices` answers at the price list of the store's walk-in customer, in the till's currency, and names that list's currency in `price_list_currency`. Release 26.12.0 answers from the POS Profile's list, has no such key, and nothing tells you that the basket would ring another price. **So take an answer for money only when the key is there, and only when it is the till's own currency.** Look for the key, never for a version number.
- **Leave out what you cannot say, and say so.** An item the till would not read the label's price for, a unit no scale prices, a price with more decimals than the till keeps, two items with one scale number: each is left out and named, with what to do.
- **Never round.** The till rounds a price to its currency's decimals and then multiplies by the weight. At 12.346, ten kilograms are labelled 123.46 and booked at 123.50.
- **An empty file wipes a scale.** The scale system loads the file as its whole list. So a record that never had a file stays empty, one that can have none any more keeps its header line, and the script writes neither.

**One save is a whole file.** Each store is one record, saved once: a pass that is cut short leaves whole files, and the next one takes the oldest first. If the till answers for fewer items than you asked and does not say why, leave the file as it was.

**A field the site does not clean.** A site cleans a text value as HTML when it holds something like a tag, and an item named *Tea <small* on one row with a *>* on a later one would lose every row between them. Give the file a field of type **Code**: it comes back byte for byte.

**Save with `bulk_update`.** A plain save answers with the whole record, the person in *Tell* and the file with it. `/api/method/ivendnext_mpos.api.v1.bulk_update` answers only with what was refused. It answers 200 to a refusal, so read `failed_docs`.

**Someone must notice a file that stops.** The service writes each file once a day at least, changed or not. The script ends with an error for any file it has not seen made anew for 26 hours by its own clock, each file by itself: a fresh label file must not hide a scale file that stopped.

## Print a store's labels again

For a few items, print each label at that store's till. For everything since a day:

1. On **Item Label Printing**, filter by the store, and delete its lists marked *Price changes* that were made since that day, as an administrator (*System Manager*). Leave the last one made before it: the next pass starts where that list ended.
2. Within the hour the store has one new list: every item whose price changed since then, at the price its till charges today. A store with no earlier list left gets the last day's changes only. An item whose wrong price was deleted, moved to a later day or given to one customer is not on it, and neither is one that is back at the price on a list you kept: print those at the till. If the store's very first list needs printing again too, keep that one, delete the later ones, and print the first list's items at the till.

## The pass

Every hour, for each retailer, the service reads the following, side by side:
- the warehouses, the POS Profiles and the label formats;
- each store's newest *Price changes* list (the list API's `max` of *Price changes up to*, grouped by store), then the labels on its lists of the last seven days;
- the site's time zone.

**The stores.** A store is a warehouse that an enabled POS Profile sells from, or one marked a retail store. Its price list is the one its POS Profiles sell from; the warehouse's own *Selling Price List* wins when a profile uses it.

**The changes.** On each price list in use, the service reads the general rows changed since its stores' last lists, plus those dated to start or end since then. Every read of a price filters on *Customer*, *Supplier* and *Batch No* **not set** (`slp.GENERAL`), so the service never asks for a price made for one customer, except which items of the store's own walk-in customer changed, without the price. Filter at the read, never after it: a row you drop in your service has already left the retailer. A store's changes are:
- the items and units whose row changed since its last list, unless the row is dated to start on a later day;
- the rows that started since that list's day;
- the rows that ended before today;
- the unit a tap rings, where a price made for the store's own walk-in customer changed, started or ended. Ask for that customer's rows without the price (`slp.OWN_FIELDS`): the till says it;
- the pack beside its unit, where the pack has no price of its own and so rings the unit's price times its size: the pack a tap rings, and any pack a shelf price check has met at the store. Every other pack in the item's table may be a supplier's outer case that stands on no shelf.

A store with no list yet looks back a day. A price on a variant's template lists the variants.

**A store that moves to another price list.** The move changes no price row, and its tills charge the new list at once. So write on each list the price list it was made from (a Link field of your own on *Item Label Printing*). Where the store sells from another one at the next pass, read both lists whole and take every item and unit whose price in force is not the same on both (`slp.moved`), with what the old list changed since the store's last label list, and every item for which the store's walk-in customer has a price of its own on either list (ask which item, never the price). Compare for one unit: a price by the pack is not what one rings. The till then says each price as always.

**A wrong price taken back.** Reading what changed is not enough: a row that was deleted, moved to a later day or given to one customer leaves nothing among the changes, and the wrong label stays on the shelf. So the service also compares what it already printed with the price of today: for each label of the last seven days, an item's newest one, it works out the general price from the rows it reads, and asks the store's till where the two differ. Where the till's price is not the label's, the item is on the next list. So a till is asked again only about a label that is not the general price: every hour for a store whose walk-in customer has prices of its own, and not at all for the others while their labels are right.

**The price.** Only the items the store has a stock record for are listed. For each one, the service works out the price that store's till charges today:
- for the unit a tap rings (the item's *Default Sales Unit of Measure*, else its stock unit), the till's own `item_prices` (today's row, a variant's template, the default list). It answers for one POS Profile: the price that store charges its walk-in customer, **Cash Customer** on its warehouse. **Ask each store's own till for its own items, never one till for a whole price list:** two stores on one list can charge two prices, because a walk-in customer can have prices, or a price list, of its own (from iVendNext 27.1.0 the answer follows that list, in the till's currency; on 26.12.0 it does not, so that store's labels show the POS Profile list's price, not what its till charges). A till that does not answer leaves its own store for the next pass;
- for any other unit, the newest row in force today for the unit, else a row with no unit, else the unit price times the unit's size; a variant with no row takes its template's. **Ask for `packing_unit` and pass over a row that one unit does not fit:** 26.00 a case by the five is not the price of one case.

An item with no price today is left out.

**The list.** Each store with changes gets one new *Item Label Printing* list:
- its label format;
- one row per item and unit, with quantity 1, the price and the barcode;
- *Price list*, the price list the store sold from: the next pass knows by it that the store has moved;
- *Price changes up to*, set to the moment the pass took before it read the price rows. The next pass reads changes from two minutes before that mark, so a save stamped just before a pass and kept just after it is not lost; a price already on an item's newest label of the last seven days is not listed again. Write each store's list as soon as its till has answered: a pass that is cut short keeps the stores it finished.

The app never changes a list after it makes it.

## Limits

- A promotion is the till's, so it is not on the label.
- A store with no label format, because the site has several and the store has none set, gets no list: check its format first.
- A change on the price list of a store's own walk-in customer makes no list by itself (nor does an update from 26.12.0 to 27.1.0, or a new **Cash Customer**: print that store's labels at its till), and in a unit other than the one a tap rings the label carries the general price.
- A pack with no price of its own that a tap does not ring is listed only once a shelf price check has met its label at the store.
- The check does not compare a promotion's or a marked-down batch's tag, and cannot tell whether the label or the till is the wrong one. A label with its price inside the barcode is found by name.
- At a store whose walk-in customer has a price list of its own, 26.12.0 gives the app the POS Profile list's price, and nothing says so: check and print that store's labels at its till. Where the price list is in another currency than the till, the page says *Not compared* on 26.12.0.
- A wrong price taken back more than seven days after its label was listed makes no list, and an item left with no price at all gets no label. With Selling Settings' fallback to the default list on, a change on the default list reaches only stores whose own list prices the item.
- Where a store's price list is in another currency than its till, 26.12.0 answers the list's figure as it stands: print that store's labels at its till. From 27.1.0 the answer is in the till's currency, at the rate in *Currency Exchange*; with no rate there it is still the list's figure, and nothing marks it, so enter the rate first. A new rate makes no list by itself: only labels of the last seven days are looked at again.
- The barcode is the item's own barcode: a barcode mask stays the till's.

- A scale file needs release 27.1.0 or later. Where a price list is switched off but still set on a store's walk-in customer, the till charges that list and tells the app the store's price: take the list off the customer first.
- Promotions, lot prices and quantity prices are in neither file. The till takes a promotion off a scale label's price by itself.
- An electronic label system that must confirm each change needs a connector of its own.

## Make it your own

`SLP_PREFIX` carries the app's prefix. `tools/manifest/rename.py` makes your copy. The rules are in `slp.py`: what counts as a change (`changes_for`), which labels are looked at again (`look_again`) and what a row holds (`label_rows`). The check's are in `shelf.py`: what an answer counts as (`judge`), the rate (`tally`) and the round's list (`to_print`). The files' are in `pricefiles.py`: which stores and items a file holds, and its columns. A scale maker's own format is yours to add; keep the rules above.
