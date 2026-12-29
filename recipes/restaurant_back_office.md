# Recipes and food cost: a restaurant's back office

A café, a restaurant, a bakery or a cloud kitchen sells dishes, not the bun, the patty and the coffee beans in them. The retailer wants three things:

- the ingredients come off stock as the dishes sell, so the stock and the food cost are correct;
- the cashier sees a dish's allergens, and the receipt prints them;
- the manager knows what sold, who sold it and when in the day.

This recipe does it with the retailer's recipes (the engine's bill of materials), the retailer's stock issues and three buttons.

**Reference implementation:** `samples/s45_restaurant_back_office/`.

**When to use it.** The till already sells a dish as a plain item that is not stocked, and the retailer can already give an item a recipe: a Bill of Materials, the parts and how much of each makes one. What is missing is the step between them: nothing in iVendNext takes a recipe's parts off stock when a dish is sold. For the till's screens (an open check, courses, the kitchen screen), see what the POS app already does. This recipe covers the back office.

**The four rules, here.** No code runs inside the retailer's iVendNext. The app calls one address, your service, and only when someone presses one of the buttons. The service books stock only through a Material Issue in the retailer's name. iVendNext checks it as it checks any issue (stock, units, periods, accounts). The app takes up each sale once: the app's issue names the sale before any stock moves. The allergen check only reads.

**Who needs a licence** for *Recipes and food cost*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the manager and the cashier see

