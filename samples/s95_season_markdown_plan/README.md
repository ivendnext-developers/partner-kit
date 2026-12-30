# S95: Season markdown plan (`pp_mdp`)

A chain ends a season in steps: 30% off, then 50%, then 70%, and whatever is left on the last day. Today that is often a spreadsheet, rebuilt each week from two reports. This app keeps the plan in iVendNext Desk. A buyer names the stores, up to four steps and up to 300 lines, and presses **Work out**. Beside each line she reads what is on hand at those stores, how fast it sells, and what the stock on hand is worth at each step's prices.

When somebody approves the plan, each step becomes a promotion in iVendNext for those stores and dates, and the tills charge it from its first day. Each store gets a notice with its own prices. After the last day the plan shows what each step sold and what is left.

![A store's notice on a demo site, after a change to the plan: what is new, the day each step starts, and each item's ticket price, its price at every step and the units in the store](screenshots/01_notice.png)

| Where | What happens |
|---|---|
| **Markdown plan**, its steps | a first day and a percentage off the ticket price, for each step. **Work out** adds what the stock on hand would bring at the step's prices, what the step takes off, how that stands against cost, and how many lines sell below cost |
| its lines | a style, or an item with no sizes. A line can start at a later step, or take a percentage of its own at any step. It shows on hand, sold through, weeks of stock and, opened, every other figure |
| **Add lines** | asks for an item group, and a brand if the buyer wants one, and adds a line for each style in stock at the plan's stores |
| *What stands in the way of approval* | each mistake that would put a wrong price on a till or a wrong sum in front of the approver, said as what to do |
| **Send for approval** | works the plan out once more and sends it, when nothing stands in the way. The approver takes **Approve** or **Send back** under **Actions** |
| the tills | follow the plan as last approved. A change reaches them when it is approved. **Stop the plan** takes everything off |
| **Markdown notice** | one for each store, by e-mail and in Desk: its prices from each date, when to change the signs, how to check a till |

Nothing is a forecast and nothing is suggested. Every figure is a count, a price, or one multiplied by the other, and the screen says how each is made.

**Industries:** Fashion and footwear, Hardware and DIY, Grocery

**When to use it:** a retailer marks seasonal goods down in steps, at some stores or all, and wants to see what each step is worth and what it sold.

## Start from it

```bash
ivn new acme_season --from s95
```

## What to change

What a partner usually changes:

- **What stands in the way of approval:** `put_right` in `mdp.py`. A retailer with a deepest markdown of its own adds a line there.
- **What counts as sold:** `Site.sold` in `service/retailer.py` reads the stock ledger, so a sale counts once, however it was rung, ordered or delivered.
- **How far back sales are counted when nobody says:** `SOLD_WEEKS` in `mdp.py`, 13 weeks before the first step (before today until it starts).
- **When a till counts as put away:** `GONE_DAYS` in `service/retailer.py`, 30 days without contact.
- **Its place among the retailer's other promotions:** `FIRST` in `offers.py`. A step stands before a promotion that nobody ordered.
- **What a store reads:** `TILL` on the notice, and the print format, in `manifest.json`; `notice` in `offers.py`.
- **The hour of the night's work:** `NIGHT` in `service/app.py`, 02:00 on the site's clock. A plan begun today waits for its buyer's own press until then.
- **The names:** the record types in `manifest.json`; `MDP_PREFIX` names them for the service.

More: the [recipe](../../recipes/season_markdown_plan.md).

**Who needs a licence:** a Desk user for each person who makes, approves or reads a plan. A store reads its notice by e-mail.

**The customer sets, in this order:**

1. Give the buyers *Markdown planner*, whoever says yes *Markdown approver*, and anyone who should only read *Markdown reader*. One person may hold the first two. A store manager who reads the store's notice in Desk needs *Markdown notice reader*, with a user permission on the store. A person with a role profile loses a role ticked by hand at the next save: give it in a second role profile.
2. Check that each store's Warehouse record has *Is Retail Store* ticked and a selling price list. A plan that names no store is for every store with that tick.
3. Fill in **Email Address** on each store's Warehouse record (iVendNext hides that field; the install shows it): its notice goes there. A store with none finds it in Desk.

