# S45: Recipes and food cost

This app runs a restaurant's back office from its till sales: recipes off stock, allergens, food cost, and sales by day part. A café or restaurant rings its dishes at the till as it does today. A dish is a plain item that is not stocked, with a **recipe** on it: the parts, and how much of each makes one dish. Once a day, after the close, the manager presses **Issue ingredients**, and the ingredients of everything sold come off the kitchen's stock. Two more buttons work out the food cost and check the dishes' allergens. The till shows a dish's allergens under its line and on the receipt.

![The food cost worked out: the actual cost, and the food cost as a percentage by recipe and actual](screenshots/02_food_cost_figures.png)

![A dish rung at the till: its allergens under the line](screenshots/01_till_line.png)

**Industries:** Hospitality

## Start from it

```bash
ivn new acme_back_office --from s45
```

## What to change

What a partner usually changes:

- **The allergens, day parts and holds:** the settings record `PP RBO Settings` (`allergens`, `day_parts`, `holds`), per company. Each row under *Holds* is an ingredient left out of a dish, such as *No Onion*.
- **The ingredients' rule:** `backoffice.py`: how a recipe opens into parts, the day part of a sale, the grouping per store and day.
- **When food leaves stock:** `handed_over` and `unreturned` in `backoffice.py`: an order counts when it is handed over, and a paid sale given back before it is collected never does. Copy both into any app that counts goods when they leave the store.
- **Orders delivered without the till:** `service/without_till.py`, with `_without_till` in `service/app.py`: a delivery note made in Desk or on a Handheld counts too, and the note a till's own hand-over makes is never counted a second time.
- **An ingredient that was counted:** `less_counted` in `backoffice.py`: what a stock count already left out is never taken off again. Copy it into any app that books stock some time after the goods left.
- **The buttons:** *Issue ingredients*, *Work out food cost* and *Check allergens* in `desk_actions` in `manifest.json`.
- **The allergens field:** `pp_rbo_allergens` on Item in `custom_fields`.
- **The service's address:** every `host.docker.internal` in `manifest.json` is a test address; put your service's address there.
- **A schedule instead of a press:** a container or a function schedule on your hosting, calling the same issue.

