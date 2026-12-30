# S70: Promotion funding (`pp_spf`)

This app checks a promotion before it starts, and works out supplier-funded promotions: who pays, the claim, and the results. In a grocery chain, suppliers pay for a large share of promotions. A supplier funds so much a unit sold, a share of the discount, or a fixed sum, often up to a cap. After each promotion, the retailer claims that money from the supplier. With this app, the funding is a record, **Promotion review**, beside the promotion the retailer already made in iVendNext Desk. Before the promotion's first day, one press says what the offer will do: what it leaves after cost, which items would sell below cost, the units it takes to earn the same, and which stores are short of stock. From its first day, the same press works out the promotion's results, in total and by store, beside the days before and the same days last year, with the number of customers who used it. Once the promotion has ended, the press also works out the **Supplier claim** that the buyer sends: by store and item, from what each sale gave on the promotion, with units returned taken off and the cap applied. The buyer's button, **Check and send**, works the claim out once more, so a claim never leaves on figures that the sales no longer give. A promotion of the retailer's own, which no supplier pays for, gets the same results with *The supplier pays* set to *Nothing (our own promotion)*, and never a claim. A **Coupon result** does the same for a coupon: how many sales used it in the days you choose, what they sold, what the coupon took off, by store, and what became of the coupons that the tills gave out.