There is no settings record. On release 26.12.0 the administrator reads one line after the install, `'planning_screens' is not a kind this product installs`. Nothing is needed from them.

What the app's role may do, and no more:

- on the record types the app adds, read and write a plan, and make a notice (`permissions` in `manifest.json`);
- read, create and write *Promotion Bonus Buys Master*. The role could change any promotion of the site; the service writes only those whose id is a plan's own (`MDP-00012-S1-1`);
- from `role_rights`, read Item, Item Group, Warehouse, POS Profile, Bin, Stock Ledger Entry, POS Invoice, Item Price, Price List, Company, Currency, System Settings, Selling Settings, Retail Setting, Retail Device Trust, and the two kinds of tax template.

It asks for named fields. Of the tills' sales it reads sums, by item, store and promotion, and the parts of sets not posted yet or not collected, one by one: the item, the store, how many, and the row they were sold on. It reads no customer, no supplier and no cashier, and asks only for general prices, never one made for a customer. It keeps nothing between presses.

A plan names many stores. A planner who is limited to one store still opens it, and reads the figures of all its stores. A notice names one store: a store manager limited to that store reads that one and no other. *Markdown notice reader* opens notices alone; *Markdown reader* opens the plans too, with their costs.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s95_season_markdown_plan/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s95_season_markdown_plan/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Make a *Markdown plan*: a title, a last day, two steps. Save, press **Add lines** and pick an item group. The lines come with their figures, the slowest sold through first.
- Give one line *60* under *Step 1 %* while step 2 is 50. Save and press **Work out**: the plan says that its price would go back up, and what to change.
- Open a line and read *Till price from each step's date*. Then press **Send for approval**, take **Approve** under **Actions** as the approver, and wait a minute: from the step's first day the till charges that price.
- Change a percentage of the running plan and save: the till goes on charging what was approved, until the change is approved too.
- Edit one of its promotions by hand. Within 15 minutes it is as approved again.
- Paste a column of item codes into the table, or take the lines out with **Download**, change them and bring them back with **Upload**.

## What it does not do

- It does not take off units that an order holds: they count as on hand until the order is handed over.
- It changes no ticket price: shelf labels and a price checker keep it.
- An uninstall leaves the promotions of a running plan on the tills until their own last day. Stop every plan first, or untick its *MDP-* promotions by hand.
- It takes percentages, never a new price such as $39.99.
- It leaves out goods sold by weight or length, and gift cards: they are listed, and the line says why.
- It shows a style whole. A line's worst sizes or stores are not named.
- A plan is for stores that sell in one currency. Where the stock's cost is kept in another, nothing is set against cost.
- Where the stores' prices include tax and the rate cannot be known for sure, nothing is set against cost, and the plan says so.

## Make it your own

The app's prefix is a setting (`MDP_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. To move a retailer's plans from one app to another, use `tools/deploy/copy_records.py`.

## When the retailer changes the steps

The workflow is the retailer's to change. A check of their own goes before *Approved*: the app acts there. The service knows a plan by a hidden mark that the workflow writes, so a state added before or after changes nothing else. *Send back* and *Stop the plan* start from the app's own states: give a new state rows of its own for both, or an approver has no way to say no there. A plan at an added state that the app may not end from stays there, and is over all the same.

## Versions

### 0.2.7

- **What the tool is for.** *Planning* says in one sentence what each tool is for, and a sentence and the line beside it are also there in Spanish, French and Arabic (from release 27.1.0; a release before it takes the package and shows neither).
- *Markdown plans to approve: 1* where it read *1 markdown plans to approve*.
- The help of **On hand** says what the figure takes off: what tills sold in the last 14 days and have not posted yet, and goods paid for at a till and not collected yet. Units on an order still count.
- The manifest alone: nothing new to agree to.

### 0.2.6

