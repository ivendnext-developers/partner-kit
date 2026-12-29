# S2: Bin locations (`pp_bln`)

S2 records only **where** stock sits inside a store, and answers the cashier's **"Where is it?"** key. It records locations such as the back room or the shop floor, aisles, bins, and what is in each bin. The retailer's stock and valuation stay in iVendNext. The manifest, the file that describes the app, installs the record types and a Desk workspace, *Bin locations*. A small service answers the key. A Retail Manager or a Stock Manager keeps the lists up to date from the workspace. They add, change and remove stock areas (*Locations*), aisles, bins and what is in each bin.

![The bin locations workspace, the bins and what is in each](screenshots/01_workspace.png)

**Names:** a location, aisle or bin name is unique across all the stores of a retailer, because the records take it as their name. A chain starts each store's names with a prefix for that store, such as `AU-A1`. Desk refuses a second store that uses the same name, and the Location, Aisle and Bin fields say so.

**Industries:** Electronics and phones, Fashion and footwear, Grocery, Hardware and DIY, Distribution and warehousing

**When to use it:** your product keeps its data beside the retailer's data (here, bins), and staff should see it in Desk and at the till.

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the managers who set it up.

## Start from it

```bash
ivn new acme_bins --from s2
```

## What to change

What a partner usually changes:

- a field on a bin or a location (`manifest.json`);
- what *Where is it?* says (`core.where_answer`);
- which records the key reads (`service/where.py`, `bin_rows`, and `item_names` for the items' names).

The App library's *Bin locations* is this sample. To move a customer's records from it to your version: `tools/deploy/copy_records.py ivendnext_bln <your app>`. A worked example, a *Zone* on each bin: [Copy one of our apps and adapt it](../../recipes/make_it_your_own.md).

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Put an item on a sale and press the Where is it? key. The till names the item's bin, and calls each item by the name that the sale shows.
- We have not yet pressed this key on a till; we have pressed the same kind of key for S1 and S6.
- Close the till day when you are done.

## Versions

### 1.2.0

- **A bin that moves takes what is in it along.** *Where is it?* found each record by the **Location** it took from its bin when it was last saved, so after a bin or an aisle moved to the back room, or to another store, the key went on naming the old place until every record in it was changed and saved. It now reads the bin's own aisle, and that aisle's location, at each press, in as many reads as before. The app's role reads aisles and bins for it (the sample's manifest gave it that already; the App library's *Bin locations* adds it in 1.2.0, and a site that has not updated is answered as before). Manifest 0.2.0: a help text on the record's *Location* alone. This is the hosted key (`service/where.py`). The local service (`service/bins.py`) still goes by the place written on each record when it was made.

### 1.1.7

- **An order takes its goods off the shop floor once, when they leave.** The local service (`service/bins.py`, on your own server) took an order's items off the bins when the order was placed and again at its hand-over. It now waits for the hand-over, also for a line paid for now and collected later. An order that the back office delivers with a Delivery Note is not taken off: the service reads no Delivery Notes. The *Where is it?* key and the manifest are unchanged.

### 1.1.6

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 1.1.5

- Manifest 0.1.7: the rights on the four bin record types now belong to the app's role, `PP BLN Integration`, which the install gives the app's user. Before, they named `PP Integration`, which that user does not have. The role reads all four record types and writes a bin's contents (*Item In Bin*). A stock move that the local service books (`/putaway`, `/pick`) needs rights on Stock Entry, which the retailer gives that role. The bin label prints in the reader's direction (`dir="auto"`). The service is unchanged.

### 1.1.4

- The install makes a user for the app. The manifest registers *PP BLN Bins feed*, which follows the locations, and its description says so. Locations seldom change, so no queue builds up. A site then gives that user's key to the hosted *Where is it?*. So an app made from S2 alone, or with S27, no longer answers *Bin locations is not set up yet* on every press. Manifest 0.1.6.
- Each read during a press may now use what is left of the press's 2.2 seconds. Before, the app stopped each read at 0.8 s. So a slow site's first read no longer answers *The bins cannot be read right now* while the till is still waiting.
- The tests check the answer's facts (each item, its bin, the quantity there), not its sentence, so you can reword `core.where_answer` and the tests stay green.

### 1.1.3

- *Where is it?* now calls each item by the name that the sale shows, beside its bin (*Long-grain white rice: shop floor AU-E1-49 (40)*). Before, it gave only the item code. It also names an item that has no bin. On a long sale, the key shortens the names to fit the till's answer, and never shortens the bin. The press carries only codes, so the key reads the items' names, and the app's role may read items (manifest 0.1.5, `role_rights`). Until a site has updated to this version, the key answers with codes as before. Needs POS build `2.1.0.691` or later for the read on Item; an update adds it from `2.1.0.696`.

### 1.1.2

- A Retail Manager or a Stock Manager may add, change and remove locations, aisles, bins and what is in each bin (manifest 0.1.4), as the App library's *Bin locations* does; before, a Retail Manager could only read them and a Stock Manager could not open them.
- Desk shows plain names (the workspace *Bin locations*, *Stock area*, *Aisle*, *Bin location*, *Item in bin*) through the manifest's `translations` block. No name changed: installed records keep theirs.
- The workspace opens the aisles too (*Aisles*): a bin needs an aisle, and there was no way to add one.

### 1.1.1

- The first pass looks back to the day the service starts, not a fixed date.

### 1.1.0

- First version in the kit: the Where is it? till key, hosted as a function for many retailers.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The app treats a cut-short answer from a retailer's site as an unknown outcome, like a site that cannot be reached, and does not crash.