More: the [recipe](../../recipes/restaurant_back_office.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:**

- *Issue sales booked from* (now) and *Count deliveries from* (filled in);
- the kitchen store, where one kitchen cooks for several stores;
- the day parts, the *Holds* rows and the allergen list in `PP RBO Settings`;
- a submitted default recipe on each dish;
- the *Allergens* field, shown on each till theme in POS Studio.

A recipe is the engine's Bill of Materials. Whoever owns the menu makes the recipes in Desk. That person needs the role **Manufacturing User** (or **Manufacturing Manager**), and the site and that user must keep the **Manufacturing** module open, or Desk answers *Page bom not found*. The app's role reads recipes without either.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Sell a dish that has a recipe.
- In Desk, press Issue ingredients on the app's settings; the dish's ingredients come off stock.
- Take an order for the dish and press again: nothing comes off. Hand the order over and press again: its ingredients come off once.
- Take another order, and deliver it in Desk: on its Sales Order, *Create*, *Delivery Note*, submit. Press again: its ingredients come off once.
- In Desk, open the *Allergen check* list, press *Add*, save, then press *Check allergens*: every item sold that has a recipe is checked.
- Close the till day when you are done.

## Versions

### 1.4.4

Manifest 0.5.2: words only, no new right.

- **A day marked *Short*, counted and pressed again, no longer takes its ingredients off twice.** The issue asks the manager to receive or count what is short. A count already leaves out what the kitchen used, and the next press took it off again: 100 coffees, 1.8 Kg of beans, a shelf counted at 3.0 and books that then read 1.2. **Issue ingredients** now reads the store's stock counts. Of an ingredient counted since the day began it takes only what was sold after the count, and the issue's *Recipe notes* name what the count had left out. An ingredient that nobody counted is taken as before.
- The same holds for a count made before the day's first press, and for one made between two sales of a day that was never short.
- **A count holds from its own date and time.** One typed in the next morning carries that moment unless the person ticks *Edit Posting Date and Time* and enters when the shelf was counted. Otherwise what sold in between is taken as counted too.
- **An issue that iVendNext refuses because it is dated too early is booked at the time of the press.** It was *Refused* at every press: where Stock Settings keep back-dated entries to a role and an ingredient had a later stock entry in that store, and where an ingredient kept by lot had been counted since. The first presses after the update book the days that waited, on the day of the press: a manager who took such a day off by hand, and has not counted since, sets it to *Left out* first.
- An ingredient whose cost was put right after the day's sales, on a *Stock Reconciliation* that left its quantity as it was, is taken off: the issue read *Issued* and the stock never moved.
- What earlier versions took twice stays taken: count those ingredients, and the count puts the stock right.
- To take this into a copy: `backoffice.py`, `service/app.py`, `manifest.json` and `tests/`.

### 1.4.3

- **Dishes delivered without the till are no longer passed over in silence.** When the app's role loses *Read* on Delivery Note, **Issue ingredients** took the site for one not yet updated to 1.4.0: it issued the till's sales, said nothing of the deliveries, and a delivery older than *Look back (days)* was never issued. Where a press has filled in *Count deliveries from*, the site has the update, so the right was taken away: the button says that it may not read what it needs, nothing is issued, and the next press after the right is back takes them, as far back as *Look back (days)*. A site that has not updated works as before.
- The service alone: in a copy, take `service/` and `tests/` again. The manifest is unchanged.

### 1.4.2

- **Sales are no longer marked as issued with no stock taken.** When the app's role loses *Read* on Item, iVendNext gives no error: it lists the items without their recipe. **Issue ingredients** then found nothing to issue, marked the sales as taken up, and never took them again. A field that does not come back is now a right that is missing: the button says so, no sale is marked, and the next press issues them. **Food cost** and the allergen checks say it too, where they wrote blank units and *no recipe*.
- The service alone: in a copy, take `service/` and `tests/` again, with the kit's `tools/app_template`. The manifest is unchanged.

### 1.4.1

Manifest 0.5.1. No new right, and every figure stays as it was.

- **Issue ingredients** no longer stops at a chain with a great many sales. Two of its reads used a field on which a site keeps no index, so the site went through every sale ever rung. Among a million sales, more than the site's database held in memory, each took 6 to 9 seconds. The service waits 3, so nothing was issued for as long as the read was needed: some days.
  - **A sale paid in full and delivered from its invoice** was looked up by the invoice alone. The service now reads the note's customer as well, and finds the sale by both in a few thousandths of a second.
  - **An order or a paid sale given back before its hand-over**: the hand-over was looked up by the row it hands over. It is now found by the sale that holds the row.
- The app's own issue lines get an index on the sale and on the till's row, with the update of the manifest, so the press stays quick as they grow.
- The customer's name on such a note is used for that lookup alone. It is not kept, and no address or phone is asked for.

### 1.4.0

Manifest 0.5.0. The app is called **Recipes and food cost**; its id, its address and its record types stay.

- **An order that the back office delivers takes its ingredients.** Until now a till order delivered in Desk or on iVendNext Handheld, with a delivery note, took nothing: its food stayed in stock and out of the food sales and the food cost. Each such note now counts once, on its own day and from its own store. So does a sale paid in full at the till and delivered from its invoice. What the till hands over still counts once, at the till.
- **One new right:** *Read* on Delivery Note, for the app's own role. The service asks for lines, quantities, amounts, dates and who made the note, never an address or a phone. A site that has not updated works as before.
- **It starts at the first press after the update.** That **Issue ingredients** writes the moment to a new setting, *Count deliveries from*, and says so. Notes before it are left alone, because 1.3.0 asked people to take those ingredients off by hand: take off by hand what is not taken off yet, then press straight after the update. A retailer that took nothing off by hand can set the moment back, as far as *Look back (days)* reaches.
- A note canceled after its issue, and the goods delivered again or handed over at the till, takes nothing more. A dish brought back to the back office gives back the sale, not the food.
- *Covers, turns and tips* opens on today and the seven days before it, each day on its own row. It opened on yesterday alone, so one day's tips could be read as the week's.
- *Covers, turns and tips* also shows the average time at the table, from opening a table's check to paying it.
- The *Allergen check* list has an *Add* button: save a new check, press **Check allergens**, and every item sold that has a recipe, or those of one item group, is checked into it. The button on the Item list stays. The new button has a service of its own (`menucheck`, `PP_SECRET_MENUCHECK`): iVendNext clears a service's consent when a button is added to it.

### 1.3.0

Manifest 0.4.0. From 1.0.0 to 1.2.6 an order's ingredients came off stock twice.

- **An order's ingredients come off once, on the day it is handed over.** The till books an order and its hand-over as two sales, and a change as a third; all of them were issued, and the food sales and the food cost were doubled with them. An order waiting or cancelled now takes nothing, a changed order takes what was handed over, and a sale paid in full and collected later takes its food on the day it is collected.
- A paid sale given back before it is collected counts nothing. A *No Onion* on an order now holds at its hand-over; before, the onion still came off.
- An order that an earlier version issued when it was placed is not issued again at its hand-over: only what a change added is. Its issue's note says *taken off stock when it was ordered*.
- An order the back office delivers in Desk, with a Delivery Note and no hand-over at a till, took nothing in this version: 1.4.0 counts it. (Until 1.2.6 its ingredients came off when it was placed.)
- What earlier versions took twice stays taken: count those ingredients, and the count puts the stock right. The food sales, the food cost and *Sales by item* of those days stay as they were.
- **Work out food cost** works for a kitchen with hundreds of ingredients. A site refuses a request line over 4,094 bytes, so more than about a hundred ingredients in the period got no answer; a long *Short* issue and a company of many tills met the same limit.

### 1.2.6

- The manifest marks its event feed `"reads_events": false`: this app reads its records itself and follows the feed only to get the app's user, so the package's connection test (the one `ivn try` and the hosting dashboard read) answers the feed *Passed*, on POS build 2.1.0.728 or later. No logic changed.

### 1.2.5

- *Sales by item* has its *Totals* row again: a report now opens with up to 2500 rows (POS build `2.1.0.717`), so the total is the day's, not the 20 rows once on screen. Manifest 0.3.4. The service is unchanged.

### 1.2.4

Manifest 0.3.3 (unchanged: the service only).

- An issue written before 1.2.3 read 0 covers, 0 turns and 0.00 tips on *Covers, turns and tips*, though its checks have them. Each press of **Issue ingredients** now gives such issues their day's covers, turns and tips from their checks. It fills the newest day first, up to 60 issues a press in the time it has left, and says *N earlier issues now show their covers, turns and tips.* The next presses fill older days. An issue with no checks (counter sales only) keeps its 0.

### 1.2.3

Manifest 0.3.3.

- *Covers, turns and tips* shows one row per issue (a store's day, or the part of it a later press took up): its number of sales, covers, table turns, tips and sales net of tax, with a *Totals* row. Desk adds up only the rows it has loaded (20 at first), and a row per check made a day of 62 covers read 21; with a row per issue the totals are the day's. Each check's table, server, covers and tip (the tips by server) stay on its issue, under *Checks, covers and tips*.
- The day's sales by store are on *Covers, turns and tips*; *Sales by item* lists each line sold, with a *Totals* row of the quantities and amounts (it adds every line up to 2500, the rows the report opens with).
- The issue's count of sales reads *Number of sales*, where it read *Sales* beside *Sales (net of tax)*.
- An issue written before 1.2.3 shows 0 covers, turns and tips; its checks keep their figures. 1.2.4 fills them over the next presses, newest day first.

### 1.2.2

Manifest 0.3.2.

- *Covers, turns and tips* and *Sales by item* open on yesterday, the day a manager reads in the morning; change the *Date* filter for another day. They and *Food cost by ingredient* no longer showed a *Totals* row: it added up only the rows on screen. 1.2.3 gives *Covers, turns and tips* its *Totals* row back, over one row per store's day.
- Their columns read *Check* and *Sale line* where they read *Ingredient issue check* and *Ingredient issue sale line*.
- *The customer sets* names who makes the recipes: the menu's owner, with the role Manufacturing User and the Manufacturing module open.

### 1.2.1

Manifest 0.3.1.

- The description says *the retailer's own* recipe, Material Issue and word list where it said *the shop's*. An update over 1.1.0 works from POS build `2.1.0.696`.
- A site that has not yet been updated to the version that gives the app *Read* on *Retail Open Check* and *Retail Floor Place* still books its issues: the covers, turn and server of its sales stay blank until it is updated.

### 1.2.0

- An ingredient left out of a dish (*No Onion*, a row under *Holds* on the settings) stays out of the stock the dish takes. A swap (oat milk for whole) is the menu: the README and recipe say how.
- Each issue lists its sales with the check's table, server, covers, table turn and the tip taken at Pay, and a new report, *Covers, turns and tips*, adds them up. *Sales by item* names each check's server.
- Desk shows plain names (*Ingredient issue*, *Food cost*) through the manifest's `translations` block.
- The role reads the till's checks and may write the stock entry's batch bundles (*Serial and Batch Bundle*): on a fresh install, iVendNext asked for that right before it booked an issue. An update over 1.1.0 works from POS build `2.1.0.696` (before that build, the site refused on update a manifest that adds record types and `role_rights`); a fresh install always worked.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later. Warehouse read and write on Stock Entry are dropped: the service reads no warehouse record and never updates a stock entry.

### 1.0.0

- First version in the kit: recipes off stock, allergens on the till and receipt, food cost, and sales by item, till user and day part.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The set-up steps say the install makes a separate user for the app (POS 2.1.0.667 or later).
