# S38: Expiry markdown (`pp_exm`)

A grocery, bakery or pharmacy marks down stock whose expiry date is near, so that it sells before the store throws it away. This app lets the retailer do that from Desk. The retailer sets the markdown steps once on their item groups: for example, 25% off from 5 days before expiry, and 50% off from 2 days. Each morning, a manager or a stock officer ticks the lots in the Batch list (or opens a lot) and presses **Mark down**. The answer gives each lot's new price. Pressing it again on a lot writes nothing and gives the price again. Every ticked lot inside a step gets a price for that lot on the retailer's selling price list, valid until its expiry date. Every other selling price list in that currency that prices the item (a member, regional, trade or payer list) also gets a price for the lot: the same step's percent off that list's price. The till already rings a lot at that lot's price, so the cashier does nothing new.

![Three lots ticked in the Batch list, with Mark down in the Actions menu](screenshots/04_mark_down_action.png)

![What the install will change, read before you give consent](screenshots/01_install.png)

**Industries:** Beauty and cosmetics, Grocery, Liquor and wine, Pharmacy

**When to use it:** the retailer's rule decides a value on many records at once, a person decides when to apply it, and iVendNext already reads the value where it matters (here: the Item Price for a lot, which the till uses).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

## Start from it

```bash
ivn new acme_expiry_markdown --from s38
```

## What to change

What a partner usually changes:

