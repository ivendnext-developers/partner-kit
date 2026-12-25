# Production station for donated goods

A production station is a screen where a worker prices and tags donated goods. A thrift chain's processing room sorts donated goods, prices each piece from a short list of price points, tags it and puts it on a cart for a store. The tag carries the price inside its barcode, so the till charges it. Its color says which week it was made, so a store can mark down a color that has stayed too long. A worker learns the station's screen in one shift: they tap their name once, then a category and a price, and each tap prints one tag. *Send cart* puts the cart into stock at no value and moves it to the store. A Desk report counts who tagged how much, by day and hour, and what each color week sold.

**Reference implementation:** `samples/s64_production_station/`.

**When to use it.** Use it for a fresh counter (a bakery, a deli, a butchery) that plans what to prepare each day and records what it makes and wastes; or for a processing room that tags from fixed price points by category, with a tag color that changes each week: a charity's thrift stores, or a resale chain's sorting center. The workers need no iVendNext user and no sign-in.

**The four rules, here.** No code runs inside the retailer's iVendNext. The two Desk buttons and each station's page call one address, your service. The service reads and writes as the app's user, through the record API, the engine's label encoder and barcode reader, the till's partner API (`get_count`, `bulk_update`) and nothing else. It moves no money and states no value: the stock is received at no value, and the price is in the tag.

**Who needs a licence** for *Production station*: the app itself needs none. Its people: none for the station screens, which open by a link; a Desk user for the lead and the section head. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

<a id="settings"></a>

![A station's screen: the categories, the chosen category's price points and the tag just printed](../samples/s64_production_station/screenshots/01_station.png)

### Settings