- **The store notice names the company on a new site.** On a site made new on release 26.12.0, the default letter head prints the record's company and its type's name. This record holds no company, so the head read *None* and *PP MDP Notice*. It now reads the company of the store, and no code. A letter head of the retailer's own prints as they made it, less that name. In a copy, take the first line of the print format: [A print under the letter head](../../recipes/manifest.md#a-print-under-the-letter-head).
- The print format alone (manifest 0.2.4): nothing new to agree to.

### 0.2.5

- **Goods sold at one store and sent from another are off the shelf they leave.** A till can sell goods here and send them from another store (a delivery plan that names the store). They stand on that store's shelf until its till hands them over. The plan took them off the store that sold them: too little to mark down there, and at the other store units that a customer had already paid for. At the next **Work out**, or the next night, on hand moves between the two stores, and stock values, sold through and weeks of stock follow. No price at a till changes. The till's own stock figure still takes them off the store that sold them.
- The service alone: the manifest is unchanged. In a copy, take `service/` again.

### 0.2.4

- **The parts of a set that is paid for and not collected are no longer counted as on hand.** The plan already left out goods a customer has paid for and will collect, and the parts of a set sold today. Two gloves in a gift set to be collected still stood in it as stock to mark down. At the next **Work out**, or the next night, on hand goes down where the parts of a set wait to be collected, and what is worked out from it follows: stock values, sold through, weeks of stock. No price at a till changes.
- **A long press is answered.** On our test bench with a million till sales, a plan of 50 items got no answer in the 10 seconds that Desk waits, and one of 300 was never worked out, not at night either. A press that is not done after about 6 seconds now says that the plan is being worked out, and the next pass does it. The results of a long season on a plan of 300 items, which never came there, now do.
- **Units sold and not posted yet are looked for in the last 14 days alone,** not in every sale ever rung. Goods paid for and not collected count however old. A sale that is still not posted after 14 days, because its day was never closed or the close failed, counts as stock on hand again, so there the figure goes up, though the till still counts it as sold. Close that day and the stock record is right.
- The service alone: the manifest is unchanged. In a copy, take `service/` again.

### 0.2.3

- **What a store reads about goods brought back without a receipt is true on both releases.** Release 26.12.0 offers the full ticket price; from 27.1.0 the till offers what the item sells for today, with *Ticket price instead* beside it. The notice says to look at the price first, and what *Ticket price instead* means. A notice made before the update keeps the old words until the store gets its next one.
- **A step's promotion reads *Winter outerwear: 30% off*,** and *30% to 40% off* where its lines differ. It read *step 1, 30% off*. From release 27.1.0 a cashier reads it on the item's card, and a shopper on a price checker. The service writes the new words on a running plan's promotions in the first night, once; no price moves and no store is told again.
- **The bell rings on a site with no outgoing e-mail account.** *Plan to approve* and *Plan not on the tills* are two notifications each, one by e-mail and one in Desk's bell. In one record of both, the failed e-mail took the bell with it. An update switches the two old records off and brings four, *(bell)* and *(e-mail)* for each: if you had changed who is told, or switched one off, do the same on the new ones.

### 0.2.2

- **A retailer whose site is down holds up nobody else's markdowns.** The hosted service took its retailers one after another, and waited 30 seconds or more for a site that did not answer. It now serves 16 side by side, and works two plans at a time.

### 0.2.1

- *Tills in touch since approval* leaves out a till that has not been in touch for 30 days, and says how many and where. Tills of one name are named once, with how many there are.
- The help under *Sales counted from* says what a blank date does before the first step and after it.
- *Send for approval* is no longer offered on a stopped plan, nor at a step of the retailer's own after the approval.
- The steps' columns are as wide as their figures: a sum of seven figures shows whole in *Taken off* and in *Against cost*, which now reads *$1,397,400.00 under*.
- Where one line's tax is not known, *What to know* no longer has a broken sentence about cost.

### 0.2.0

- An approved plan goes to the tills, each store is told, and the plan shows what each step sold.

### 0.1.0

- First version in the kit: the plan, its figures, and what must be put right in it.