1. The cashier rings the dishes as today. If the retailer has added the field rules, each line shows its allergens (*Allergens: Cereals containing gluten, Milk, Eggs*) and the receipt prints them under the item.
2. After the day's close the manager opens the company's **PP RBO Settings** record and presses **Issue ingredients**, then confirms: *"Take the ingredients of this company's new till sales off stock, one stock issue per store and day?"*
3. *Recipes and food cost — Issued the ingredients of 1 store-day. 3 sales taken up.* The **PP RBO Issue** list shows the store-day *Issued*, with its Material Issue, the ingredients it took and every line of its sales. Pressed again: *Nothing new to issue.*
4. When the store is short of a part: *1 store-day is short of stock: open the issues marked Short.* The issue names it: *Not issued: Café is short of HK4-BEANS (needs 1.908, has 1.866). Receive or count them, then press Issue ingredients again.* After the delivery, the next press books it.
5. At the month's end, after the stock count, the manager makes a **PP RBO Food Cost** record for the kitchen's store and the month and presses **Work out food cost**: *Food cost at Café: 31.4% by recipe and sales, 33.9% actual, on sales of 48,210.00.* The record lists each ingredient: used by recipe, sold as it is, other issues, missing at the count, and the difference in cost.
6. The manager opens the **PP RBO Covers, turns and tips** report, which opens on today and the seven days before it, the newest first. It has one row for each issue (a store's day) and a *Totals* row. Each row shows the day's sales, covers, table turns (each check counts on its first sale), the average time at the table (from opening a table's check to paying it), tips taken at Pay, and sales net of tax. Each issue lists its checks with the table, the server, the covers and the tip. The *Sales by item* report names each check's server, not the till that took the payment.
7. The menu's owner opens the *Allergen check* list, presses *Add*, saves (an item group is optional: blank checks the whole menu) and presses **Check allergens**. Or they tick the dishes in the Item list and press it there: *2 dishes miss an allergen of their recipe. Open the check for every finding.* Desk opens the **PP RBO Allergen Check** record: HK4-BURGER misses *Sesame, Mustard (from HK4-BUN, HK4-MUSTARD)*, HK4-COMBO misses its burger's, HK4-COFFEE has *Diary*, not on the list.

![A dish rung at the till on a demo site, its allergens under the line](../samples/s45_restaurant_back_office/screenshots/01_till_line.png)

![The store-day's issue after Issue ingredients: Issued, its Material Issue and the ingredients it took](../samples/s45_restaurant_back_office/screenshots/04_issue.png)

![The food cost record after Work out food cost: cost by recipe and actual, against sales](../samples/s45_restaurant_back_office/screenshots/06_food_cost.png)

![An allergen check: the dish leaves out Milk, which its cheese carries](../samples/s45_restaurant_back_office/screenshots/07_allergen_check.png)

## Steps

<a id="settings"></a>
1. **A settings record type**, one record for each company (see the sample's `manifest.json`). Its fields:
   - *Issue sales booked from* (a moment, required: the service never issues sales before it);
   - *Look back (days)* (7);
   - *Count deliveries from* (a moment, filled in: the delivery notes before it are never counted, because until then people took those ingredients off by hand);
   - an optional *Kitchen store* (one kitchen cooking for several stores or brands);
   - a table of *Day parts* (a name, from, to; an end before the start runs past midnight);
   - a table of *Holds*: a hold is a choice the till rings to leave something out, like *No Onion*, and the row names the ingredient it leaves out;
   - the retailer's allergen list;
   - a read-only press stamp that your service writes.

<a id="issues"></a>
2. **An issue record type**, one for each store and day. Only your service's role writes it. Its fields:
   - the store, the store issued from, the day and its last sale's time;
   - a status (*Pending*, *Issued*, *Short*, *Refused*, *Nothing to issue*);
   - the Material Issue, and why it is not issued;
   - the sales it names;
   - the day's figures that your service works out (*Number of sales*, covers, table turns, the minutes at tables and their average, tips and sales net of tax);
   - a table of the ingredients;
   - a table of every line sold, each with its till row and the dish row that a choice is rung under;
   - a table of its sales, with each check's place, covers, table turn, server, opening time, service mode and tip.

   Add a read-only field on Stock Entry that links to it:

   ```json
   "custom_fields": [
     {"dt": "Item", "fieldname": "pp_rbo_allergens", "fieldtype": "Data", "label": "Allergens", "insert_after": "item_group"},
     {"dt": "Stock Entry", "fieldname": "pp_rbo_issue", "fieldtype": "Link", "options": "PP RBO Issue", "label": "Ingredient issue", "insert_after": "stock_entry_type", "read_only": 1}]
   ```

3. **The button on the settings record**, for Stock Manager and Stock User (they read the record: iVendNext re-checks it at every press), sending its name and company, and the service that answers it ([Desk action recipe](desk_action.md)).

4. **The service's press**, in this order:
   - stamp the settings record with the retailer's `modified` check. iVendNext refuses a second press at the same moment: say *another press is issuing*. A stamp older than a minute is a press that died;
   - finish any issue left *Pending* (look for its Material Issue by the link first; with none, work its parts out again);
   - read the company's booked till sales (`POS Invoice`, `docstatus` 1, with the check each paid, `custom_mpos_check`, its tip, `custom_mpos_tip_amount`, and its service mode) since the start moment and within the look-back, less those an issue already names, and never an order (header `transaction_mode` `Order`: its ingredients leave when the food is handed over, see *An order counts when it is handed over* below), their lines (`POS Invoice Item`, read with `parent=POS Invoice`, with each row's `name` and the till's link from a choice's row to its dish's row, `custom_cross_sell_parent_line_item_name`), and the checks they paid (`Retail Open Check`: place, covers, server, opened at);
   - read the dishes' items and recipes (`BOM` and `BOM Item` with `parent=BOM`, two lists a level, never one read per recipe), group the lines by store and day, and open each dish into its stock parts; a hold rung under a dish takes its ingredient out of that dish's parts, all of it, at any depth of the recipe;
   - **write the issue first** (it claims the sales), then the retailer's Material Issue in one call (`docstatus` 1), dated at the day's last sale (`set_posting_time` 1), carrying the issue's link;
   - if iVendNext refuses it because stock is short, or because it is dated too early (`BackDatedStockTransaction` where back-dated entries are kept to a role, `SerialNoExistsInFutureTransactionError` where an ingredient's lot was counted since), try once more without a date (iVendNext dates it now: the stock came in after the sales). If iVendNext refuses that too, read `Bin` for the store and write *Short*, naming every short part. Write any other refusal as *Refused*, with iVendNext's words;
   - **never take off what a stock count already left out.** A count says what is on the shelf, so the food the kitchen used before it is off the books already. *Short* asks the manager to count, and an entry booked after that count takes the ingredient a second time. So read the site's counts at that store since the store-day began (`Stock Reconciliation`, submitted, with its rows' fields in the same read, never an *Adjustment Entry*). Of an ingredient counted, take only what was sold after its last count; one that nobody counted is taken whole. An entry dated at the day's last sale stands before a later count, and iVendNext keeps that count, so there only the counts up to that sale matter. A row whose quantity did not change (its cost alone was put right) is no count, but iVendNext keeps its quantity all the same: an entry dated before it moves nothing, so book that one undated. Say on the issue what was not taken off. In the sample, `less_counted` in `backoffice.py` is the rule: copy it into any app that books stock some time after the goods left;
   - if a store-day's recipe refers back to itself, or its sales name no store, write it *Refused* with the reason, and book nothing;
   - then try up to five issues left *Short* or *Refused*: *Short* first, oldest first. Work their parts out again from their lines and the recipes as they are now. (A manager may set one to *Left out* instead, and the service never tries it again.)
   - stop starting anything new after five and a half seconds and say more is waiting; clear the stamp. ⚠ When iVendNext's answer never came back, leave the stamp: iVendNext may still be writing, and a second press would book the same sales. It lapses after three minutes, and the next press finds the entry by its link.

   <a id="orders"></a>
   **An order counts when it is handed over.** The till books an order, each change of it, its hand-over and its return each as a `POS Invoice` of its own, and all of them stay submitted. Add up every submitted sale and an order's food leaves stock twice, a changed order's three times. Each line's own `transaction_mode` says whether its goods left with it, never the sale's header, because one sale can hold a dish taken now beside another handed over later:

   | The line's `transaction_mode` | What it is | Counts |
   |---|---|---|
   | `Sale` | sold and taken now | yes |
   | `Order` | ordered (a change books the order again, and a cancellation books it below zero) | no |
   | `FulFillment` | paid for now, handed over later | no |
   | `Delivery` | the hand-over of either | yes, on its own day and at its own store |
   | `Sale Return` | a return of a till sale | yes, unless its `custom_original_transaction_mode` is `Order` or `FulFillment` and no `Delivery` line names the same `pos_invoice_item`: those goods never left |
   | `Item Return` | a return with no receipt | yes |
   | `Quotation` | a quote | no |

   In the sample's `backoffice.py`, `handed_over` is the rule for a line and `unreturned` finds the returns to check: copy both into any app that counts goods when they leave the store. A site keeps no index on `pos_invoice_item`, so never look a `Delivery` line up by it alone: read the row's `parent` by its name, then the hand-overs of that sale (`custom_deliver_against`), as `_unreturned` in `service/app.py` does. <a id="without-the-till"></a>
   **An order delivered without the till.** The back office can deliver a till's order in Desk, and staff can on iVendNext Handheld. That makes a Delivery Note and no hand-over at a till, so the table above never sees it. A till's own hand-over makes a Delivery Note too, and nothing on a note says who made it. So take, for each line of the Sales Order, what its notes delivered less what the till handed over: the rest is the back office's. The sample's `service/without_till.py` is that rule. Copy it with its test, and give your role *Read* on Delivery Note. Then:
   - treat each note, for each order on it, as a sale of its own: claim it by the note's and the order's names, on the note's day and at its line's store;
   - find a paid sale's note by its invoice (`against_sales_invoice`, the till sale's `consolidated_invoice`), an order's by its Sales Order;
   - **name the note's customer in the same read of the till's sales** (`["customer", "in", [...]]` beside `["consolidated_invoice", "in", [...]]`). A site keeps an index on a sale's customer and none on its invoice: by the invoice alone, a site with a million sales, more than its database held in memory, took 6 to 9 seconds. Holding the read to 92 days did not help: of a year's sales, the site still read them all. A note and its invoice always have the same customer, so nothing is missed. This works because goods collected later always name a customer: the walk-in customer holds most ordinary sales, so there it does not help;
   - a note canceled after its issue, and the goods delivered again, on another note or at the till: take only what the canceled one did not;
   - never take a note older than your look-back: the issue that took it may be older than the issues you read;
   - a return to the back office (`is_return`) gives back the sale, not the food;
   - match a choice (*No Onion*) to its dish through the till order's own lines: the note does not carry the link.

   Two more things to know: a hand-over's choice (*No Onion*) still names the **order's** row of its dish, so match it through `pos_invoice_item`; and a site refuses a request line over 4,094 bytes, so cut a long list of names by its length in the address, never by a count.

<a id="food-cost"></a>
5. **A food cost record type** (a company, a store, from, to; the totals and a table for each ingredient, read only) with a **Work out food cost** button. The button's service:
   - reads the store's `Stock Ledger Entry` rows for the period;
   - reads the app's Material Issues (by the link) and the retailer's other Material Issues;
   - reads the period's counts (`Stock Reconciliation Item`, read with `parent=Stock Reconciliation`: counted less what the books had);
   - reads the sales of the app's issues;
   - writes the lines and totals with the record's `modified`, so it never writes over an edit made in the meantime.

<a id="allergens"></a>
6. **The allergen check** on Item (list and form), and on the check record itself (form), for Item Manager. A check made from its own list names an item group, or none for every item sold that has a recipe (a cake baked in batches and kept in stock too): the service finds the dishes and writes what it found into that record. Give that button a service of its own: iVendNext clears a service's consent when a button is added to it, so your old button would stop at every retailer's update. Read the ticked items, their recipes at every depth, the parts' *Allergens* and each variant's template. Include a stocked sauce's recipe too, because its ingredients' allergens are in the dish; read a row's sub-recipe first. Write every finding to a check record: a dish missing an allergen and from which part, a variant with none of its template's, a dish with none typed, and a word not on the list. Answer with `open_record` to that record: a message has room for 280 characters, and a menu's findings need more. Nothing on an item changes.

7. **The field rules** on each till theme that the retailer's tills use (POS Studio, *Fields*): `cart_line` and `receipt_preview`, `show` `pp_rbo_allergens` labeled *Allergens* ([field rules recipe](field_rules.md)). They name the retailer's theme, so the retailer adds them; your manifest can carry them only when you know the theme. The till shows the field of the item sold, so a variant needs a value too. Type it, or let **Item Variant Settings** copy it where every variant shares the template's allergens (a template's save then writes over each variant's value). The shipped receipt prints it. A receipt layout that the retailer made prints it only if it calls the till's item-fields reader.

8. **Three reports** in your manifest: the issues' lines (*Sales by item*: date, store, sale, item, quantity, amount, who rang it: the check's server, else whoever booked the sale, day part), the issues themselves (*Covers, turns and tips*: one row per store's day, with its number of sales, covers, table turns, average time at the table, tips and sales net of tax) and the food cost lines. Desk's *Totals* row adds up the rows it has loaded, up to 2500 (POS build `2.1.0.717` or later). So *Sales by item*, a row for each line sold, opens on yesterday, because a week of lines can be more; *Covers, turns and tips*, a row for each issue, opens on today and the seven days before it (both a `Timespan` filter). The food cost lines have no *Totals* row. An average is text, so the *Totals* row does not add it up. The tips by server are on each issue, under *Checks, covers and tips*.

9. **Plain names in Desk:** the manifest's `translations` block, language `en`, gives each record type and report a plain name (*Ingredient issue*, *Recipes and food cost settings*), and the prefix itself the app's title (it heads the app's own menu), so Desk never shows the app's code. Your prefix stays the record types' real names.

## What the retailer does

- Makes each dish a plain item that is not stocked, with a Bill of Materials, submitted and default. (The Desk form's item picker lists stock items only: type the dish's code.) Whoever makes them needs the role Manufacturing User (or Manufacturing Manager), with the Manufacturing module open for the site and that user. Otherwise Desk answers *Page bom not found*. The app's role reads them without either.
- **Puts each swap on the menu.** A dish where the guest chooses the milk has no milk in its recipe. Each milk choice in its pick-one *Milk* group is an item with a recipe (its pour of that milk) and *Allergens*. The ingredients then come off as rung, and the till prints the oat milk's allergens under the oat milk's line.
- **Adds each hold to the settings.** Each choice that leaves something out (*No Onion*) gets a row under *Holds* naming the ingredient.
- Grants the app nothing: its rights are in the sample's manifest (`role_rights`).
- Sets the ingredients' expense account (their Item Defaults or their Item Group) to their cost of goods sold account, if that is where they want the ingredients booked; the app sends no account.
- For a service they run (not hosted), presses **Generate Keys** on the app's user (`pp_rbo@integration.example`, or `pp_rbo@integration.invalid` where an install before release 27.1.0 made it) and gives the service that key. The site hands a hosted service its key.
- Presses *Issue ingredients* each day after the close, and counts their stock before working out a period's food cost.

## Limits

- The ingredients come off at the press, not at the sale; a short store-day waits for a delivery or a count.
- An issue booked at the press, after a delivery or where back-dated stock is kept to a role, is dated that day, not the sales' day.
- A count holds from its own date and time. One typed in later needs *Edit Posting Date and Time* with the moment the shelf was counted, or what sold in between is taken as counted too. Enter a count before the press: one entered after it, dated before an issue that was booked at the press, takes those ingredients twice.
- Count when the kitchen is closed. A dish made before a count and paid or handed over after it (an order cooked the evening before, a table still open) is taken again, and so is a sale rung offline before the count that reaches the site after it.
- A count that leaves an ingredient's quantity as the books had it is not seen as a count: iVendNext drops that row. Where the shelf holds just what the books say for every ingredient, set the issue to *Left out*. An ingredient kept by lot is taken as counted once one of its lots is: count all of them.
- What a count left out is under *Missing at the count* on the food cost, not under *Used by recipe*.
- Only till sales; a returned dish takes nothing back; a dish that is itself a stock item is never opened.
- An order's ingredients leave at its hand-over, whole, on that day: an order cooked the day before and collected today comes off today. A sale paid in full and collected later is in *Number of sales* on both days, with its food sales on the second.
- An order or a paid sale counts when a till hands it over or a delivery note delivers it. Delivered by a Sales Invoice with *Update Stock* ticked, it has no note and takes nothing: take those ingredients off by hand, unless they were counted since.
- An order taken in Desk, never at a till, is not counted.
- A delivery note canceled for good after its issue keeps its issue, as a canceled till sale does.
- The time at the table runs from opening the check to its last payment. Where guests pay as they order, that is a minute or two. A check left open for more than ten hours, and a tab, are not timed.
- The site needs the standard Stock Entry Type *Material Issue*. Where it is missing (a site set up in another language has it under its own name), every issue is *Refused* with *Could not find Stock Entry Type*: make one with that name and that purpose, then press again.
- An ingredient counted in whole units takes whole quantities: a recipe using half a bun is refused by iVendNext and named on the issue.
- The kitchen ticket does not print the allergens. The till shows at most three extra item fields for each theme, and the field has room for 140 characters.
- The service never takes up a sale older than the look-back. A till sale canceled after its issue keeps its issue. A sale canceled and amended in Desk, with its date left as it was, is not issued again.
- A dish rung before its recipe was made issues nothing; its issue names it.
- A combo leaves out of its recipe the side or drink the customer chooses as an option line, or that part comes off twice. A milk choice's recipe is one pour, whatever the cup's size. A check's covers and its table turn count on the first of its sales that a press takes up. A table paid in two parts across two presses counts twice, so press once after the close. A hold with no row under *Holds* takes nothing off the dish. A hold on a line a promotion split into two rows (two burgers, the second at half price) leaves the ingredient out of the first row's dish only: the second's still comes off.
- Reinstalling removes the app's issues: set *Issue sales booked from* again, or the same sales are taken up twice.

## Technical notes

- **Why not the engine's *Get Items*.** A Material Issue *from BOM* explodes one recipe per entry (`fg_completed_qty` of one `bom_no`), so a day of many dishes would be one entry per dish. The service reads the same recipe rows (`stock_qty` per `quantity` made) and books one entry per store-day.
- **Cost of goods sold** follows the retailer's default chain for an issue row: the item's default expense account, else its group's, else the company's stock adjustment account. iVendNext keeps a row's account if the caller sends one. This recipe sends none, so the retailer's setting applies.
- **Food cost.** Theoretical = used by recipe + sold as it is; actual = that + other issues + missing at the count. Receipts and transfers between stores are not use.
