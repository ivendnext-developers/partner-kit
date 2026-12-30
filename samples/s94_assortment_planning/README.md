# S94: Assortment planning (`pp_rng`)

A chain decides which items each store sells, and from when to when. Today that plan is often a spreadsheet, and somebody types it into reorder levels item by item and store by store. This app keeps the plan in iVendNext Desk and carries it into ordering. A merchandiser plans for *store clusters*, one person approves, and then each new item gets its reorder level in time, each item that leaves stops being ordered, and each store is told.

It decides **which** items a store orders. **How many to reorder** stays with the retailer's own report *Reorder Levels by Store*: the app reads its figures and never works one out. **How many of a new item each store gets first** is the planner's figure: the app splits it by size and drafts the requests. **What goes out of the warehouse later**, a delivery or the part held back, it splits among the stores by what each sells and has, and drafts the transfers. **What there is to spend** it works out as a planner's spreadsheet does, from last year's sales, and **what is left of it** it shows by category and month: the budget, less what has arrived and what is ordered. **How the week went** it shows by category and store, beside last year and beside that plan.

| Where | What happens |
|---|---|
| **Range plan** | the page a planner works on: one item group, the clusters across the top, last season's sales beside each choice. It says what needs a look, shows one store's range, makes the first plan from what the stores already sell, and takes a spreadsheet's rows. Its view **Buy** takes the first orders: a quantity for each new item, or a total shared among the cluster's stores, and beside it what each size gets. Items can be filtered by any color, size or other attribute. Every press is a line of a range change |
| **Store cluster** | a name and its stores (*Flagship*, *Main street*, *Small*). **Read sales** puts each store's sales of the category beside it, as a week's sales. *Most options* is the number of options the planner wants there at most: the page counts against it |
| **Range change** | items to add or take out, for a cluster or one store, with their days. A new item names a similar one. **Send for approval** works the change out: how many stores get a level, on which day, and where nothing would be ordered. One person approves or rejects |
| **First order**, on a line | how many of a new item each store of the cluster gets, one color at a time, in units or in the supplier's packs; or a total for the cluster, shared by what each store sells. It may also be typed as weeks of sales, counted at full price. The app splits it by size, rounds what is bought to the item's least order and buying unit, and says before the approval what will be drafted. Once approved, each store has a draft request to buy or to move, and a warehouse that fills stores has one for what it must buy. A buyer submits them. The item's reorder level starts once those goods have arrived |
| **Size curve** | how the sizes of a style share a buy: what each size sold in the cluster, how much of the time it was in stock, and the share it gets. Each line has its own. The planner may type a share, and the line uses it when its change is next sent |
| **Share rule** | how a total is shared, kept to use again: by which sales, the least and the most a store gets, and the part held back at the warehouse. A line that names one takes its figures, and the planner may type over them |
| **Send to stores** | a page for the planner. Pick what a receipt brought, or what a warehouse holds, and the goods are split among the stores that range each item: by what each sells a week, counting what it has and has coming, with a least, a most and a part held back. The page says what each store gets of it all, and why one gets nothing. The planner types over any store's figure, notes the day the rest goes out, and presses **Send to the warehouse**. The stock is read again, and each store has a draft transfer for the warehouse to submit |
| **Store allocation** | one such split, kept: its items (*Store allocation item*), what each store gets of them, its transfers and what became of each |
| **Open to buy** | a page for the chain. Type a budget for each category and month, or paste a block from a spreadsheet, and under each is what is open: the budget, less what has arrived, what is ordered and still to come, and what is late. Press a month to see it figure by figure, and a figure to see the orders behind it. A buy drafted here and not ordered yet is shown beside it, as *Planned*. Its second view, **Make the budget**, works a budget out: planned sales, the weeks of stock to end each month with, and the planned intake that follows. Its third, **By week**, shows each category's last week beside the same week last year and its plan. Press a category for its stores, or a store for its categories; under them stands one category week by week, with where its season ends at this pace |
| **Last week** | the view *By week* alone, under the name a planner looks for on the first day of her week. All three roles have it. A press on a store's category shows the styles and sizes behind it. **Copy this table** puts it on the clipboard with a figure a cell, for a spreadsheet |
| **Category budget** | one budget: a category, a month, a company, with those figures beside it as they were last read, what it was made from, and the first budget it had. It imports and exports as any Desk list does |
| **Trading week** | one week of a category, kept each night: sales and units beside last year, their cost and margin, the plan, the stock at its end, what arrived and what is to come. The last week that is over has the stock turn too. The report *Stock turn by category* lists those |
| **Range line** | the plan itself: which item (or one color of it), which cluster or store, from when to when. Only an approved change writes it. Beside each line stand its sales value, margin, class (A, B or C), how much of it sold through and its stock at cost, from the last time its category was read on *Range plan*. The report *ABC classes* lists them. It exports as any Desk list does |
| **Store range notice** | one for each store and change: what joins, what leaves, and what became of each size. It goes to the store's own e-mail address once the change is approved. **Draft the order** drafts what the store's levels call for today |