- **The rule:** `markdown.py`: the percent by days left, the rounding (down to the currency's smallest unit), each lot's writes. You can add a third step, a price point such as x.99, or a markdown by stock age.
- **The steps:** the four fields on Item Group (`pp_exm_days_1`, `pp_exm_pct_1`, `pp_exm_days_2`, `pp_exm_pct_2`) in `custom_fields` in `manifest.json`.
- **The settings record:** `price_list` and `hours_from_utc` on `PP EXM Settings`.
- **The button:** `desk_actions` in `manifest.json` (*Mark down*, on the Batch list and form).
- **The service's address:** every `host.docker.internal` in `manifest.json` is a test address; put your service's address there.

More: the [recipe](../../recipes/expiry_markdown.md).

**The customer gives** *Expiry markdown user* to the stock officers who mark lots down; an Item Manager can already press the button. **The customer sets:** the selling price list that their tills sell from and their hours from UTC in *Expiry markdown settings* (`PP EXM Settings`), and the steps on each perishable item group.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- First set the price list (*Price list to mark down*) and *Hours from UTC at your store* (-5 for New York) in the *Expiry markdown settings* record `Default`, and the steps on your item group (in Desk, on Item Group: for example *First markdown: days before expiry* 5 and *First markdown (% off)* 25).
- In Desk, tick a lot close to its expiry date on the Batch list and press Mark down.
- Scan that lot at the till; it rings at its marked-down price.
- Close the till day when you are done.

## Versions

### 1.1.17

- **A first markdown with a percent and no days is no step,** as its own help says. iVendNext keeps a blank number as 0, and the service took 0 for the expiry date itself. With 25% and no days, then 50% from 2 days before, a lot at 10.00 cost 5.00 the day before and **7.50 on its last day**. Two kinds of group change: one whose first markdown has a percent and no days, and one where somebody typed 0 there to start on the expiry date. For that, use the last markdown: its 0 or blank still means the date itself. A group with such a first markdown alone gets none until its days are filled in, never the steps of the group above it, which can be deeper, and **Mark down** says what is missing.
- The help on the fields says both, and the description no longer says that a tile can show another lot's price: it shows the item's own.
- In a copy, take `markdown.py`, `manifest.json` and `tests/` again.

### 1.1.16

- **Mark down no longer takes off the prices it made when a right is gone.** When the app's role loses *Read* on Item Group, iVendNext gives no error: it lists the groups without their markdown steps. **Mark down** took that for *no steps* and deleted the markdown prices of the lots you ticked. A field that does not come back is now a right that is missing: the button says that it may not read or change prices, and every price stays. With *Read* on Item gone, the answer named a price in the wrong unit; it now says the same.
- **Test connection says it too,** for Item, Item Group and Currency: it reads one record of each with a field that a press needs.
- The service alone: in a copy, take `service/`, `app.json`'s `package` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.1.15

- **Test connection says when the site refuses the app's key.** With no key, a withdrawn one, or a *Read* right taken away, **Mark down** says that it is not set up yet, or may not read or change prices; the test still said *Passed*. It now reads the record types that a call there reads (`readable` in `service/app.py`), asked for a record that is not there, and answers 403 when the site refuses: for an app that CitiXsys hosts, Desk then says to press **Connect again**. On your own server, correct the site's key in your settings. If the test still says so, the app's role has lost a *Read* right. The test writes nothing, so a lost right to write does not show. One right does not show: a *Read* on Item taken away, since the site still lets every app list its items' names. Nothing else the service answers has changed.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template` and `tools/contracts`. The manifest is unchanged.

### 1.1.14

- **A marked-down lot has one price for each unit.** Where the item has a price each, the lot takes that one. An item may have a price each and one by the pack (*Packing Unit*). The service gave the lot both, starting on the same day. iVendNext prices a scanned item by one row of the lot it picks and does not ask that row's packing unit, so which of the two rang was the database's choice: of 60 lots of yogurt at 10.00 each and 8.00 by the six, 25% off, 24 rang at 6.00 where 7.50 is right. On release 26.12.0 the till's **Checkout** names the lot of a whole piece and prices it again, so the basket said 6.00 and the customer paid 7.50; an item sold by weight kept the wrong price to the receipt. The lot now gets the price for one unit alone, on every list (`base_rows` in `markdown.py`).
- **A price by the pack does not apply to a marked-down lot.** Six of that lot ring at 7.50 each. Where the item has a price by the pack and no price each, the lot gets that one (of two packs, the smaller one's). On another selling list that has a price by the pack alone, one piece rings at the store's price, so the lot takes the store's price less the percent there too.
- **After the update, press *Mark down* once on the lots already marked down.** Until then they keep both prices, and one piece can still ring at the price by the pack.
- In a copy of S38, take `markdown.py` again. Of the manifest the description changed, and `translations` gains the menu's heading, *Expiry markdown*, which read *PP EXM* (0.2.11).

### 1.1.13

- **A price made for one customer or one supplier never leaves the site.** Each press asked for every price row of the ticked lots' items, those made for one customer or one supplier included, with their names. The service left them out only after they had arrived; it kept none. Now the read itself leaves them out (`GENERAL` in `markdown.py`), and the service no longer asks for the two fields.
- **A lot that one customer or supplier has a price for is marked down for everyone else.** That price was taken for the shop's own price for the lot, so the lot got no markdown at any till, and the answer said *1 lot with a price of the shop's own, left as it is.* The customer's own price is not changed. A copy of the app's row that someone had made for one customer could be changed or deleted at the next press; now it stays as it is.
- **A press on many lots with long names is no longer refused.** A site refuses an address over 4,094 bytes, which 100 ticked lots reach when their names have about 30 characters; many selling price lists add to it. The service now cuts a long list into several reads.
- **A press at a chain with a price list for each store ends in time.** A lot has one write for each selling list that prices its item, and the service looked at the time only between lots, so one lot on many lists could end in *did not answer in time*. It now stops between two writes and asks for another press.
- In a copy of S38, take `markdown.py` and `service/app.py` again. Of the manifest only the description changed (0.2.10).

### 1.1.12

- From the cold walk of 14 Dec (`KITAPPSOWED3`): a press that marked a lot down ends with *A lot's Stock Levels, on its form, show every store that has it.* when it fits after the prices; the question says *wherever it is in stock* for *at every store*. Naming the stores in the answer would need a new right for the app's role, which would ask every updating site's consent again.

### 1.1.11

- From the cold re-walks of 14 Dec, service only: a lot found already marked down says so as *already marked down before this press*, with the day its price began (*since 13 Dec 2026, until 14 Dec 2026*), so whoever pressed knows the press did not do it. The manifest is unchanged.

### 1.1.10

- From the cold re-walks of 14 Dec: A lot whose item group has no *First markdown* is counted as that, never as *not yet due*; the question says the markdown is for every store, and asks one thing. The service changed.

### 1.1.9

- A lot not yet due says when: *MVF-DA-01 (Natural yoghurt 500 ml): due on 11 Dec 2026 (25% off at 2 days left).* It read only *1 lot not yet due.* A lot whose item group has no *First markdown* says so; a lot past its expiry date says *take it off the shelf*; a disabled lot or one with no stock says there is nothing to mark down. A lot marked down shows its old and new price: *AED 3.99 → 2.99 until 26 Oct 2026.* The question ends *The answer shows old and new price.*: a question is fixed text, so the prices are in the answer. Manifest 0.2.7; the service changed.

### 1.1.8

- *Mark down*'s question says in a stock officer's words what the press does, for one lot or many: *Lower the price of each lot you chose by its item group's first markdown, or its last one nearer expiry, until the lot expires?* It read *these lots* for one lot, and *steps* where the item group says *First markdown* and *Last markdown*. The question is fixed text, so the answer still names each lot's price and its last day. Manifest 0.2.6; the service is unchanged.
- *Expiry and recall*'s worklist (S40 1.3.0) reads each lot's price itself and shows it with its last day, in a row that reads *Marked down*.

### 1.1.7

- The answer names each marked-down lot's price now, in the item's stock unit, until its expiry date (*VIT-001 (Vitamin C 1000 mg): KES 637.50 until 22 Dec 2026.*), as many as fit; the answer counts the rest. A stock officer on the Kenyan pharmacy walk set a near-expiry lot to *Marked down* and found no screen showing its price.
- A new role that the app creates, *PP EXM Markdown* (Desk: *Expiry markdown user*), can also press *Mark down*. The install gives it read on Batch. The engine lets only Item Manager read lots, so before this, a stock officer could not open the list or press the button. Give the role to the stock officers who do the near-expiry check. Manifest 0.2.5.

### 1.1.6

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 1.1.5

- Each call to the site during a press may now use what is left of 7 seconds from the start of the press. Before, the app stopped each call at 3 s. So a slow read no longer makes Desk say *Mark down did not answer in time* while most of the site's 10 seconds are unused. `BUDGET_S` still decides when the app starts no new lot. The manifest is unchanged.

### 1.1.4

- *Try it at the till*'s first step sets the store's hours from UTC with the price list. If it is blank, the markdown counts the day in UTC. So in an American evening, the lot's price started tomorrow, and the lot rang at its full price. The service and the manifest are unchanged.

### 1.1.3

- A member pays a marked-down price too. Every other selling price list in the same currency that prices the item (a member, regional, trade or payer list) gets a price for the lot: the same step's percent off that list's price. The lot loses that price when the markdown ends. The app reads a price set for one customer first, and does not mark it down. After you change a list's price, press Mark down again on lots that are already marked down. After the first press on this version, press it once more on lots already marked down, and restart each store's tills, so that their offline price check knows the new lot prices. Manifest 0.2.3.

### 1.1.2

- *Try it at the till* starts with the two set-up steps: the price list in Expiry markdown settings and the steps on your item group.
- Desk shows plain names (Expiry markdown settings) through the manifest's `translations` block, so a search for *markdown* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.2.

### 1.1.1

- The settings field reads *Hours from UTC at your store*, and its help says *Your store's own day*. Manifest 0.2.1.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.0

- First version in the kit: a Desk button on the Batch list that writes a price for each lot by the retailer's steps, until its expiry date.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say that the install makes a user for the app (POS 2.1.0.667 or later).