![A promotion funding's results after Work out, on a demo site: 9 units sold, 8 of them on the promotion, 82.00 before tax, 8.00 discount given, funding 4.00, net cost 4.00, cost and margin with funding, and Lift in units reading No sales before for a new item](screenshots/01_results.png)

**Industries:** Grocery

**When to use it:** a retailer wants to see an offer's margin and stock before it reaches the tills; or it runs promotions that its suppliers pay for, and wants each claim worked out from the sales rather than from a spreadsheet, kept as the statement the supplier accepted.

## Start from it

```bash
ivn new acme_funding --from s70
```

## What to change

What a partner usually changes:

- **How a supplier pays:** `spf.claim_of` (per unit sold, a share of the discount, or a fixed sum, with a cap on the whole claim; or nothing, `spf.OWN`, for the retailer's own promotion). Tiered rates, a minimum before funding starts, or a claim per month of a long promotion are a partner's version.
- **What counts as sold on the promotion:** the units and discount the till recorded on each sale for the promotion (the promotion's rows on the sale), on the lines that sold at the promotion's price (`spf.priced_by_the_promotion`), each order once (`spf.order_changes`, `spf.cancelled_orders`), with returns taken off by the part of the line returned (`spf.returned`).
- **The results:** `spf.results_of` (units, units on the promotion, sales before tax, discount, funding, net cost, margin with funding, lift against as many days before, in words by `spf.lift_words`, the last like promotion as the forecast).
- **After the offer:** `result.py`: each store's figures (`result_of`), the same weekdays last year in words (`days_words`), and which sales the site is not to count (`not_counted`).
- **The check before the first day:** `offer.py`: the price of one full deal (`deal_price`), the days it is measured on (`last_year`, `lately`), what counts as below cost (`below`) and as short of stock (`check_of`).
- **The clash list:** `spf.clashes_of` (another active promotion on a funded item, at a shared store, on a shared day).
- **Who sends and accepts the claim:** the *Check and send* button's `roles`, and the workflow in `manifest.json` (Purchase Manager presses **Agree** and reopens; only the app's service takes the step to *Sent*, right after its check). The retailer can change both in Desk, because the button and the workflow are records on their site. Leave the step to *Sent* with the app's role: a person who holds it sends unchecked figures.
- **The steps:** a check before a claim is sent, or a state after it: the retailer's administrator adds either in the workflow's form ([the clicks](../../recipes/supplier_funding.md#when-the-retailer-changes-the-steps)).
- **What counts as a coupon's use:** `coupons.sales_of` (each sale once, an order on the day it was first placed) and `coupons.taken_off` (line by line on a changed order, and less the part on goods that came back).
- **The statement:** the print *PP SPF Supplier claim* in `manifest.json`.
- **The names:** the record types in `manifest.json`; `SPF_PREFIX` names them for the service.

More: the [recipe](../../recipes/supplier_funding.md).

**Who needs a licence:** a Desk user for buyers and marketing. Suppliers: none, they get the statement outside iVendNext.

**The customer sets, in this order:**

1. If the app is already on the site at an earlier version, **Update** on its card under *Your apps* in the App library. From a version before 0.5.0, the update asks you to agree to one new service, the one behind **Check and send**. From any version before 0.7.0 it also asks you to agree to the service behind a coupon result's *Work out*, and to the app reading your coupons and the Coupon Ledger. From any version before 0.8.0 it asks you to agree to the app reading item prices. *Work out* and its service stay on, and the fundings and claims are kept. If the retailer's administrator changed the claim's workflow, open it after the update. On either release, a buyers' role of the retailer's own goes on the *Check and send* button too (its **Retail Desk Action**), which comes with *Purchase Manager* alone. On release 26.12.0 an update from before 0.5.0 writes the workflow as the app ships it: put that role back on **Agree**, **Reopen** and the states *Sent* and *Agreed*, but leave the step to *Sent* with the app. An update from 0.5.0 leaves the workflow alone. From 27.1.0 every update keeps their workflow, so one from before 0.5.0 keeps its unchecked step to *Sent*: give that step the role *PP SPF Integration* and the condition `doc.checked_move == "Send" and (doc.modified_by or "").lower().endswith(("@integration.example", "@integration.invalid"))`.
2. The role **Promotions** (`PP SPF Promotions`) for the promotions team (the install makes it with no user, and gives it the look-ups it needs: promotions, suppliers, items and coupons). Buyers keep the *Purchase Manager* role they have. Both open the app by typing *Promotion review* in Desk's search bar.
3. On each promotion a supplier pays for, a **Promotion review**: the promotion (with its start and end dates), how the supplier pays and the rate, then the supplier, the cap if there is one, and the items the supplier funds (empty: every item on the promotion). Set **Status** to *Agreed* once the supplier has accepted the terms. On a promotion of your own that you want the results of, a Promotion review with *The supplier pays* set to *Nothing (our own promotion)*: no supplier, status or cap.

   ![The supplier pays set to Nothing (our own promotion), with its help text](screenshots/03_own_promotion.png)
4. Before the promotion's first day, press **Work out** on its *Promotion review*: **Before the first day** says what to look at. Change the promotion or drop it, and press again. The list *Offer checks* puts next week's offers side by side.

   ![An offer checked before its first day, on a demo site: 1 of 3 items below cost, 56.02 of margin in the offer beside 214.12 now, 333 units needed from 87, one store short of stock, and the days compared](screenshots/07_offer_check.png)
5. Press **Work out** whenever you want the results. After the promotion's last day, press it again: it makes the claim in *Draft*. The buyer opens it (under *Connections* on the funding, or the *Supplier claims* list) and presses **Check and send**. The app works the claim out again. If its amount is still right, the claim is *Sent*: print it and give it to the supplier (the app sends nothing outside iVendNext). If goods came back, an order was cancelled or the terms changed since, the claim stays in *Draft* with the new figures and the message says both amounts: look it over and press **Check and send** again. The buyer presses **Agree** (under *Actions*) once the supplier accepts it. When the accounts team books the supplier's credit note, the buyer types its number on the claim.

   ![A Supplier claim: 25.00 a unit on 7 units, one returned unit taken off, 150.00 with the cap applied, and the credit note number](screenshots/04_claim.png)
   After an offer, **By store** says where it worked, and *Customers who used it* how many people it reached.

   ![The same result by store: units, the days before, last year, sales, discount, margin, the sales that used it and the people on them, at two stores](screenshots/09_by_store.png)
6. After a coupon's campaign, a **Coupon result**: the coupon, **From** and **To**. Save it and press **Work out**. For other days, or another coupon, add another result: the list keeps each beside the last.

   ![A coupon result on a demo site after Work out: used on 4 sales, 126.50 before tax, 8.50 taken off; 7 given out, 4 of them used (57%), 1 taken back, 2 still out](screenshots/06_coupon_result.png)

What the app's role may do, and no more:

- on the record types the app adds, read and write the fundings and the coupon results, and read, write and create the claims (`permissions` in `manifest.json`);
- from `role_rights`, read the promotions, items, item prices, stock balances (quantities and the valuation rate), stores, companies and System Settings (the site's time zone), read the submitted POS Invoices and Sales Invoices (and report on them), read the coupons and the Coupon Ledger, and look up suppliers.

It reads the sales as totals by store and item (and, for invoices, by sales order), and the returns and the changed and cancelled orders line by line. For a coupon result it reads the sales that used the coupon one by one, each with its total. Of the item prices it asks for those that are for everyone, never one made for a customer, a supplier or a lot. **It counts customers and never reads who they are:** the site answers how many different customers are on the sales that used a promotion, by store and in total, and no name, number or e-mail of one reaches the service. The one account it reads by name is a store's walk-in account (*Cash Customer* on the Warehouse), which is a setting and nobody's: it leaves that out of the count. It posts nothing.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s70_supplier_funding/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s70_supplier_funding/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- In Desk, make a promotion on two items at two stores, with start and end dates that include today.
- Make a *Promotion review* on it: a supplier, *Per unit sold* at 1.50, a cap; set *Status* to *Agreed*.
- Make a third promotion that starts next week, 20% off an item that costs you more than that leaves, and a funding on it. Press **Work out**: the item is named below cost, with the units that sold in the same days last year (or lately) and the stores that hold less.
- Ring a few sales of those items at the till, and return one.
- Press **Work out**: the units, sales, discount and funding so far, and any other promotion on those items.
- On another item's promotion, ring two sales to the same customer, one at each store, and one with no customer, and press **Work out** on its funding: *By store* has a line for each store, *Customers who used it* is 1, and *Sales with no customer named* is 1.
- Close the till day. The day after the promotion's last day, press again: the claim, by store and item, the returned unit taken off, the cap applied.
- Take an order for two of an item on the promotion at the till, and hand it over: the units and the discount go up once.
- Return one more unit, then press **Check and send** on the claim: it stays in *Draft* and says what it was and what it is now. Press again: it is *Sent*.
- On a second promotion of your own, make a funding with *The supplier pays* set to *Nothing (our own promotion)* and press **Work out**: its results and clashes, the net cost equal to the discount given, and no claim, before or after its last day.
- Make a coupon with *Is Serial Managed* and a promotion that gives it out. Earn two at the till, use one on a sale with several items, and return the goods that earned the other.
- Make a *Coupon result* on it for today and press **Work out**: one sale used it, however many items it touched; given out 2, used of those given out 1 (50%), taken back 1.

## How the figures are made

- **What the promotion gave** is the till's record of it on each sale: one row for each line the promotion touched, with the units and the discount (*Transaction Promotion Bonus Buys Detail*, the sale's *Promotions*), on the submitted POS Invoices. Its units are those of the deal, the bought and the discounted ones: on a *buy one, get one* a line of three has two. The app reads each row beside the line it names, and the record API groups alike pairs and counts them, so a promotion at every store of a chain is a read or two. A return copies its sale's rows, so the app leaves returns out of that sum and takes them back line by line.
- **A line counts only at the promotion's own price.** Where a cashier's markdown or the staff rate took the line lower, the promotion gave nothing on it, so no supplier pays for it. It is still in the units sold and the sales. This is the till's own rule, the one its *Supplier Promotion Claims* report follows.
- **An order counts once, when it is placed,** also before it is handed over. The till books an order, then a delivery, then the delivery's invoice: one sale. A changed order is booked again: it counts as it was last changed, and the order it replaced does not count. A cancelled order drops out. An order placed before the promotion and handed over in it is a sale of the days before.
- **A return** of a sale on the promotion takes back the part of each line it returned: of a line of four units, one returned takes back a quarter of what the promotion gave on it.
- **The claim:** per unit sold, the units less those returned times the amount; a share of the discount, the discount less what returns took back times the share; a fixed sum, the sum. The cap applies to the whole claim; each line keeps what it would have been.
- **The results** are the funded items' sales at the promotion's stores in its dates, with or without the promotion, and with returns taken off: units, sales before tax and the number of sales. **Goods the promotion leaves out** (its exclusion list, items and item groups) are not in them, nor in the days before, last year, *By store* or the clashes: they sold at their full price beside it. **Units on the promotion** are the units the promotion priced. They count sales at the till and on Sales Invoices the till did not make, for example an online order's; the app does not count the till's sales twice. The **cost** of a unit is its store's valuation rate when someone presses *Work out*, else the item's valuation rate, times its stock units: a box of six sold as one unit costs six pieces. With no cost for a unit sold, the app leaves the margin blank. **Lift** is the units against as many days just before the promotion. The **forecast** is the last like promotion's units and funding, when the funding names one.
- **An item left out, taken off the promotion or moved out of its item group after some had sold on the offer** is out of those figures for all of the offer's days: the promotion does not say since when it is left out, and a part of its days laid beside all of the days before would compare nothing. What the till gave on it was given, so it stays in **the claim**, *Units on the promotion*, the discount, the funding, the net cost, and the sales and customers that used it; the summary says how many units, for example *15 units sold (18 on the promotion, 3 of them goods it now leaves out)*. The margin takes what the supplier pays on the other goods alone. Where a funding's items are all left out now, its results count them, because there is nothing else to show.
- **To settle before the claim goes.** Two things are said in the answer and on the claim, and are in no amount. **Came back without their sale:** units of the claim's items that the tills took back at its stores in the promotion's days with *Return items without the sale*. Such a return names no sale, so nobody can say what they sold at. **Billed twice?** another funding of the same promotion on the same items, whose supplier agreed, or the promotion's own *Funded By Supplier* with a share, which the till's report *Supplier Promotion Claims* bills. Two suppliers may well share one item, so it is a warning and refuses nothing. The supplier's statement prints neither.
- **The same days last year** are the same weekdays 52 weeks before, as many as the promotion has run, at the same stores, by the same rules. While it runs, today is one of those days and is not over, so the change reads low until it is, and *Last year's days* says so. A season sells more by itself: garden furniture in May always beats April, and last May says what the offer did. *Last year's days* names the days. It says how many stores and items sold now and not then, because a store opened since makes the whole look better than it is, and how many stores sold then and not now, and it names another promotion that some of last year's units sold on. A promotion that has run for over a year already ran on last year's days: *Against last year* then reads *On offer then too*, because it would be compared with itself.
- **By store** lists the stores that did worst against last year first, then those with nothing to compare. It adds up the same lines as the totals, so the stores' units, sales and discount come to them, and so do their margins on a promotion that no supplier funds. A store's margin is before what a supplier pays: a cap or a fixed sum belongs to no one store. Where a unit sold at a store has no cost, that store's margin reads 0, and the summary says at how many stores.
- **Who used it.** *Sales that used it* are the till's sales that carry the promotion, each once: an order once, as it was last changed, and a cancelled one not at all. Where a markdown, the staff rate or a coupon then changed the price, the sale is in this count and its units are not in *Units on the promotion*. *Customers who used it* are the different customers on them. A customer who used it at two stores is one in the total and one at each store, so the stores can add up to more. A sale with no customer chosen is on the store's walk-in account: it counts as a sale, and *Sales with no customer named* says how many there were. A sale stays counted when all of it came back.
- **A coupon result** counts the **sales** that carry the coupon in the days, never the marks in the Coupon Ledger: a return writes the same mark when it takes a coupon back, and a cancelled sale leaves its mark there, so the marks are more than the uses. A sale with the coupon on three lines used it once. An order counts once, on the day it was first placed, so a campaign's weeks add up; its hand-over does not count again, and a cancelled order drops out. **Sales with the coupon** are those sales' totals before tax, less what came back on them. **What it took off** is the till's own record on each line (with tax, where the prices include it, so it is not a share of the sales beside it), less the part on goods that came back. When an order is changed, release 26.12.0 copies that record as it was, so the app works it out again for the units the order has now. From 27.1.0 the till writes it again on the lines the coupon is on now, a size swapped for another included, and the app takes it where it says what the line itself books. **An order the coupon is no longer on is no use of it:** the customer pays its goods in full. Before 27.1.0, changing an article for any other takes the coupon off, another size it names too. **Used of those given out** is the share of the coupons given out in those days that were used on any day since, by their serial numbers. The fields that only a coupon given out by the tills can fill say *Not counted* on any other, and on one with too many to follow.
- **The check before the first day** is written until the day before it, and then stays as it was, beside the results. It books nothing, and no figure of it goes into a claim.
  - **Units** are what the offer's items sold at its stores on the same weekdays 52 weeks before (an offer from Friday to Thursday is laid beside a Friday to Thursday), each order once, returns taken off, in stock units (a box of six is six). A new item, and a store opened since, have no sales then: for those it takes as many days up to yesterday, and *Days compared with* says so. So it does for all of them in a chain's first year. It names any other promotion that some of last year's units sold on.
  - **The price now** is the store's price list on the offer's first day, as the till picks it: the price for everyone, in the unit and for the quantity of one full deal, so a price by the pack of six counts on an offer of six (where a price for one and a price by the pack start on the same day, the pack's).
  - **The price in the offer** is one full deal of the item, shared over its units: *buy one, get one 20% off* at 100.00 is 180.00 for two, so 90.00. Every unit is counted as sold in a full deal, though some customers will buy one alone: for a multi-buy the margin is the lowest it can be. It is as the till prices each kind of offer (measured, 26 kinds): where an item is on both sides of the offer, the units it takes to buy are at the list price; a fixed price is shared over the items it buys by their prices. An item whose price depends on what else a customer picks says so and has no margin. So do goods sold by weight: the till takes an offer off whole units only, so at 20% off 0.45 kg pays the full price and 1.45 kg pays it for the 0.45.
  - **Before tax** is by the rate that the item's own sales show, on sales with no discount on the whole sale; the app reads no tax set-up. An item that has not sold takes the others' rate when they all have one.
  - **Margin** is that less the store's valuation rate, else the item's. *Margin in the offer* has the supplier's money in it, up to its cap. **Units needed** is how many units, in the same mix, earn in the offer what those units earn without it.
  - **Short:** a store with less on hand and on order than those days sold. Stock is today's: what sells between now and the first day is not taken off, so check again nearer the day. What a depot holds, or a transfer has on the way, is not the store's yet. Orders count without their dates, so look at when they arrive.
  - **An offer with hours,** 17:00 to 19:00 say, is measured on the whole days' units.
  - A coupon or a gift card that the offer gives out has a cost that is not in the margin: *What to look at* says so.
- **A clash** is another active promotion on a funded item (by item or by its item group), at one of this promotion's stores (no stores means every store), on a day they share.
- **The day** is the site's day, in its time zone from System Settings. The app does not write an unchanged result again.

## When something is down

- A press that cannot finish its reads in the time Desk waits writes nothing and says so: press again.
- The app words each refusal (the app's user, its role) with what to check.
- A press never changes a claim sent to the supplier: the buyer reopens it first. The app does not take a return made after the claim was sent off the claim; *Work out* on the funding says what the sales give now.
- **A claim that waits in a step the retailer added** changes only in *Draft*. **Work out** and **Check and send** name the state, the two amounts and the way back.
- **Check and send** writes twice: the checked figures with a hidden mark (`checked_move`), then the step to *Sent*, which only the mark and the app's own user open. A press cut off between the two leaves the claim in *Draft*: press again.

## What it does not do

- It books no credit note: the retailer's accounts do, and the claim keeps the credit note's number.
- A credit note made in Desk against a till day's combined Sales Invoice names no till line: it is not taken off the claim, nor counted under *Came back without their sale*.
- It claims only what the till recorded: an online order's promotion is in the results, not in the claim, nor in *Sales that used it* and *Customers who used it*.
- It never lists the customers who used an offer. For a list, the retailer uses a segment in iVendNext.
- A return that the till books to a warehouse for damaged goods comes off that warehouse, not off the store that sold it. On a promotion with no list of stores that warehouse has a line of its own under *By store*; on one with a list, *Units sold* keeps the unit.
- An order that takes on the promotion's goods only when it is changed after the last day is in the units and not in *Sales that used it*. On a buy-one-get-another deal, the app does not see a return of the bought item that takes back the free item's discount, so the claim keeps that discount.
- On a line with a coupon on top of the promotion, the app claims nothing: what the promotion took off is not told apart from the coupon. The same holds for a line the till merged from two promoted lines when a held basket was called back. Such a claim is too low, never too high: settle those lines with the supplier outside the app, because nobody can type a line on a claim.
- The app does not add up a promotion whose stores keep two currencies: give each currency's stores a separate promotion. A coupon result shows such stores' amounts by store, each in its own currency, with no total.
- A coupon result has no lift and no margin, and no figure of it goes into a claim. A sale with two coupons is in both coupons' results, so two results are not added together.
- A coupon result holds 10,000 sales at most: past that it asks for fewer days. It follows 20,000 coupons at most: with more given out in the days, or more used since, the sales and amounts are there and the share says *Not counted*. Once it is worked out, its coupon and days stay as they are, because its figures are theirs.
- An order whose goods with the coupon were handed over, and whose rest was then changed on the older screen in Desk, is not in a coupon result.
- Sales rung on iVendNext's older sale screen in Desk keep a coupon's cut for one piece, so *What it took off* reads low for them. An order taken there keeps no coupon row, so it is not in the result.
- The check says what the offer does to the units that sold before. It does not forecast how many more will sell, or what the offer takes from other goods.
- It does not change a promotion or a price, and adds nothing to the till.
- One calendar of promotions, campaigns and store events is iVendFramework's **Calendar View** on the promotion, set up in Desk: no app part.

## Versions

### 0.12.0

- **A first offer check asks for no supplier.** **The supplier pays** began at *Per unit sold*, so a new record asked at once for a supplier and an amount, also for the retailer's own offer. It now begins empty and is the first thing the save asks; the supplier, **Status** and **Cap** show once it is chosen. *Nothing (our own promotion)* is never chosen by itself: a claim would be forgotten without a word. Records already made keep what they have.
- **The record is called *Promotion review*,** because it holds a check, a result and a claim alike: the button reads **Add Promotion review**. The app is still *Promotion funding*. The record type keeps its code name, so nothing that reads it changes.
- **What each tool is for.** *Planning* says in one sentence what each tool is for, and a sentence and the line beside it are also there in Spanish, French and Arabic (from release 27.1.0; a release before it takes the package and shows neither).
- The manifest alone: nothing new to agree to, and the service is unchanged.

### 0.11.1

- **The supplier claim names the company on a new site.** On a site made new on release 26.12.0, the default letter head prints the record's company and its type's name. This record holds no company, so the head read *None* and *PP SPF Claim*. It now reads the company, and no code (nothing, where the reader sees more than one company: there, choose a letter head that names yours when you print). A letter head of the retailer's own prints as they made it, less that name. In a copy, take the first line of the print format: [A print under the letter head](../../recipes/manifest.md#a-print-under-the-letter-head).
- The print format alone: nothing new to agree to.

### 0.11.0

- **An item that has left the promotion stays in its claim.** The claim counted the items that are on the promotion when someone presses *Work out*. A scarf taken off it because it sold out, or moved to the item group *Clearance*, dropped out of a claim not yet sent: 150.00 became 50.00. The claim now holds every item the till gave the promotion on in its days, and the summary says how many units are of goods it now leaves out. The results are the goods that are on it, as before.
- **A box costs its pieces.** The cost was the units as sold times the cost of one piece: two boxes of six at 10.00 a piece cost 20.00, so the margin was 100.00 too high. It is counted in stock units now. The claim is still by the unit sold.
- **What to settle before the claim goes** is said in the answer and on the claim: how many units came back without their sale, and who else bills the supplier for the same goods. Neither changes the amount.
- Manifest 0.11.0: two read-only fields on the claim (`loose_units`, `also_claimed`), shown when there is something to say, and the help of two fields. Nobody has anything to agree to. On a site not yet updated the figures are right and the answer says the rest.
- In a copy, take `spf.py`, `service/app.py`, `tests/` and the two fields again.

### 0.10.2

- **A coupon result follows a coupon to the article that took its place.** From release 27.1.0 an order keeps its coupon when a size is swapped for another it names, and the coupon's row moves to the new line. *What it took off* then read 0.00 for that order; it now reads what the coupon takes off the order as it stands. It reads a coupon for one unit right too, when the order's units change.
- **An order the coupon has left is not counted.** When every article it was on was swapped, the order it replaced still counted as a use (from 27.1.0), or the order did with 0.00 taken off (26.12.0). Its serial number stays spent, so it is under *Used on a canceled sale*, whose help says so.
- **Print** on a claim opens the statement: it was Desk's plain sheet until you chose the format.
- Results worked out before stay as they were until someone presses **Work out** again. Nobody has anything to agree to.
- One order can still be missed: one that was changed on 26.12.0, where the change took off a line above the coupon's, and changed again after the update to 27.1.0. The till then drops the coupon's row while the customer keeps the price. It ends with the orders that were open on that day.

### 0.10.1

- **The results count only the goods that the offer is on.** On an offer on a group with an item or a group left out, *Work out* also counted what it leaves out, sold at full price (since 0.1.0): on the tests' example 55 units and a margin of 2,530 where the offer's own goods were 15 and 530. So the units, sales, cost, margin, lift, last year, *By store* and the clashes were those of more goods than the offer's, and so was *Last time* in the check of an offer that names such a like promotion. The rule is the one the check before the first day has used since 0.8.0 (`offer.left_out`).
- **No claim changes.** It counts what the till gave on each sale, goods left out since too.
- **A result worked out before stays as it was** until someone presses **Work out** on it again: do that on each promotion with an exclusion list whose results you still compare. A claim already sent stays as sent. *Forecast units* is the like promotion's own result, so press that one first.
- The check before the first day no longer names another promotion that only goods left out sold on last year.
- The manifest changes its version and the help of three fields (*Units sold*, *Units on the promotion*, *Margin with funding*). Nobody has anything to agree to. The app's two numbers are one again.

### 0.9.0

**Manifest 0.10.0** (27 December; the service stays at 0.9.0):

- *Offer checks* and *Promotion results* are on Desk's *Planning* page (from release 27.1.0). *Offer checks* has one line, *Coming offers short of stock: 2*: the offers that start in the next 30 days with a store short of an item when they were last checked. Once each short store has the stock on hand or on a purchase order, press **Work out** again and the offer leaves the count. A site on release 26.12.0 has no such page: the install's window there lists `'planning_screens' is not a kind this product installs`, and nobody has anything to do. An update that opens no window shows nothing. The manifest only: the service, the rights and every step are as they were.

**0.9.0:**

- **The result by store,** a table on the funding: each store's units, the days before, the same days last year, sales, discount, margin, the sales that used the promotion and the customers on them.
- **The same days last year** beside the days before. Until now a seasonal offer was compared with the days just before it alone, so the season read as the offer's doing: on the test bench, an offer that sold 25% less than a year ago read *+200%*.
- **The totals and the claim go first:** where last year or the counts do not come in time on a large site, the press writes everything else, by store too, and says what is missing and to press again.
- **Who used it, counted:** the sales that used the promotion, and their customers as a number, for a customer group's offer, a birthday offer or any other. The site does the counting; who they are does not reach the service. **If your app needs to know how many customers and not who, ask the record API for `count(distinct customer)`** and leave the stores' walk-in accounts out of it.
- **The lists** *Promotion results* and *Promotions by lift* show the change on last year (the first one the sales and customers too), and all lists with money show it in the promotion's own currency. *Promotion results*, *Promotions by lift* and *Supplier claims* showed the site's currency sign on a promotion of another currency (since 0.1.0; the amounts were right).
- **No new right and no new service:** an update asks the retailer to agree to nothing. The app's data sentence does change: it counts customers now. Until a site updates, the press answers as it did, and no customer is counted. After the update, press **Work out** once on a promotion to fill the new figures: until then *Against last year* reads *Press Work out*.
- In the check's table by item, *Earns now* is now *Earns*: the title was cut at 1440 pixels.

### 0.8.1

- **By store** names the items that a store is short of. 0.8.0 gave their codes (found on the walk of 25 December). The service only; the manifest is unchanged.

### 0.8.0

- **The check before an offer's first day.** Until now *Work out* on a promotion that had not started wrote zeros and the clashes. It now also says what the offer will do: the margin on the units that the same weekdays sold a year ago, now and in the offer; the units needed to earn the same; the items below cost, by name; and each store's stock against those units, with what the store sold on the last like promotion. The answer gives the figures and the clashes; the form has the names.
- **A new list,** *Offer checks*: next week's offers side by side.
- **One new right:** the app's role reads *Item Price*. An update asks the retailer to agree to it. Until a site updates, *Work out* before the first day answers as it did.
- **A balance brought from an old system is no sale.** A Sales Invoice with *Is Opening Entry* was counted in *Units sold*, sales and lift when it had the promotion's items on its lines (since 0.1.0). No claim was wrong: claims read the till's sales alone. The hosted service puts it right on every site at its next press.
- **A promotion on a long list of items at about 10 to 25 stores can be worked out.** Its request could be too long for the site, and the press failed every time (since 0.1.0).
- **Faster on a large chain:** a promotion that ran some time ago read every sale since. Among a million sales, one read took 12 seconds; it now takes under one. **If your app reads the sales of some days, ask with `between`,** never with `>=` and `<=`: the site cannot use its index of dates for the second.
- The three services, the workflow and the claim are as they were in 0.7.0.

### 0.7.0

- **Coupon results,** a new record: a coupon and some days, and at one press how many sales used it, those sales before tax, what it took off, in total and by store, and what became of the coupons that the tills gave out in those days (used so far, taken back, used on a cancelled sale, still out). A new list, *Coupon results*, keeps each beside the last.
- **A service of its own,** `coupon` (`/spf/coupon`), so the services behind the other two buttons stay on through an update. A service that you run for one retailer needs `IVN_COUPON_SECRET`, handed back at install as `pp_spf:sub:coupon`.
- **Three new rights:** the app's role reads *Coupon* and *Coupon Ledger*, and *Promotions* may pick a coupon. An update asks the retailer to agree to them.
- No figure of a funding or a claim changes. One fault mended there: on a site whose companies keep two currencies, a promotion with more than about 110 stores could not be worked out, because the list of stores was too long for one request.

### 0.6.0

- **A retailer's own step before *Sent*.** An administrator can add one, for example *Area manager checked*. Until now a claim that waited there could never be sent: only **Check and send** sends a claim, and the button was on a draft alone. Now the button sends the claim from the state that the retailer's own step leads to, and on a draft it says that another step comes first.
- **The amount that was checked is the amount that is sent.** Goods returned, a late sale, or a new rate, cap or supplier while the claim waits holds it. The answer gives both amounts and nothing on the claim is written: it goes back to *Draft*, is worked out and checked again. As before, a claim whose amount stays the same (at its cap, or for a fixed sum) is sent with its lines brought up to date. **Work out** on the funding no longer says that a waiting claim *was sent*.
- **A step after *Sent*,** for example *Part paid*, leaves the claim sent, by a hidden mark (`finished_as`) that the service writes as it sends. The statement of a claim that waits says *Not yet sent to the supplier*.
- **The app is now called *Promotion funding*,** and its role for the promotions team reads *Promotions*. Its id, prefix, addresses and record types stay.
- The workflow, the two services, the lock and the app's rights are as they were in 0.5.0, so an update from it keeps the retailer's steps and a claim that waits at one. **Check and send** sends it once the workflow's *Send* row starts at that step: the administrator moves the row ([step 4](../../recipes/supplier_funding.md#when-the-retailer-changes-the-steps)), which the README of 0.5 said to leave alone. A claim that was already moved past *Sent* before the update has no mark, so the button still shows on it and its statement says *Not yet sent to the supplier*. Its figures do not change: do not press its button or send it back, and take it on to *Agreed* as usual. The change test is `tests/test_retailer_steps.py`.

### 0.5.1

- **A double click on Check and send** no longer says that the claim was not sent when the first press sent it: the second answer says to reload the page. The service only; the manifest is unchanged.

### 0.5.0

- **A claim is checked before it is sent.** Before this version, **Send** was a step under *Actions* that checked nothing, so a claim left with the amount of the last *Work out*: goods returned since, an order cancelled or changed since, and a new rate or cap were not in it (since 0.1.0). The buyer now presses **Check and send**: a claim whose amount did not move is sent at that one press, with its lines brought up to date; one that moved stays in *Draft* with the new figures and says what it was.
- **Claims already sent:** nothing changes them by itself. Press **Work out** on the funding of each one: the message says when the sales now give another amount. While the claim is *Sent*, **Reopen** it and press **Check and send**, then once more when it says the claim moved. Once it is *Agreed*, settle the difference with the supplier.
- A second service, `send` (`/spf/send`), so an update asks the retailer to agree to it once; `work` is unchanged and stays on. A hidden field on the claim, `checked_move`. No new right. A service you run for one retailer needs `IVN_SEND_SECRET`, handed back at install as `pp_spf:sub:send`; without it, *Check and send* answers 401. Until a site updates, its **Send** step stays as it was: press **Work out** on the funding right before you send.

### 0.4.0

- **The claim counts each till order once.** Before this version, an order handed over was counted twice in the claim and three times in the results, and a changed order was counted beside the order it replaced, so **a claim that included till orders could be too high**. An order now counts once, when it is placed and as it was last changed; a cancelled order drops out. The units, sales, number of sales, cost, margin and the days before follow the same rule. An ordinary till sale at the promotion's price was right, and stays the same.
- **A line sold below the promotion's price claims nothing:** where a markdown or the staff rate took the line lower, the supplier no longer pays for a discount the promotion did not give.
- **What to do with earlier claims:** press **Work out** again on every funding that has a claim. A claim in *Draft* is worked out again, and the press says what it was. A claim already sent stays as sent, and the press says what the sales give now. If that is lower: a claim still in *Sent*, **Reopen** it, press **Work out** and send it again; a claim already *Agreed*, settle the difference with the supplier.
- **Units on the promotion,** a new field beside *Units sold* (which counts every unit of the items, with or without the promotion), in the results and in *Promotion results*. The summary says both.
- **Promotions by lift,** a new list: the promotions sorted by their lift, the largest first. It sorts by the number and shows the words, so a promotion with nothing sold before reads *No sales before*, between the promotions that rose and those that fell.
- **Our own promotion** has a status of that name, which **Work out** writes, so *Promotion results* no longer reads *Proposed* on it.
- The hosted service gives every site the right figures from its next press, updated or not. An update adds the field, the status and the list, and keeps the button and the service on. On a site that updated, *Units on the promotion* sits at the foot of the form.

### 0.3.0

From the walk of 19 Dec on a 26.12.0 site; no figure changes.
- **The lift in words:** a new field, *Lift in units*, reads *+12.5%*, or *No sales before* when nothing sold in the days before (a new item): the number field cannot be blank on the site, so it read 0%. The number stays as *Lift in units (number)*, hidden, for a partner's report or a sort. On a site that updated, the new field sits at the foot of the form, after the clashes (an update adds a new field last and never moves the ones it has); a new install has it in *Results*. Until the next **Work out** it reads *Press Work out*.
- **Our own promotion is marked so:** the form's header and the *Promotion review* list show *Our own promotion* (a list mark), never the hidden status's *Proposed*. The *Promotion results* report draws no mark: its *Status* column still reads *Proposed* there, beside *Nothing (our own promotion)*.
- **The money first in *Promotion results*:** units, sales, discount, funding, net cost and margin come right after the promotion, so they show at 1440 pixels beside Desk's *ID* (measured on a 26.12.0 site); the lift, the supplier, how it pays, the status, the dates and the number of sales follow. An update writes the new order. *Lift in units* is text, so it sorts as text.
- The Desk button's service and the feed registration are unchanged, so an update keeps the service on and consented. Until a site updates, the service gives it the same figures as before (the summary now writes a lift of 1,000% or more with a comma, and never *-0%*): it sends the words, a site without the field drops them from the save, and it compares them only where the record carries them (`spf.NEWER`).

### 0.2.0

- **Results for every promotion:** *The supplier pays* has a fourth choice, *Nothing (our own promotion)*. The form then asks for no supplier, status or cap; *Work out* writes the promotion's results and clashes (funding 0, the net cost is the discount given) and never makes a claim. The Desk button's service and the feed registration are unchanged, so an update keeps the service on and consented. The supplier is no longer required by the record type itself: the form asks for it whenever a supplier pays, and a press on a funding with no supplier says to choose one.

### 0.1.1

- A one-day promotion's lift says *on the day before*, not *on the 1 days before* (found in a test on the demo site). The service only; the manifest is unchanged.

### 0.1.0

- First version in the kit: a promotion's funding, its results and clashes worked out by a press, and the supplier's claim from the sales (returns taken off, the cap applied), sent and accepted through the workflow and locked once sent.
