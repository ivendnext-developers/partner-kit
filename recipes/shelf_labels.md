# Shelf labels for price changes

When a price changes, each store has to reprint the shelf labels that now show the wrong price. A store does not know which labels those are unless something tells it. This recipe builds a label list for each store, made on a schedule from the price changes, ready to print from iVendNext Desk. **Reference implementation:** `samples/s72_shelf_labels/`.

**Doors it uses:**

- a hosted service that runs on a schedule;
- the record API, read and written as the app's own user;
- the till's own price for an item, `/api/method/ivendnext_mpos.api.v1.item_prices`;
- a manifest (a file of data, not code) with a field on the label list, a field on Warehouse, a list mark, the label list's own *Store* field shown on its list (`property_setters`), the app's roles and rights, and a feed registration that makes the app's user (it follows only label formats, saved now and then, and reads none of it).

It adds nothing to the till and no record type of its own.

**Who meets it:** whoever prints labels in each store (a few taps each morning); head office, who taps the *Price changes* mark to see the app's lists, each with its *Store* beside it.

**Who needs a licence** for *Shelf labels for price changes*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the field *Price changes up to* on Item Label Printing, the field *Shelf label format* on Warehouse, the *Store* column on the label list, the roles *PP SLP Labels* and *PP SLP Integration*, and a separate user for the app.
2. **Give *PP SLP Labels*** to the people who print labels: each needs a Desk login and a user permission on their own store (without it they see every store's lists).
3. **Give each store a label format.** Set *Shelf label format* on the store, as a user who may change a warehouse (*Item Manager*; with *System Manager* alone, opening the warehouse shows *Page warehouse not found*). If it is blank, the app uses iVendNext Handheld's *Default Label Format*, else the site's only label format.

   ![A store's warehouse with its Shelf label format set](../samples/s72_shelf_labels/screenshots/01_store_format.png)
4. **Each morning,** open *Item Label Printing* (the **Retail** side menu), open each list marked *Price changes* since you last printed, oldest first, and press **Print Labels** on each. It sends the list to the **iVendNext Label Printing Utility** on that computer and shows nothing on screen: if no labels come out, start that program and press again.

   ![A store's label list with the Price changes mark, its format, its store and Price changes up to, for a user with that store's permission](../samples/s72_shelf_labels/screenshots/02_store_lists.png)

   ![A list made by the app: the store, its label format, Price changes up to, and each item at its new price](../samples/s72_shelf_labels/screenshots/03_list.png)

## The pass

Every hour, for each retailer, the service reads the following, side by side:
- the warehouses, the POS Profiles and the label formats;
- each store's newest *Price changes* list (the list API's `max` of *Price changes up to*, grouped by store);
- the site's time zone.

**The stores.** A store is a warehouse that an enabled POS Profile sells from, or one marked a retail store. Its price list is the one its POS Profiles sell from; the warehouse's own *Selling Price List* wins when a profile uses it.

**The changes.** On each price list in use, the service reads the rows changed since its stores' last lists, plus the rows dated to start or end since then. A store's changes are:
- the items and units whose general row (no customer, supplier or lot) changed since its last list, unless the row is dated to start on a later day;
- the rows that started since that list's day;
- the rows that ended before today.

A store with no list yet looks back a day. A price on a variant's template lists the variants.

**The price.** Only the items the store has a stock record for are listed. For each one, the service works out the price that store's till charges today:
- for an item sold in one unit, the till's own `item_prices` (today's row, a variant's template, the default list);
- for any other unit, the newest row in force today for the unit, else a row with no unit, else the unit price times the unit's size; a variant with no row takes its template's.

An item with no price today is left out.

**The list.** Each store with changes gets one new *Item Label Printing* list:
- its label format;
- one row per item and unit, with quantity 1, the price and the barcode;
- *Price changes up to*, set to the moment the pass took before it read the price rows. The next pass reads changes from two minutes before that mark, so a save stamped just before a pass and kept just after it is not lost; an item the last list already holds at the same price is not listed again.

The app never changes a list after it makes it.

## Limits

- A promotion is the till's, so it is not on the label.
- A store with no label format, because the site has several and the store has none set, gets no list: check its format first.
- A price row deleted by hand leaves nothing to read; with Selling Settings' fallback to the default list on, a change on the default list reaches only stores whose own list prices the item.
- The barcode is the item's own barcode: a barcode mask stays the till's.

## Make it your own

`SLP_PREFIX` carries the app's prefix. `tools/manifest/rename.py` makes your copy. The rules are in `slp.py`: what counts as a change (`changes_for`) and what a row holds (`label_rows`).