1. Install the manifest, and give the production lead the role **PP PST Manager** first (the install makes it with no user, with *Read* on Company, for its currency, and *Select* on Warehouse and Item Group): the lead makes the settings and the stations. The manifest adds the settings (one per company), the station record, the tag, the cart and the production report record types, two fields (*Tag colour*, one small field on Item; *Production cart* on Stock Entry), four reports, the roles **PP PST Manager** and **PP PST Integration**, the buttons *Make link* and *Work out* and their services, and the feed registration that makes a separate user for the app. The manifest's `role_rights` give the app's role read on Item, Warehouse and System Settings (the site's time zone: today's color follows the site's date), read, write, create and submit on Stock Entry, the lookups those need, and, for sell-through and a fresh counter's plan, Read on POS Invoice (the till's sales; *Report* on it and the retailer's *POS Sale Report* are still given, though the service stopped running it in 0.5.0). From 0.7.0 it also has *Read* on Sales Order, for the orders a counter shows. Of a customer it reads the name alone, on a delivery note made from an invoice, to find the till sale it delivers, and it sends nothing elsewhere. The words on an order may hold a name (*Happy 40th Ana*).
2. **The items.** One item per category and color: an item group per category (*Women's tops*), and in it an item for each tag color, its **Tag colour** filled (*Blue*). Each is on the site's price-in-barcode **Barcode Mask** (the item barcode, the price in cents, the factor 100) with a separate barcode. The station finds the item for the category and today's color, so a worker never picks a color.
3. **PP PST Settings** for the company: the **processing room** (a warehouse); the tag's **width** and **height** in millimeters (50 by 30 unless changed); the **colours** in rotation order and **First colour week starts** (the colors change every seven days from that day, and start again; **Colour for one day** and **On** override one day); the **workers**' names (untick *Active* when one leaves: their tags stay counted); the **price points** of each category (the only prices a tag carries); and the **places a cart can go**, each a warehouse (a store, the outlet, salvage, the online department; the processing room itself keeps a cart there).

<a id="stations"></a>
### Stations

4. The lead (**PP PST Manager**, which the install makes with no user, or a System Manager) makes a **PP PST Station** for each station and presses **Make link**, then **Yes** (*Make this station's link? If the station is open on an earlier link, that link stops within 15 seconds.*): the station's number goes up by one, its signed link is written on it, and the answer names the station by its title. A station open with an earlier link stops within 15 seconds.
5. **The station's browser.** In the shortcut that opens the browser on the station, add `--kiosk-printing` after the program's name in the shortcut's *Target* box (`"C:\Program Files\Google\Chrome\Application\chrome.exe" --kiosk-printing`; the same after `msedge.exe` for Edge), make the label printer the default printer, and open the link with that shortcut. Each tap then prints with no window. A tablet opens its print sheet on each tag: one more tap.
6. **The label printer.** The tag is sized in millimeters from the settings, and the page prints it on a page of that size with no margin: set the same width and height in the printer's driver, and print one tag on your printer and tag stock before the first shift.

<a id="tags"></a>

![A station's screen when it opens: the worker taps their name](../samples/s64_production_station/screenshots/02_names.png)

### Tags

7. The worker taps their name (kept on the station's browser until **Change worker**), a category and a price. The service checks the worker, the category and that the price is one of the category's price points, finds today's color and the category's item of that color, and has the engine make the barcode with the price inside (`get_item_barcode_for_label`). The first time a price is printed, **the engine reads the barcode back** (`resolve_barcode`): the tag prints only when it reads as the same item at the same price, which is what the till will charge. Then one **PP PST Tag** is written (station, worker, category, item, color and the color week's first day, price, barcode, day and hour) and the page prints it: the price large, the category and the color, the Code 128 barcode drawn by the page itself, and its digits.
   Beside the worker's name, *Tagged today: 14* counts her tags today at every station, without the ones taken back.
8. **Undo last tag** takes back the last tag printed at this station, before its cart is sent. A wrong tag further back: tap *In this cart*, which lists the cart's tags (the last 100), newest first, each with its own **Take back**. A tag taken back is never received; one already in a sent cart is refused. If the answer to a tap or an undo does not come back, the worker taps again: the same tap counts once.

   ![The cart's tags, newest first, each with its own Take back](../samples/s64_production_station/screenshots/07_cart_tags.png)

<a id="carts"></a>

![A tag: the price, the category and the color's name, and the barcode with the price inside](../samples/s64_production_station/screenshots/03_tag.png)

### Carts

9. **Send cart** shows the places; a tap sends the cart. On an empty cart it says *Nothing in this cart yet* and asks nothing; a cart received but not sent yet (a place refused, an answer lost) is still continued. The service gathers the station's tags since the last cart, makes a **PP PST Cart** and posts, as the app's user, a **Material Receipt** of the tags into the processing room, one line per item at rate 0 with *Allow Zero Valuation Rate*, then a **Material Transfer** of the same lines to the place chosen. Both name the cart in *Production cart*. A cart kept in the processing room gets the receipt only, and moves later with the engine's transfer or on the Handheld. A sent cart's **slip** prints on the station's label printer: where it goes in large, the cart's number and its pieces, for whoever pushes it.

   ![What a cart's slip prints, here on a 50 by 30 mm label: where the cart goes, the cart and its pieces, and its number](../samples/s64_production_station/screenshots/08_slip.png)
10. **Each cart posts once.** Before each entry the service looks for a submitted one that names the cart and takes it instead. A second tap of a cart just sent answers the same cart; a tap after a lost answer, or after a failure between the two entries, continues the same cart and finishes it (within a minute of the first it says the cart is being sent). A place that cannot take the cart says so, and another place tapped sends the same cart there; its receipt is never posted again. A station has one open cart at a time, and a cart kept in the processing room stays where it was received whatever the settings later say.
11. The lead may type the cart's **Pounds** in Desk. After a cart is sent, the lead corrects it with a stock entry.

<a id="reports"></a>

![Sending a cart: the worker taps where it goes](../samples/s64_production_station/screenshots/04_cart.png)

### Reports

12. The lead makes a **PP PST Report**, names two dates (and the settings, if the site has more than one company's) and presses **Work out**. It writes a row per day, station and worker (pieces, the clock hours in which the worker tagged, pieces per active hour) and a row per color week that overlaps the dates: *tagged* (the week's non-void pieces), *sold* (that color's units that left the places that are stores, from the week's first day until the color's next change, or today) and *sell-through* (sold ÷ tagged; blank when nothing was tagged). Each press replaces the rows. A row names its station by the station's title, as every Desk link to a station does.

   ![A production report worked out for one day: the worker row counts that day at Station 2, and the color week row counts the whole week](../samples/s64_production_station/screenshots/09_report.png)
13. Four reports list them: **Production by worker**, **Sell-through by colour**, **Carts** and **Tags** (every tag; Desk groups them by category, hour or price).

<a id="fresh-counters"></a>

![A butchery's station: Cut, a forequarter's weight and each cut's](../samples/s64_production_station/screenshots/06_fresh_cut.png)

### Fresh counters (0.2.0)

14. **A bakery, deli or butchery** uses the same station: a **PP PST Station** whose **Fresh counter** names one of the settings' **Fresh counters** (its item group, its store, its main store and its staff). A station with that field blank tags as before. The recipes are the engine's recipes: each item the counter makes has a default recipe (BOM); a carcass's recipe has the carcass as its one ingredient, the main cut as its item and the other cuts as its other outputs (v16 *Secondary items* with each cut's cost share; v15 *Scrap items*); it is the main cut's default recipe. The waste reasons are the retailer's **Stock Entry Types** with the purpose *Material Issue*. An item made or cut that is tracked by lot needs *Automatically Create New Batch*; the lots drawn are picked oldest first by Stock Settings' *Auto Create Serial and Batch Bundle For Outward* (on by default).
15. **Made** posts, as the app's user, the engine's **Manufacture** from the item's default recipe: the ingredients for that many drawn from the counter's store, the batch put into it, no rate set, so the engine values the batch at its ingredients' stock value. **Wasted** posts a **Material Issue** from the counter's store whose type is the reason tapped. Each entry names the station and the tap (*Production station*, and the hidden *Station tap*): when a tap's answer is lost, the worker taps again and it posts once.
16. **Cut** asks the carcass's weight and each cut's. The cuts never weigh more than the carcass, and the shrinkage is what is left. On **v16** it posts the engine's Manufacture from the carcass recipe, each cut on its recipe row, so the engine splits the cost by the recipe's cost shares. On **v15** it posts a **Repack**, made as a draft so the engine reads the carcass's cost, then submitted with each cut's rate (*Set Basic Rate Manually*) at its share of weight x selling price (the default selling price list) of that cost, rounded so the cuts add up to the carcass exactly; a cut with no price is at no value, and when no cut has a price the cost is split by weight, never left unvalued. The entry is submitted at the draft's date and time, and a draft the engine refuses to submit is deleted. The v15 release posts a breakdown with no rates at the cuts' last rates and says nothing: this is why the station sets them. After a site moves to v16, make each carcass recipe again with each cut's cost share (the move turns v15's scrap rows into rows valued at their last rate). The one-retailer service takes the production day's secret as `IVN_DAY_SECRET` (`pp_pst:sub:day`).
17. A **PP PST Production Day** (the counter, the day) has two buttons. **Work out the day** writes a line per item the counter makes: *planned* (the average that left the counter's store on the last four same weekdays that are over, every cut of a carcass on its own line), *made* and *wasted* that day at the counter's stations. **Raise requisition** asks for the day it is needed by, works the day out again (goods were made since, or an order was handed over) and submits one **Material Request** (Material Transfer) from the counter's main store for the recipe parts of what is still to make (planned less made), less what the counter's store has; a second press says it is already raised. A carcass is asked for by its main cut alone, and the answer says to check the other cuts' lines. A third service, *Production day service*, answers both, never *Work out*: a new button that names a service a site already has clears that service's consent on every site that updates, so an update from 0.1.0 keeps *Make link* and *Work out* switched on and consented, and the install's consent covers the new one. The main store sends what the requisition asks for with a stock transfer.

    **What the plan counts.** A till line counts on the day its goods leave the store. The till books an order, each change of it and its hand-over each as a sale of its own, so adding up every submitted sale, or *POS Sale Report*, plans an order twice and a changed order three times or more. Read `POS Invoice` by its lines and leave out the lines whose own `transaction_mode` is `Order`, `FulFillment` (paid for now, handed over later) or `Quotation`; the hand-over is a line in mode `Delivery`, on its own day. A return of goods never handed over takes nothing off. The table of modes is in [Recipes and food cost](restaurant_back_office.md) (*An order counts when it is handed over*); here the till's part is one grouped read (`left_store` in `service/app.py`), in each item's stock unit. An order waiting for the planned day is not in the plan: the section head makes it on top.

    **An order the till did not hand over (0.6.0).** The back office, or staff on iVendNext Handheld, can deliver a till's order with a delivery note, and no till line says so. A till's own hand-over makes a delivery note too, and nothing on the note says who made it. So for each line of the order the app takes what its notes delivered, less what the till's hand-overs delivered: the rest left without the till (`service/without_till.py`, the rule of [a retailer's loyalty program](customer_owned_loyalty.md)). It counts on the note's own day, at the note line's store, and goods brought back come off on their day. A sale paid in full and delivered from its invoice is found by the note's customer and the invoice together. An order the till handed over whole costs two reads, side by side, and no more. **Never look a till sale up by `consolidated_invoice` alone, nor a hand-over by `pos_invoice_item`:** a site keeps no index on either, and among a million sales the two took 5 and 11 seconds here; holding the first to 92 days did not help. Name the customer in the first, as goods collected later always have one (the walk-in customer holds most ordinary sales, so an invoice that the back office makes out to it stays slow), and find the second by the sale it hands over (`custom_deliver_against`). [Recipes and food cost](restaurant_back_office.md#steps) has both. This needs *Read* on Delivery Note; a site that has not updated answers 403 and keeps its plan as it was.

<a id="orders"></a>

### Orders due by day (0.7.0)

18. **The settings.** Tick **Shows orders** on the counter's row and make a **PP PST Collection Time** for each time a customer may choose. The manifest adds a sale detail, *Collection time*, that lists them at the till; it is never required, and it shows on every till of the site until its **Sale Attribute** is made inactive. The cashier types the size, the filling and the message as the till's **Line note**.
19. **The list.** The station opens on **Orders**: today's order lines for the counter's item group at its store, earliest first, with the time, the item, how many are left, the words and the order's number. What was due yesterday and was not collected stays below for one day, and the seven days after are one tap each. **Ready** is one tap, and the same button takes it back: it writes a **PP PST Order Note** and posts nothing.
20. **Which record is right.** A till order is in two records, and neither alone is right:

    | | The Sales Order | The till's order |
    |---|---|---|
    | A change at the till | takes the new quantity; keeps its first day; its lines lose their words | a new till order with the new day, the words and the collection time |
    | *Update Items* in Desk | takes the new day, quantity and words | does not change |
    | Canceled whole | *Closed*, its lines still on it | |

    So take the lines, the quantity and the store from the Sales Order (submitted, not *Closed* or *On Hold*). Left to make is the quantity less delivered less returned. Take the words from the Sales Order's line when it has any, else from the live till order's line. For the day, compare the Sales Order's line with the first till order that carries the line (`so_detail`): if they are equal, nobody in Desk moved it, so the live till order's day is right; if not, the Sales Order's is. If both sides moved it, show the earlier day with both on the card. A line that the till added in a later change took the Sales Order's first day, so there the till's day is right: such a row was made after the till order that carries it. The live till order is the one that no other names in `custom_pos_recall_reference`. `service/orders.py` has the rules with no reads in them.
21. **A sale paid in full and collected later has no Sales Order.** Its lines wait at the till in mode `FulFillment` until they are handed over (`custom_is_fulfillment_delivered`) or given back (`custom_is_fulfillment_returned`).
22. **The reads.** An order that the till moved into the week has its new day only on the till order's plan rows. So read both sides by day, then look each side up from the other: the till orders by `custom_sale_order_reference_number`, which has an index. Read a till order's lines, its plan rows and its sale details apart: one read that names two tables answers a row for each pair. Ask for the fields you use and no other: a Sales Order holds the customer and the amounts, and here neither leaves the retailer's site (`SO_LINE` in `service/app.py`, and a test that holds the service to it).
23. **Ordered is not Planned.** The plan is an average of what left the store, and past orders are in it, so adding today's orders would count a usual day's orders twice. **Work out the day** writes *Ordered* beside *Planned*, and the requisition leaves it out: before a peak the section head asks the main store for those ingredients separately.

## Limits

- *Ready* on the counter's screen does not mark the order on the till's pickup board, and does not tell the customer.
- A sale paid in full and collected later stays on its day, and one day after, when the back office delivers it: only the till marks it handed over.

- A price that is not one of a category's price points is never printed at the station: one-off pieces are priced in the store.
- A site whose labels do not carry the price their scan reads back (an engine before its label fix of 12 October 2026, which every iVendNext release from 26.12.0 carries) refuses the prices it cannot carry, with *This price cannot be printed on a tag yet. Tell your lead: iVendNext needs an update.*
- A cart has at most 5,000 tags; a report covers at most 92 days.
- *Sold* counts every unit of the color's items at the stores in the window, the color's earlier weeks' pieces too.
- A station needs the internet: no tag prints and no production posts offline, and the screen says so; the station keeps nothing offline.
- At a fresh counter the plan counts no goods delivered by a Sales Invoice with *Update Stock* (there is no delivery note) and no order typed in Desk that no till took; goods the till handed over and the back office took back stay counted.
- At a fresh counter the plan reads four same weekdays and rounds to one place; the requisition opens recipes up to six deep; the station prints no label and picks no lot.

## Technical notes

- **The link is an authorization.** A station's link carries the site, the station record, its number and an HMAC-SHA256 signature of the three with the *Make link* subscription's secret, after `#`. The service checks the signature before it reads anything, then reads the record and refuses a link whose number moved on or whose station moved to other settings. The number, the link and what it was made for are written only by the app's role and System Manager.
- **The page decides nothing.** The price, the color, the item and the barcode are the service's answer; the page prints exactly that. Its policy allows nothing from another site, no inline script and no image.
- **A cart posted once.** Each stock entry is made submitted in one call. Before it, the service looks for a submitted entry of the same purpose naming the cart. A cart written in the last minute is being posted by another call, so a second call answers *busy*; the cart's hidden *Open for* field is unique, so two calls at once make one cart.
- **Today's color** follows the site's date, from its time zone (System Settings), read once an hour. A copy of the function keeps a verified station and its settings for 15 seconds, a category's item of a color for a minute, and a price the engine read back for ten minutes: the next tag at that price is one write.
- **A record opened by its name brings everything on it.** A recipe brings each ingredient's cost, and so does a stock entry. The service asks the list for the fields it uses, a table's as `items.<field>`, with the record's name as the filter (`boms` and `moved` in `service/app.py`). Four things to know: the rows come in no order of the record's, so ask for `idx` and sort by it; a table with no rows answers one row, its fields blank; each table row counts toward `limit_page_length`, which is 20 unless you set it; and a field that a site's version lacks answers 417, a table that it lacks 500 with `AttributeError`. The answer to a record the service makes (`POST`) is still the whole record.
- **Counting.** *Work out* reads the tags with one grouped read (the record API's `group_by` with `sum(quantity)`) and, where a site refuses that, a page of rows at a time. The press has 7 seconds.
