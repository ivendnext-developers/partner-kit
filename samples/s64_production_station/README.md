# S64: Production station (`pp_pst`)

This app runs a production station: a screen where workers tag donated goods, or record what a fresh counter makes. A thrift chain's processing room sorts and prices donated goods all day. At a station's screen, a worker taps their name once, then a category and a price point. One tag prints, with the price inside its barcode, in this week's color. The category stays chosen, so the next piece of the same kind takes one tap. **Send cart** puts the cart's pieces into stock at no value in the processing room, and moves them to the store, the outlet or wherever the cart goes, in one tap. The production lead reads who tagged how much, by station, day and hour; the head of retail reads sell-through by tag color.

![A bakery's station: the last post named, Made chosen, Sourdough loaf picked and how many typed, ready to post](screenshots/05_fresh_made.png)

![A station's screen: Tagged today beside the worker's name, the Printed line, the categories and the chosen category's price points](screenshots/01_station.png)

![The cart's tags, newest first, each with its own Take back](screenshots/07_cart_tags.png)

**A fresh counter (0.2.0).** A supermarket's bakery, deli and butchery use the same station. The worker taps their name, then one of three buttons:

- **Made**: what was made and how many. The app posts the engine's Manufacture entry from the item's default recipe, valued at its ingredients' stock value.
- **Wasted**: what was thrown away, how much and why. The app posts a Material Issue whose Stock Entry Type is the reason the retailer named.
- **Cut**: a carcass, its weight and each cut's weight.

- **Orders** (0.7.0): the customers' orders due at the counter, today and in the next seven days, by collection time, with the size, filling and message the cashier typed. One tap marks an order ready.

In Desk, the section head's **Production day** works out the day's plan from what left the counter's store on the last four same weekdays it was open, and raises the requisition from the main store.

**Industries:** Grocery, Hospitality, Thrift and resale

**When to use it:** a fresh counter (a bakery, a deli, a butchery) plans what to prepare each day, and records what it makes and wastes; or a processing room tags donated goods at fixed price points, with a tag color that changes each week. The workers are not iVendNext users. Many in a processing room are in job-training programs, and learn the screen in one shift.

## Start from it

```bash
ivn new acme_production --from s64
```

## What to change

What a partner usually changes:

- **The tag:** its layout in `service/page.css` (the print-only part) and `printTag` in `service/page.js`; its width and height come from the settings. A condition or grade on each piece, or a second line of text, is a partner's version.
- **The words and languages:** the `WORDS` table in `service/page.js` (English and Spanish here).
- **Printing:** the page uses the browser's print window. For raw printer commands through an agent on each station (a tag in well under a second, in the label printer's command language), replace `printTag` with a call to that agent.
- **The report:** what *Work out* counts, in `pst.py` (`worker_rows`, `colour_rows`) and `Service.work` in `service/app.py`.
- **The names:** the record types in `manifest.json`; `PST_PREFIX` names them for the service.

More: the [recipe](../../recipes/production_station.md).

**Who needs a licence:** none for the station screens, which open by a link; a Desk user for the lead and the section head.

**The customer sets, in this order:**

1. The role **PP PST Manager** for the production lead (the install makes it with no user; a System Manager can do everything it does). The lead keeps the settings, the stations, the carts' *Pounds* and the production reports, and picks the company on the settings (the install gives the role *Read* on Company, for its currency, and *Select* on Warehouse and Item Group).
2. **Tag colour** on each category item: one item per category and color (an item group *Women's tops* with an item for Blue, Green, Pink …), each on the site's price-in-barcode mask (*Barcode Mask* on the item) and each with a separate barcode. The install adds this one small field to Item.
3. **PP PST Settings**, one for the company: the processing room; the tag's width and height (50 by 30 mm unless changed); the colors in rotation order and the day the first one starts (*Colour for one day* and *On* when the lead needs to override one day); the workers' names; the price points of each category; the places a cart can go, each a warehouse. The app counts the stores among them for sell-through when they are marked *Is Retail Store*.
4. A **PP PST Station** for each station, with **Make link** pressed and the link opened on the station's browser.
5. **The station's browser.** In the shortcut that opens Chrome on the station, add `--kiosk-printing` after the program's name in the shortcut's *Target* box (for example `"C:\Program Files\Google\Chrome\Application\chrome.exe" --kiosk-printing`); the same switch goes after `msedge.exe` for Edge. Make the label printer the station's default printer. Each tap then prints with no window. On a tablet the system's print sheet opens on each tag: one more tap.
6. **The label printer.** The app sizes the tag in millimeters from the settings: set the same width and height in the printer's driver, and print one tag on your printer and tag stock before the first shift.

The manifest's `role_rights` give the app's role what its service needs:

- read on Item, Warehouse and System Settings (the site's time zone, for today's color);
- read, write, create and submit on Stock Entry (the carts' two entries), and the lookups those need;
- for sell-through and the day's plan, Read on POS Invoice (the till's sales) and, from 0.6.0, for the plan, on Delivery Note (what the back office or a Handheld delivered of the till's orders: the order, the item, the quantity, the store and the day; from 0.6.1 also the customer's name on a note made from an invoice, to find the till sale it delivers; never an address or a phone), and, from 0.7.0, on Sales Order, for a counter that shows its orders: the order's number and each line's item, quantity, unit, store, day and words, never the customer or an amount. The role still holds *Report* on it and the retailer's *POS Sale Report*, which the service ran until 0.5.0.

From 0.2.0, for a fresh counter, the role also reads BOM, Bin, Item Price, Selling Settings, Stock Entry Type and UOM. It creates and submits Material Request, makes and submits a lot-tracked item's Serial and Batch Bundle (read on Batch), and deletes a draft Stock Entry (a v15 cut the engine refused to submit, never left to be submitted later). It reads no other customer and sends nothing elsewhere. When the app makes a stock entry or a requisition, iVendNext answers with the whole new record, each item's cost included: the service keeps none of it, and uses it only on v15, to share a carcass's cost among its cuts.

![A butchery's station: Cut, a forequarter's weight and each cut's](screenshots/06_fresh_cut.png)

**A fresh counter, in this order** (nothing here changes a tagging station):

1. **The recipes.** Each item the counter makes has a default recipe (BOM): *10 Loaf = 5 kg Flour + 0.5 kg Butter*. An ingredient that is not stocked, such as water, is left out of the entry; one that is not stocked and has a recipe of its own, such as a filling, is drawn as what goes into it (0.7.2). A carcass's recipe is the main cut's default recipe, with the carcass as its one ingredient and the other cuts in its other outputs: on v16 *Secondary items* with each cut's cost share (bone and trim at 0); on v15 *Scrap items*. Leave *Validate components quantities per BOM* off in Manufacturing Settings (its default): a carcass gives whatever weights it is cut to. After a site moves from v15 to v16, make each carcass recipe again with each cut's cost share: the move turns v15's scrap rows into rows valued at each item's last rate.
2. **The waste reasons.** A **Stock Entry Type** for each reason the counter throws things away (*Expired*, *Damaged*), each with the purpose *Material Issue*.
3. **The counters.** In **PP PST Settings**, a row of **Fresh counters** for each counter: its name (*Store 12 Bakery*), its item group, its store (the warehouse it draws from, puts what it makes into and sells from), its **main store** (the store it requests stock from) and its **staff**, one name a line (blank: the settings' workers).
4. **Lots.** An item the counter makes or cuts that is tracked by lot needs *Automatically Create New Batch*. Stock Settings' *Auto Create Serial and Batch Bundle For Outward* (on by default) picks the lots drawn, oldest first.
5. **The station.** A **PP PST Station** with its **Fresh counter** set to the counter's name, and **Make link** pressed. On v15 each cut needs its selling price on the default selling price list: a cut's rate is its share of weight x price of the carcass's cost, and a cut with no price (bone and trim) is at no value.
6. **The day.** The section head makes a **PP PST Production Day** for the counter, presses **Work out the day**, then **Raise requisition** with the day it is needed by. The plan is the average that left the counter's store on the last four same weekdays: a customer's order counts on the day it is handed over at the till, or delivered by the back office or a Handheld, never on the day it is placed. An order still waiting is not in it, and the summary says so. The four weekdays are the last four that are over and on which the store sold anything: a day it was shut is passed over, and the summary names it (0.7.2). **Raise requisition** works the day out again first, so what was made since is taken off. It asks for a carcass by its main cut alone: the other cuts are planned on their own lines, for the butcher to judge. The main store sends what the requisition asks for with its usual stock transfer, as it does today. Until that stock arrives, the counter's store may not have enough to post a batch, and the station says so. A third service, *Production day service*, answers the two buttons: an update from 0.1.0 keeps the two services you have, switched on and consented.
7. **The orders** (optional, 0.7.0). For a counter that makes to order, tick **Shows orders** on its row, and make a **Collection time** record for each time a customer may choose (*08:00*, *10:00*). A counter that only makes to order needs no recipe. The cashier types the size, the filling and the message as the line's **Line note**, and may pick the time under **Sale details**, *Collection time*. That row shows on every till of the site: untick *Active* on its **Sale Attribute** if no counter needs it, and the list still works, with no times. Then reload the counter's screen once, and restart each till: it reads its sale details when it starts.

**The engine it needs.** A site whose price labels carry the price their scan reads back: the engine's label fix of 12 October 2026, in every iVendNext release from 26.12.0 (17 December 2026). The app checks every price before it prints it the first time: the engine reads back the barcode it made, and the tag prints only when it reads as the same item at the same price. On an earlier site, the app refuses a price it cannot carry with *This price cannot be printed on a tag yet. Tell your lead: iVendNext needs an update.*, and prices it can carry still print.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s64_production_station/tests -p 'test_*.py'` (341 laptop tests) and `python3 samples/s64_production_station/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it at the till

- In Desk, press Make link on a station and open the link in a browser.
- Tap a worker, a category and a price: a tag prints, and *Tagged today* beside the worker's name counts it. Tap *In this cart* to see the cart's tags and take any one back. Tap *Send cart* and choose a store: the cart's slip prints.
- Scan the tag at the till: it rings at the tag's price. Close the till day when you are done.

## What it does not do

- A tagging station moves no money and states no value: the stock comes in at no value, and the price is in the tag. (The engine values a fresh counter's entries, as below.)
- At a fresh counter: it prints no label (the counter's pack label is the till's deli label or the scale's), takes no lot choice (the engine picks the lots drawn, oldest first, and makes a new lot for each batch or cut whose item has *Automatically Create New Batch*), and works out no separate yield report (the engine's Stock Ledger and Stock Entry reports carry each entry's value).
- A station needs the internet to post, and says so on the screen: the station keeps nothing offline, so the worker posts again when the screen is back. Nothing at the till waits for it.
- After a cart is sent, the lead corrects it with a stock entry in Desk.
- A price at the station is always one of the settings' price points: the store prices one-off pieces.

- **Orders:** *Ready* posts nothing and tells nobody: it is not **Made**, and it does not mark the order on the till's pickup board. The plan and the requisition do not add the orders. A sale paid in full and collected later is off the list only when the till hands it over. The till cannot change the words of a placed order, and changes its collection time only together with a day or a quantity: staff type new words, or a new time, with **Change words**, and the receipt keeps the first ones.

## Versions

### 0.7.2

The service alone: the manifest stays at 0.7.1, and every site that has the app gets this at once.

- **A day the store was shut no longer halves the plan.** The plan took the last four same weekdays whatever happened on them. A bakery shut on 25 December and 1 January, both Fridays, was planned half its loaves for the three Fridays after, and its requisition asked for half the flour. The service now asks on which of the last eight weekdays any goods left the counter's store (`sold_on`), reads the last four of those (`pst.open_days`) and names the days it passed over in the summary. An order taken on the phone, or goods brought back, do not make a day open; a delivery by the back office does.
- An item that sold nothing on a day the store was open still counts as nothing that day.
- A new store with one to three such weekdays is planned from those it has, not from four.
- **Made takes a recipe with an ingredient that is not stocked.** iVendNext refuses a stock entry that names one, so no batch of that recipe could be posted. It is now left out, or opened through its own recipe, as **Raise requisition** always did (`pst.made_lines`), and as iVendNext's own Manufacture entry leaves it out.
- **The plan holds at a chain that rings 19,000 sales a day.** Its reads of the till name one day each (`rows_in`): four days in one read went through every line ever sold of a popular item, 10 seconds, and the press stops at 4.
- In a copy of S64: take `service/app.py`, `pst.py` and `tests/`.

### 0.7.0

**Manifest 0.7.1** (27 December; the service stays at 0.7.0):

- *Production day* is on Desk's *Planning* page (from release 27.1.0), and *Production station settings* stands under its *Set-up*. A site on release 26.12.0 has no such page: the install's window there lists `'planning_screens' is not a kind this product installs`, and nobody has anything to do. An update that opens no window shows nothing. The manifest only: the service, the rights and every step are as they were.

**0.7.0:**

- **Orders due by day.** A counter that ticks **Shows orders** opens its screen on the customers' orders for its items, due at its store today: what is ready, what is still to make, a total by item, and a card an order line. The seven days after are one tap each. The **Orders** button shows how many are still to make, whatever the screen shows.
- **One right day for each order.** A change at the till moves the till's order and never the Sales Order, and blanks its words; head office's *Update Items* moves the Sales Order and never the till's order. The service reads both and settles it (`service/orders.py`): when only one side moved a line, that side's day; when both did, the earlier, with both on the card.
- **Ready** is one tap, and the same button takes it back. When the order's day, quantity or words change after it, the card is to make again and says what changed; a canceled or moved order's card stays for its day. **Change words** keeps what the customer said on the phone beside the first words. **Find** looks an order up by the end of its number, whatever its day. **Print list** prints the day.
- **Work out the day** writes **Ordered** beside *Planned*. The plan and the requisition are the same with it and without.
- An update from 0.6.1 asks for one new right, *Read* on Sales Order. It adds two record types (*Collection time*, *Order note*), two fields and one optional sale detail; the services, the buttons and the feed registration are unchanged. Nothing changes on a counter until its **Shows orders** is ticked.
- In a copy of S64: take `service/` whole, `pst.py`, the manifest and `app.json` (its package names `service/orders.py`).

### 0.6.1

- **Work out the day**, **Raise requisition** and a production report's **Work out** no longer stop at a chain with a great many sales. Two reads used a field on which a site keeps no index, so the site went through its sales one by one: among a million, more than its database held in memory, 5 to 6 seconds and 10 to 14. The service waits 4, so no plan was written for as long as the delivery or the return was on one of the plan's four weekdays.
  - **A sale paid in full and delivered from its invoice** (since 0.6.0) was looked up by the invoice alone, among 92 days. The 92 days did not help. The service now reads the note's customer as well and finds the sale by both, in a few hundredths of a second. So the limit of 92 days is gone: a sale paid long before its delivery is in the plan.
  - **A paid sale given back before it was collected** (since 0.5.0): its hand-over was looked up by the row it hands over. It is now found by the sale that holds the row. A production report's *Work out* made this read too.
- **A recipe and a stock entry are read by named fields.** Opened whole, each brought every item's cost to the service (a stock entry since 0.1.0, a recipe since 0.2.0), and the station's answer to *Made*, *Wasted* and *Cut* held the entry's value, which the page never showed. A cut's cost is still read where the recipe sets its rate by hand (*Manual*). iVendNext still answers each record the service makes with the whole record: no call of its API answers less.
- The lead no longer meets *Cannot Fetch Values* when choosing the company in the settings: **PP PST Manager** has *Read* on Company in place of *Select*. An update asks for that one right.
- Every other figure stays as it was, and a site on an earlier version has the quick press as soon as the service is updated. From then the service also reads that customer's name there.
- In a copy of S64: take `service/app.py`, `service/without_till.py`, the manifest and `tests/`.

### 0.6.0

- **An order the back office delivers is in the plan and its requisition.** Goods a customer ordered at the till, or paid for in full, and that left with a delivery note made in Desk or on iVendNext Handheld were not counted, so **Work out the day** planned too little and **Raise requisition** asked the main store for too little (since 0.5.0). They now count once, on the note's day and at its store; a till's own hand-over makes a delivery note too, and it is never counted a second time. Goods brought back to the back office come off on the day they came back. The rule is S22's, copied as it is (`service/without_till.py`, `without_the_till`), and `no_till` in `service/app.py` reads the notes. A production report's *Sold* still counts the till's own lines alone: a tagged piece leaves by a till.
- **A day planned a week or more ahead** reads the last four of its weekdays that are over. It took today as one of them, still selling, so its plan was too low (since 0.2.0).
- A day whose requisition was canceled no longer names it when the next press raises none.
- On v15, a cut's selling price is the item's own: a price made for one customer, one supplier or one lot could pass for it (since 0.2.0), and it no longer leaves the site.
- An update from 0.5.0 asks for one new right, *Read* on Delivery Note. The services, the feed registration and the buttons are unchanged. A site on an earlier version keeps its plan as it was until it updates; the week-ahead plan and the price come from the service, so it gets those at once.
- Not counted: goods delivered by a Sales Invoice with *Update Stock*, which makes no delivery note; an order typed in Desk that no till took; and a sale paid in full more than 92 days before its delivery (0.6.1 has no such limit). Goods the till handed over and the back office took back stay counted.
- In a copy of S64: take `service/app.py`, `service/without_till.py`, `pst.py`, the manifest and `app.json` (its package names the new file).

### 0.5.0

- **The plan and its requisition count each till sale once, on the day its goods leave the store.** From 0.2.0 to 0.4.0 an order counted when it was placed and again when it was handed over, a changed order once more for each change, a sale paid in full and collected later twice, and an order still waiting counted too. So **Work out the day** planned too much, and **Raise requisition** asked the main store for too much. An ordinary till sale was right. The rule is S45's (each line's own `transaction_mode`): `STILL_HERE` in `pst.py` and `left_store` in `service/app.py`. An item sold by the box now counts its units, not its boxes. A production report's *Sold* and *Sell-through* follow the same rule (they counted an order twice from 0.1.0).
- **Every cut of a carcass is planned**, not its main cut alone. The requisition still asks for carcasses by the main cut, and its answer says to check the other cuts' lines.
- **Raise requisition** works the day out again before it raises, and two people pressing it at once raise one.
- The day's lines show each item's name. On a new day, pick one of the counter's stations in **Station** and *Fresh counter* fills by itself, or type the counter's name as before; a name the settings do not hold is answered with the names they do. A station's **Link** is a link to press.
- **Made** refused because something is counted whole says so, and how many the recipe makes at a time.
- A counter with hundreds of items: every long read is cut to a site's 4,094-byte request line, and a site gets at most eight list reads at once.
- An update from 0.4.0 adds the two fields and asks nothing new. The services, the feed registration and the rights are unchanged, and the figures come from the service, so a site on an earlier version gets them too. **A requisition already raised keeps its figures:** on an open one the main store has not sent yet, compare it with the day's plan worked out again, cancel it if it asks for too much, and press **Raise requisition** again.

### 0.4.0

- From the walk of 19 Dec on a 26.12.0 site: **Make link** asks *Make this station's link? If the station is open on an earlier link, that link stops within 15 seconds.* (it spoke of *the old link* on a new station that had none), and its answer names the station by its title (*Station 2's link is made*), not by its record number.
- A production report's *Summary*, a production day's summary and *Raise requisition*'s answer write their dates as the site does (System Settings' *Date Format*, such as 12-19-2026), as the report's rows do.
- An update from 0.3.0 rewrites the question in place and keeps every service on and consented (a button's question is not what it sends); the new answers come from the service, so a site on 0.3.0 gets them too. A summary already worked out keeps its dates until **Work out** is pressed again.

### 0.3.0

- From the thrift walk: the worker's own tags today beside her name (*Tagged today: 14*), at every station; the cart's count lists its tags, newest first, each with its own *Take back*; *Send cart* (it was *Cart full*) on an empty cart says *Nothing in this cart yet* and asks nothing; a sent cart prints its slip (where it goes, the cart's number and its pieces) on a tag-sized label; a cart received but not sent (a place refused, an answer lost) is still continued by *Send cart*; a cart kept in the processing room reads *kept*; the *Printed* line keeps its own strip, so it never pushes the tiles under the next tap.
- A production station's title, not its number, in every Desk link to it: the reports' rows, a cart's *Station* and a fresh counter's stock entry's *Production station* (a cart's two entries name the cart).
- *Tagged on* is indexed: the worker's count today reads it.
- An update from 0.2.x keeps every service on and consented; the station's page changes with the service: reload each station's page after the update.

### 0.2.2

- A batch and a cut take the site's Stock Entry Type of that purpose (a site set up on v16 names its Manufacture type *Kitting*); the station tells a site with none.

### 0.2.1

- From a test on the demo site: a fresh counter's item and reason tiles wrap a long name; the counter's name shows before a worker taps; *Raise requisition* says the day's plan is made when nothing is left.

### 0.2.0

- A fresh counter: Made, Wasted and Cut at the station, each the engine's entry (a carcass split by its recipe on v16, by weight x selling price on v15, adding up to the carcass's cost exactly), and a tap sent twice posts once. The Production day's plan comes from four same weekdays' sales, with its requisition from the main store. A tagging station is unchanged; an update keeps its settings, stations and services.

### 0.1.0

- First version in the kit: the station's screen and its tags, the color of the week, Cart full posting each cart once, and the production report by worker and by color week.