![Range plan: each item in each cluster, with its sales, its stock and how it stands, what needs a look, and the change being made](screenshots/03_range_plan.png)

![Start from what sold: the first plan of a category, suggested from what at least half of a cluster's stores sold](screenshots/04_start_from_what_sold.png)

![Buy: first orders typed as weeks of sales, a store or a shared total, with a clearance left out of the rate, and above them what the change leaves of its month's budget](screenshots/08_buy.png)

![The sizes of one line: what each sold, the share it gets, a share typed over it, and what the stores get](screenshots/09_buy_sizes.png)

![A total shared: the rule, its figures on this line, and what each store gets](screenshots/10_shared.png)

![Send to stores: which stores get nothing and why, a part of one style kept back until 15 January, and what each store gets of each size](screenshots/11_send_to_stores.png)

![Open to buy: a season of budgets by category and month with what is open under each, and one month figure by figure](screenshots/13_open_to_buy.png)

![Make the budget: planned sales by category and month with last year and what is to come in under each, and one category's sum month by month](screenshots/14_make_the_budget.png)

![By week: last week by category beside last year and the plan, and one category week by week with where its season ends](screenshots/15_by_week.png)

![A store's categories: which of them holds it back, beside what the plan asks of it](screenshots/16_one_stores_week.png)

![The styles and sizes behind one category of a store: what lost most on last year first, with the sizes there are none left of](screenshots/17_one_stores_styles.png)

![One size: what each store sells, has and gets, and what it ends with](screenshots/12_send_one_size.png)

![One store: its range beside its own sales, stock and reorder levels](screenshots/05_one_store.png)

![The window before a change is sent: what it leaves of the budget, what needs a look, and a word for the approver](screenshots/18_before_you_send.png)

![A range change waiting for approval: the planner's word, what joins, the budget, the first orders and their cost, and what needs a look](screenshots/01_range_change.png)

![A line's first order: 24 for each store of the cluster, how many of each size that is in all, and what to know before the approval](screenshots/06_first_order.png)

![Its size curve: what each size of last season's shoe sold in these stores, the share it gets, and what to know](screenshots/07_size_curve.png)

![A store's notice: what joins its range and what leaves, each with its day](screenshots/02_store_notice.png)

**Industries:** Grocery, Hardware and DIY, Fashion and footwear

**When to use it:** stores of one chain sell different items, and new and dropped lines reach some of them late.

**It needs iVendNext release 27.1.0.** Release 26.12.0 has neither the report nor the way to write a level that this app uses.

## Start from it

```bash
ivn new acme_range --from s94
```

## What to change

What a partner usually changes:

- **Where a new item's level comes from:** `Likeness` in `rng.py`. It takes the similar item's figure at the store, else the lowest of the cluster's other stores.
- **What a color is:** `COLOR` in `rng.py` knows a color attribute by its name in seven languages. A retailer that names it otherwise adds its word.
- **The view Buy:** `service/buyview.py` answers it and `service/buy.js` draws it. It has no sum of its own: it calls the plan the send calls.
- **What a clearance is:** `CLEAR` in `buy.py`, 70% of an item's full price or less; and `FULL_OF`, how much of what it sold says what the full price is. A chain that sells at 30% off all year makes it lower.
- **How a first order is split:** `deal` in `buy.py` hands the units out one at a time across the cluster's stores; `Curve` works out the shares. Fewer than ten sold for each size (`FEW_SOLD`) is said to be too few to trust. `curve_rows` works out how much of the time a size was in stock, and `Curve` counts what it sold for all of it; `LEAST_SOLD` says when that is too few to go by, and `MOST_TIMES` how far it goes.
- **How a total is shared:** `out` in `share.py`. It has no word of a first order in it: *Send to stores* calls it too, with what each store has already.
- **What a warehouse can send:** `available` in `send.py`, and `goods` in `service/retailer.py`, which reads the stock, the requests and the transfers behind it.
- **Which stores an item is sent to:** `in_range` in `service/deliveries.py`: those that range it. One that another warehouse fills, or that it joins later, is listed and not ticked.
- **What open to buy counts:** `Open` in `otb.py` has the sum, and `otb_arrived`, `otb_coming` and `otb_buys` in `service/budgets.py` read what goes into it. A buyer's own rules (a reserve for markdowns, a split by supplier) go there.
- **How a budget is made:** `Plan` in `intake.py` has the sum, and `sales_read` in `service/making.py` reads last year and the stock. A chain that leaves new stores out of last year, or plans by quarter, changes it there.
- **What the week compares:** `week.py` has the sums: `YEAR` (the same week is 52 weeks back), `RATE` (a season runs on as last year's weeks did, moved as its last four weeks moved on theirs) and `classes` (A to 80% of the sales, B to 95%). `service/trading.py` reads what is sold, by the rules of S68 and S93: change all three or none.
- **How far ahead a level starts:** `AHEAD` in `rng.py`, two days before the lead time.
- **What is suggested for a first plan:** `suggestNew` in `service/page.js`: an item that at least half of a cluster's stores sold.
- **What needs a look:** `looks` in `service/page.js`.
- **Who approves:** the workflow, which the retailer can change too (below).
- **The names:** the record types in `manifest.json`; `RNG_PREFIX` names them for the service.

More: the [recipe](../../recipes/assortment_planning.md).

**Who needs a licence:** a Desk user for each person who plans, approves or follows the changes. A store reads its notice as an e-mail and needs none.

**The customer sets, in this order:**

1. Give the merchandisers *Range planner*, the person who approves *Range approver*, and the buyers *Range reader*. A person with a role profile loses a role ticked by hand at the next save: give it in a second role profile. One person may hold the first two and approve a change of their own. To have two people on every change, give nobody both: *Allow Self Approval* on the workflow looks at who made the record, and the page's changes are made by the app's user.
2. Put each store's e-mail address in **Email Address** on its Warehouse record. iVendNext hides that field; the app shows it. A store with none gets no e-mail; its notice still stands in Desk.
3. Make the store clusters.
4. Open **Range plan**, pick an item group and press **Start from what sold**. Correct it, press **Make this the range and send it for approval**, and have it approved. It writes down what the stores already sell, from today: it starts no level, stops none and tells no store. For a season still to come, give its first and last day beside the suggestion: the items are then ordinary lines of the change you are making, and their ordering starts and stops for those days.
5. Decide how the stores order. *Replenishment*, in *Retail AI Agents*, drafts each store's order every morning from its reorder levels; it uses the retailer's own AI provider's account. Without it, press **Draft the order** on a store's notice, or order as today.
6. For first orders: put a usual supplier on each item, its group or its brand, or *PO Builder* leaves it out of the orders. On an item that a warehouse sends to the stores, name that warehouse as its default warehouse: *Send to stores* ticks the stores that way too.
7. For open to buy: keep orders and receipts in iVendNext, with the date each order's goods are due, and close an order whose goods will not come. Put the items' buying prices on the site's buying price list, so that a first order is counted before it is ordered. Then make the budgets under **Make the budget**, or type them, or have an administrator who is also a *Range planner* import them into *Category budget* (only a *System Manager* may make a *Data Import*): a category, any day of the month, and the amount, with the company where the site has more than one. A month has one budget: a later one for the same month takes its place.
8. Whoever submits a transfer in the warehouse must be allowed to see the warehouse and the store. Somebody kept to the warehouse alone, by *User Permission*, cannot open it.

The app deletes the notices of a change 400 days after its approval, once it is finished, and an allocation's items 400 days after it was made.

What the app's role may do, and no more:

- on the record types the app adds, read and write (a *Share rule* it only reads); create changes, lines, range lines, notices, readings, size curves, allocations and their items, category budgets and trading weeks; delete lines, range lines, notices, readings, an allocation's items, category budgets and trading weeks (`permissions` in `manifest.json`);
- from `role_rights`, read Warehouse, POS Profile, Item Group, Item Attribute, Brand, Bin, Stock Ledger Entry, Purchase Order, Purchase Receipt, Purchase Invoice, POS Invoice, Sales Invoice, Item Price, Buying Settings, Stock Settings, System Settings, Retail AI Agents, User Permission and Company; read, report on and write Item, to write its reorder rows; read, create and delete Material Request and Stock Entry, never submit one; run *Reorder Levels by Store*; read and write *Item Variant Settings*.

That last right is for one thing. Many sites copy a style's reorder levels onto its sizes each time the style is saved, which would undo the level of each size. The report's own writer takes that copying off the first time it writes a size's level, and it can only do so for a user who may change that setting.

*User Permission* and *Company* are for the page: it reads which stores the person who opened it may see, and keeps to them. *POS Profile* is for the prices on the page, which are the ones a till of those stores charges.

*Stock Ledger Entry* says which stores ever received a size, and whether goods sent through another warehouse have arrived. *Item Attribute* gives the sizes their order, and *Brand* whether an item has a usual supplier. It deletes a request only when its change is canceled, and only a draft of its own that nobody added to.

*Purchase Receipt* says what a receipt brought: its number and day and, for each line, the item and the units accepted. *Stock Entry* is the draft transfer, and what became of it. Two fields are added to it: *Store allocation*, and *For store*, which goes on saying where the goods are for while they are on their way through another warehouse.

For open to buy it reads, of each open purchase order, the number, the state and the supplier's name and, for each line, the item, its item group, the date it is due, the quantities ordered and received and the net amount; what receipts, and suppliers' invoices that book goods in themselves, brought in, by item group and day (one paper at a time only when a person presses a figure); the buying price of an item with a first order (*Item Price*, on the list that *Buying Settings* names, or the item's last purchase price); and each company's currency. To make a budget it reads what the site adds up from its stock ledger (*Stock Ledger Entry*: the value that sales invoices and delivery notes took out, by item group and day, for thirteen months; what moved since the first of the month) and from its shelves (*Bin*: what each item group's stock is worth): no sale, no customer and no selling price. **Whoever holds one of the app's three roles sees these figures at cost.**

For the week, and for what an item is worth, it asks the site for sums of what was sold, from the tills' sales (*POS Invoice*) and from the invoices no till made (*Sales Invoice*): the net amount and the units, by item group and day for two years, by item group and store for the weeks on the screen, and by item for the category and the days on *Range plan*.

It reads no customer, no cashier, no payment and no sale's number. The sales of a first order's similar item come by item, day and price: where one was sold once that day, that sum is the one sale's. A store's units on *Range plan* come from the report, and what a budget is made from comes from the stock ledger. It submits nothing. Each store's figures, and each company's sales and stock by item group at cost, are kept in the retailer's own iVendNext (*Range reading*, 14 days), so the page opens at once. The service stores none of them: it holds some in memory while it works, and keeps the site's address and keys.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s94_assortment_planning/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s94_assortment_planning/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Make a cluster of two stores that sell an item, and press **Open the range plan** on it.
- Pick an item group, press **Start from what sold**, then **Make this the range and send it for approval**, and approve it with *Range approver*.
- Press a new item's cell, give the day and the item it is like, and press **Add to**. Press **Send for approval**, read what needs a look, write a word for the approver and press **Send for approval** in that window. Open the change under *Range change* and read *Line by line*.
- Press **Actions**, **Take back**. Open the line, name one color of the style, and save. On **Range plan**, press **Buy**, pick the cluster and type 6 in the line's box: the sizes come up beside it. Open **Sizes, packs and more** and type a share for one size. In the list beside the box choose **in all, shared**: the 6 a store become 18 in all. Type 60 instead, and the stores share it by what they sell; under **Sizes, shares and more**, type a least, a most or a part held back. Then press **Send for approval**: the line says how many of each size the stores get in all, and the store's notice says its own.
- Under **One store**, press **Its first order** on that item, change a size and press **Save for this store**.
- With *Range approver*, open the change and press **Actions**, **Approve**. Within five minutes each store has its notice, and *How far it is* says when the levels start.
- Submit a *Purchase Receipt* of that item at a warehouse. Open **Send to stores**, pick the warehouse and the receipt, and press **Split among the stores**. Type a most, type over one store's figure, and press **Send to the warehouse**: under *Stock Entry* there is a draft for each store.
- Put a buying price on that item's sizes. Open **Open to buy** and type a budget for its category in the month the change's goods are needed: *Planned* shows what the change buys. Submit a purchase order for the category, due that month, and press **Read again**: it is under *Still to come*, and *Open* is less by its net amount. Send another change with a first order: *Against the budget*, on the change, says whether it fits.
- Press **Make the budget**, type 5 and 8, and press **Fill**: each month reads last year's figure and five per cent more. Under a category, *Planned intake* is its planned sales and the stock to end with, less the stock at the start. In the row *Budget* press **Use** with its figure, then **Open to buy**: the budget is there. On a site with less than a year of sales, type the planned sales instead.
- Press **By week**: last week stands by category beside the same week last year. Press a category to see its stores, then **Back**, **Stores**, and a store to see its categories. Give the category planned sales under **Make the budget** for the months of that week: *Against the plan* says how far it is behind or ahead, and what is asked of each store. Pick the season above the second table: the sentence says where it ends.
- On **Range plan**, choose **Sold through, lowest first**: the items that sold the least of what there was stand on top. One of them may have only just arrived. Press a cell to read its sales value, margin and class.
- Take the similar item out with a second change, and have it approved. Once its day has come, run *Reorder Levels by Store* for that store with **Show** set to *All*: the line reads *Not ordered at this store since* that day, and **Use these levels** leaves it alone.

## What it does not do

- *Weeks of sales* on **Buy** are weeks at full price: the days on which most of an item went at 30% off or more are left out, and the page names them. It knows a price by what the tills took, not why: a week of a promotion that deep is left out too. The size curve and a store's part of a total still count every sale.
- The styles behind a store's category are read when somebody asks, for the weeks on the screen, and are not kept. Beside each size stands its stock now, not the stock it had that week.
- The day the rest of a delivery goes out sends nothing by itself. Early on that day the site mails the planners and the readers, if the delivery was sent by then (so not for a day picked on the day itself), and the page says so to whoever picks that warehouse. Once the last of a receipt is sent, its day goes.
- It works out no reorder quantity, and submits no request and no transfer.
- *Make the budget* works by category and month, for the chain, at cost: from last year, one percentage and what a person types. It is no forecast, it plans no markdowns, and it knows no store. It never changes a budget by itself. Last year is as it was: new stores and closed ones are the planner's to put into the percentage. *Open to buy* stops no order. It is at cost, before tax, without freight or duty added later and without services such as a delivery charge, and for the chain, not for one store. It counts what is in iVendNext: an order raised in another system counts once it is there. It is not the budget in the accounts: whether an order has been invoiced changes nothing, unless the invoice itself books the goods in.
- *By week* shares a month's plan among its weeks as last year's sales fell in them (evenly over its days in a first year), and moves each store's own last year as the plan moves the category, less what falls to stores that opened since: it is no target for a store. *At the pace of the last 4 weeks* is arithmetic and no forecast: each week to come sells what the same week sold last year, moved as those four weeks moved on theirs. Where there is no last year to go by, or it sold next to nothing in those four weeks, each week sells what the four did on average, and the sentence then says *At the rate of*. Which stores a category sold in is worked out when somebody asks, for one week or the last four, and is not kept.
- An item's sales value and margin in a cluster are its units there at the chain's average price and cost over the same days. One color of a style has none of its own. Clusters whose stores keep their books in different currencies have none.
- *Send to stores* follows what each store sold. It does not forecast what a store will sell. Each size is split on its own, so from a very small delivery a store may get sizes 7 and 11 alone: the page shows the sizes side by side, and the planner corrects them.
- A draft transfer holds no stock: until somebody submits it, a sale can take the goods. The app counts its own drafts, so it does not promise them twice.
- It splits at most 500 items at once, each size one, and only among stores of the warehouse's own company. It is for a planner who may see every store.
- It plans a style whole or one color of it, never one size.
- A size that sold out is corrected by how much of the time it was in stock: 40 sold in 78% of the time counts as 51.3, and none counts for more than three times what it sold. It takes that time to be like the rest. Where a style sells most in its first weeks, a size that sold out then gets too much, and the sooner it sold out, the more. A size with under five sold is not corrected, and none is when the sizes sold under ten each on average: those that were out are marked, and the planner types the share. A store that sold none of a size and has no reorder level for it counts as having had it: an edge size sent to a few stores only is corrected too little. Only the split by size is corrected. The figures beside an item (a week in a store, weeks of sales, a store's part of a total) stay what was sold, and so does the level a new size starts from, which is the report's: look at the levels of a size that sold out last time once its first weeks are over.
- A first order's total is shared by each store's sales, in the category or of the similar item. It takes no account of what a store has in stock (*Send to stores* does), and a line in packs is not shared. What the least and the most do not allow is said, and never bought without a word.
- It counts a cluster's options and stops nobody. A style planned whole counts as one, however many colors it has.
- A first order is the same for each store of a line, or shared by its rule. To give one store another quantity, type its sizes under **One store**: it then has a line of its own. **Undo** takes that off while the change is not sent; once it is approved, **Follow its cluster again**, there, does.
- A pack is ordered size by size, each its own line on the request. It does not order an item that stands for the whole pack.
- It buys for a warehouse only for the first orders of the stores it fills, and for what the planner adds. After that the change says if the warehouse has no reorder level of its own.
- The grid plans a style whole, and shows which of its colors are in range by a line of their own. **Plan it by color**, in the view **Buy**, turns a line for the whole style into one for each color.
- The view **Buy** shows the items of the item group and the cluster picked. An item added for one store only has its first order under **One store**. Its figures come from the sales the page last read, and are worked out again from the sales of the day when the change is sent.
- It refuses nothing at the till. An item outside a store's range can still be sold there.
- It hands no file to the browser: the plan is taken out as a spreadsheet from the list *Range line*.
- A size or a color made after a change was approved gets no level by itself. *Range plan* names it under *A new size of a ranged style*; press the cell, then **Start its new sizes**. For a color that has a line of its own, the button names the color. A new color starts from the color of its own style that sold most; a new size that sold nowhere has no level.
- The page shows at most 6,000 items and eight clusters at once: pick a smaller item group.

## Make it your own

The app's prefix is a setting (`RNG_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. To move a retailer's plan from one app to another, use `tools/deploy/copy_records.py`.

## Versions

### 0.14.0

- **A season that is over keeps its pace.** *Range plan*, **Buy** and a range change showed the report's own figure a day. From release 27.1.0 that figure says what will sell from the last day on, 0 for a size whose season is over by then, so last summer's boots read slower than they sold and a first order in weeks of sales came out too small. A week is now what sold on the dates she picked, by the days; where the store was without the size for a third of those days or more, by the days it had some, and never more than three times the first figure (`rng.pace`). Under five sold, or a week in stock, says too little for that. Where a clearance is left out of the week, the empty days after it are left out with it, once. **Read sales** on a cluster and a store's part of a shared total count every day alike (`rng.over_days`): a store that ran out weighs what it sold. *Send to stores* keeps the report's figure: a delivery goes by what will sell.
- **A new item that starts like one whose season is over** gets no starting level from release 27.1.0. The change now says why, and what to do: compare with days that end while it still sold.
- **What each tool is for.** *Planning* says in one sentence what each tool is for, and a sentence and the line beside it are also there in Spanish, French and Arabic (from release 27.1.0; a release before it takes the package and shows neither).
- *Range changes to approve: 1* where it read *1 range changes to approve*.
- Nothing new to agree to. The page's kept readings are read again within a day, or at once with **Read again**.

### 0.13.1

The service alone; the manifest stays at 0.13.0. **Fill** says *Weeks that run past ⟨month⟩ count last year's sales* only of a category that has planned sales, or that sold something last year and has nothing planned under it. The weeks go to every category shown, and two empty item groups made the page name the first month in place of the last. The line about a category that sold nothing asks for planned sales *of any you will sell*, not of each.

### 0.13.0

An order that goes out as the planner meant it, and what its approver reads first. From four walks by people who had not seen the app before:

- **The next color of a style is shared as the last one:** the part held back, *Share by* and the rest go with its first total, and the page says so. Forgotten on the second color, the quarter she keeps would have gone out with the first delivery. Where two colors differ, the window of one asks: *Share Sand as this color is*.
- **A style planned color by color is not added whole beside its colors without a word.** *Add to* leaves it as it is and says so; its cell offers **Change its colors' days**, and says what adding the whole style too would do; a pasted sheet leaves its colors alone. One whose colors another change brings no longer reads *Not in range*.
- **What needs a look is read before *Send for approval*,** with the budget and the first orders, and nothing is saved by looking. A word for the approver goes with it and stands on the change, under *Reason*. Sent from the form in Desk, it is read after, as before.
- **The form of a range change opens on what it does and costs:** *In short*, *Against the budget*, *First orders*, then *Needs a look*. The days and ticks stand under them. Its name and its reason are typed in *Draft* only.
- **In the plan, not bought:** the items a warehouse was never told to buy are one sentence: for how many stores, and who planned them. It was a paragraph a cluster, which read as advice about a reorder level.
- **How far it is** reads *Under way: 10 requests drafted* from the first draft on, not *Not yet*. It says requests, not lines and levels.
- **A request submitted, ordered or received is read by the next pass,** within five minutes, on the change and on a delivery. It was read once a day, so the change went on telling the buyer to submit what she had submitted. The level of goods that arrived starts by the pass after. A request somebody deleted, or an order somebody closed, is found by the day's own look.
- **A request's name begins with its store:** *Charlotte: submit by 22 Feb 2027, Women's sandals*.
- **The warehouse's list:** *Send to stores* copies a line for each store, item, color and size.
- *In short* counts a style in two colors as one item, as its stores' notices do.
- **Sales are read also once iVendNext has moved *Reorder Levels by Store* to the background,** as it does after one run of over 15 seconds, anybody's. Until now every send then failed.
- No new right, record type or service. Two new calls of the pages: `check`, and `out_picks` for the warehouse's list.

### 0.12.3

From three walks on the hosted service, a planner, an approver and a buyer, where a save takes some ten seconds:

- **A number typed on *Buy* stays that number.** 240 typed for a cluster and then called *in all, shared* came back as 240 a store, 1,440 pairs in six stores, because the choice was made while the 240 was still being saved. What she typed or picked now stands on the screen until the answer to the last of it is there, and what she picks next is read with it: 240 *in all*. A number that is saved by then is turned into the other way as before, 6 a store in 22 stores into 132 in all, and that now stands under its box.
- **It stays whatever else happens meanwhile:** another line's figures arrive, the page is read again, another item group is picked (this stopped every later save, and the send). *Send for approval* does not send a change when a number still being saved at the press is refused, and says so.
- While its figures are being worked out, a style's box takes no number: it may be made in several colors, and then the number is typed on them. One typed for a whole style all the same is said not to be used.
- ***Send to stores* promises no mail for today.** The site sends the mail about goods held back once a night, so a day picked on the day itself never got one. The page now says so.
- **A delivery is named after its supplier, its day and its part** (*Part 2: Northgate Shoe Works, 27 Dec 2026 (MAT-PRE-2026-00001)*). Two parts of one receipt had one name, and the buyer could not tell which was on the trucks. How far it is says when it was read.

### 0.12.2

- **A press stops before Desk does.** Desk waits ten seconds. On a site that answers slowly, *Send for approval* on the form could take 14: Desk said that nothing had answered, while the change went to its approver. What is not read in the first half of the press, or not written near its end, is now left to the next pass, and the answer says so.
- **Start the levels now** in many stores starts those it can in one press, and says how many are left.
- **A similar item chosen after *Plan it by color*** reaches the colors that have none. It stayed on the style, so the colors started no reorder level.
- The pages name *Planning*, where a planner finds them, and a window that says what was sent opens at its top.

### 0.12.1

- **A level the site keeps as it was set is an ordered item's.** From release 27.1.0 *Reorder Levels by Store* leaves a level alone that was set for a season, or that starts again, until its day (`kept_until`), and gives what its sales call for under the names it uses for an item no longer ordered. The app read such an item as not ordered: *Range plan* counted no store for it, and a change with that item in it wrote a level from its recent sales over the season's. It now keeps the level, and says that the store orders the item already.
- **A size ordered by its style's level stands on it.** Where the level sits on the style, a change with a style the store orders already ended *Not started* for its sizes, or gave them a level of their own. It now ends *Already ordered*, and nothing is written.
- **What of sales and suppliers' invoices is read is said whole,** in `description` in the manifest and under *What it reads and writes*. Nothing more is read, and no right changed.

### 0.12.0

What the planner of 0.11.0 still kept in a spreadsheet of her own:

- **On *Buy*,** the whole change stands beside what is open to buy for its months, in the words the change will say once it is sent. A first order may be typed as **weeks of sales**: weeks at full price, with the days of a clearance left out and named. **Copy the order** takes every first order of the change to a spreadsheet, a size a column, and what is to be bought, by supplier, with the part held back.
- **Send to stores** says before sending which stores get nothing, and why; which items the stores range that the warehouse has none of, and which sizes; and keeps the day the rest goes out, on the delivery and in its list; on that day planners and readers get a mail, and the page says so at its top. What is not carried out yet stands on the page. A receipt is listed with its supplier.
- **Open to buy** is one table to hand over: categories down, months across, added up, and under it what is open (**Copy this table**). Beside a total stands what can still be bought: with what is planned taken off, and not what another category is over. A press on a late order shows which goods it owes. In **Make the budget**, a month nobody has planned yet counts as last year's *moved as the last planned month is*, and the sheet says by how much; until now it counted as last year's bare figure, so the last months of a season planned upwards asked for a little too little.
- **Last week** goes on from a store's category to the styles behind it, the one that lost most first, with the sizes there are none left of.
- **ABC classes** starts with what nobody has read, a line for each department or category, and its title says where that is done. Reading the top item group on *Range plan* gives every department its own classes. It has what the whole chain sold of each item.
- No new right. It reads three things more with the rights it has: at what price an item was sold, by day; the supplier's name on a receipt; and which supplier an item usually has. One mail more, to planners and readers: the day the rest of a delivery is to go out.

### 0.11.0

A merchandise planner walked a week of her work through 0.10.0, cold, on a chain of 14 stores. What stopped her or told her something wrong is mended:

- **A season has a first and a last day, given once:** beside **Start from what sold**, in **Add to** for many rows, and in a pasted sheet (*Last day*). Before, the last day stood only in the box of a single cell, and *Make this the range* sent the plan without saying so. A sheet may name an item by its name and a store without its company's letters, and a date is read as the site writes dates.
- **Where a season ends no longer carries Christmas into February.** Each week to come sells what it sold last year, moved as the last four weeks moved on theirs.
- **What a buy costs has the part held back in it:** *To buy in all: 550 units, 22,850 USD at cost.* Two colors of one style are counted together in *About 6 weeks of sales*.
- **What an approver reads first is what will not arrive,** and a small thing that many lines share is said once. A warehouse is no longer told to buy what this very change buys for it.
- **Last week has a row of its own in the menu,** the department furthest behind stands first, the stores have a total, and the table is copied with a figure a cell.
- **Send to stores** shares each item by its own category, where a truck brings several. One box sends a part of the whole delivery, and a store can be left out of all of it at once.
- **An order is late the day after it was due,** not when its month is over: on the 26th an order due on the 15th stood under *Still to come*. *What to do about them today* says how many draft requests a buyer has yet to submit and by when, and names the first of them, and *Send to stores* says what became of the last deliveries as it opens.
- **A quantity a store turned into a total says so:** 96 typed first and *in all, shared* chosen after became 576 without a word. A store's box opens on the season the change is for, and a store's notice no longer lists what joins for a season under *Leaves your range*.
- **Make the budget** fills each category of a department in one press. A store's notice shows color and size in its list, the sizes in their own order. *Stock turn* has two decimals, and says which department a category is part of.
- *Range change* lists the day each was approved. New comparison dates say that first orders are worked out again.
- One more page, so one more secret at the install (`week`). No new right.

### 0.10.0

- **A size that sold out no longer reads as a poor seller.** The size curve divides what a size sold by how much of the time it was in stock, and says so beside the size: *In stock 78% of the time, so 40 sold counts as 51.3.* A size that came later than the others is counted the same way. A store counts by what it sold of the style. The change tells the approver which sizes were corrected.
- **Too little to go by is marked, and not corrected:** one pair sold on the only day a size was there does not make it the largest size. A share a person typed still wins.
- *In stock on none of these days* is told apart from *sold none*, where the size has a reorder level in each store it came to.
- It reads one figure more of the report *Reorder Levels by Store*, the days in stock. A site whose report does not say them works as 0.9.0 did. No new right. A size curve kept by an earlier version is corrected the next time it is read.

### 0.9.0

- **By week:** a third view of *Open to buy*. Last week, or the last four, by category and by store, beside the same weeks last year in the same stores and beside the plan. A press on a category lists its stores, and a press on a store lists its categories. One category week by week in units and money, with where its season ends at the rate of the last four weeks. A week starts on the site's own *First Day of the Week*.
- **Trading week,** a new record the app keeps each night, and two reports: *Stock turn by category* and *ABC classes*.
- **On the range:** each item's sales value, margin and class, how much of it sold through and its stock at cost, in the grid and on *Range line*. The grid filters by class and sorts by sell-through.
- **On *Buy*** and on the change, a first order says what it costs beside its list price.
- Rights more for the app's user: read *POS Invoice* and *Sales Invoice*, for sums the site adds up.

### 0.8.0

- **Make the budget:** a second view of *Open to buy*. Planned sales are filled from the same months last year, at cost, and one percentage, or typed, or pasted; with the weeks of stock to end a month with, the planned intake follows, and one press uses it as the budget. A chain in its first year types its planned sales, and the page says from which month last year answers.
- **The first budget** stays beside the one a buyer works with.
- A *Category budget* may now hold a plan with no budget yet, and says so. Nothing else in 0.7.0's figures changed.
- No new right. The service now also reads what each item group's sales took out of stock, by day, and what its stock is worth.

### 0.7.0

- **Open to buy:** a budget for each category and month, typed, pasted or imported, and beside it what has arrived, what is still to come, what is late, what is open and what is planned. A new record, *Category budget*, and a page for those who type budgets and one for those who read.
- A change with first orders says what it buys against each budget it touches, before it is approved. It is told, never refused.
- Rights more for the app's user: read *Purchase Invoice*, *Item Price* and *Buying Settings*. This version reads cost, which none before it did.

### 0.6.0

- **Send to stores:** a delivery, or what a warehouse holds, split among the stores that range each item, by what each sells and what it has or has coming, with a least, a most and a part held back; a draft transfer for each store; and what became of each. Two new records, *Store allocation* and *Store allocation item*, with a workflow of their own.
- Rights more for the app's user: read *Purchase Receipt*; read, create and delete *Stock Entry*. Two fields on *Stock Entry*: *Store allocation* and *For store*.

### 0.5.0

- **By share:** a total for the cluster, shared among its stores by what each sells, with a least, a most and a part held back at the warehouse. The new record *Share rule* keeps those figures.
- *Most options* on a cluster: the page and the approver see how many options its range holds against that number.
- The grid and the view **Buy** filter by any color, size or other attribute.
- No right more on the retailer's own records.

### 0.4.0

- The view **Buy** on *Range plan*: a first order typed in the row, with its split by size, the weeks of sales it comes to and what needs a look; a share typed, another size curve or a whole category's; **Plan it by color**.
- **In packs:** the pack is built from the size curve, or typed as the supplier makes it. Every store then gets whole packs.
- One store's sizes, typed under **One store**; and **Follow its cluster again**, which takes a store's own line away.
- A new size of a color that has a line of its own is named on the page.
- No right more.

### 0.3.0

- One color of a style can be planned by itself.
- **First order:** how many of a new item each store gets, split by size and drafted as requests; what a warehouse must buy to send them; and what became of each request. The item's reorder level waits for those goods.
- The new record *Size curve*, with **Read the sizes**, and the button **Start the levels now**.
- Rights more for the app's user: read *Item Attribute*, *Brand* and *Stock Ledger Entry*; delete *Material Request*. A field on *Material Request*, *Range change*.

### 0.2.0

- The page *Range plan*: a category in a grid, *What needs a look*, one store's range, the first plan from what the stores sold, and rows pasted from a spreadsheet. A size or a color made after a change was approved is named there.
- Three rights more for the app's user: read *POS Profile*, *User Permission* and *Company*.

### 0.1.0

- First version in the kit: store clusters, range changes with one approval, and the hand-over to reorder levels.
