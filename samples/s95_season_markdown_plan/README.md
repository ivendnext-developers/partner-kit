# S95: Season markdown plan (`pp_mdp`)

A chain ends a season in steps: 30% off, then 50%, then 70%, and whatever is left on the last day. Today that is often a spreadsheet, rebuilt each week from two reports. This app keeps the plan in iVendNext Desk. A buyer names the stores, up to four steps and up to 300 lines, and presses **Work out**. Beside each line she reads what is on hand at those stores, how fast it sells, and what the stock on hand is worth at each step's prices.

**This version plans.** It changes no price, sets up no promotion and asks nobody's approval. The [recipe](../../recipes/season_markdown_plan.md#a-step-at-the-tills) says what your app must send to put a step on the tills.

| Where | What happens |
|---|---|
| **Markdown plan**, its steps | a first day and a percentage off the ticket price, for each step. **Work out** adds what the stock on hand would bring at the step's prices, what the step takes off, how that stands against cost, and how many lines sell below cost |
| its lines | a style, or an item with no sizes. A line can start at a later step, or take a percentage of its own at any step. It shows on hand, sold through, weeks of stock and, opened, every other figure |
| **Add lines** | asks for an item group, and a brand if the buyer wants one, and adds a line for each style in stock at the plan's stores |
| *What to put right* | each mistake that would put a wrong sum in the plan, or a wrong price on a till once somebody carries it out, said as what to do |

Nothing is a forecast and nothing is suggested. Every figure is a count, a price, or one multiplied by the other, and the screen says how each is made.

**Industries:** Fashion and footwear, Hardware and DIY, Grocery

**When to use it:** a retailer marks seasonal goods down in steps and wants to see what each step is worth before it starts.

## Start from it

```bash
ivn new acme_season --from s95
```

## What to change

What a partner usually changes:

- **What must be put right:** `put_right` in `mdp.py`. A retailer with a deepest markdown of its own adds a line there.
- **What counts as sold:** `Site.sold` in `service/retailer.py` reads the stock ledger, so a sale counts once, however it was rung, ordered or delivered.
- **How far back sales are counted when nobody says:** `SOLD_WEEKS` in `mdp.py`, 13 weeks before the first step.
- **The hour of the night's work:** `NIGHT` in `service/app.py`, 02:00 on the site's clock. A plan begun today waits for its buyer's own press until then.
- **The names:** the record types in `manifest.json`; `MDP_PREFIX` names them for the service.

More: the [recipe](../../recipes/season_markdown_plan.md).

**Who needs a licence:** a Desk user for each person who makes or reads a plan.

**The customer sets, in this order:**

1. Give the buyers *Markdown planner*, and anyone who should only read plans *Markdown reader*. A person with a role profile loses a role ticked by hand at the next save: give it in a second role profile.
2. Check that each store's Warehouse record has *Is Retail Store* ticked and a selling price list. A plan that names no store is for every store with that tick.

There is no settings record. On release 26.12.0 the administrator reads one line after the install, `'planning_screens' is not a kind this product installs`. Nothing is needed from them.

What the app's role may do, and no more:

- on the record type the app adds, read and write a plan (`permissions` in `manifest.json`);
- from `role_rights`, read Item, Item Group, Warehouse, POS Profile, Bin, Stock Ledger Entry, POS Invoice, Item Price, Price List, Company, Currency, System Settings, Selling Settings, and the two kinds of tax template.

It asks for named fields. Of the tills' sales it reads one sum, by item and store: the units sold and not posted yet. It reads no customer, no supplier and no cashier, and asks only for general prices, never one made for a customer. It keeps nothing between presses.

A plan names many stores. A planner who is limited to one store still opens it, and reads the figures of all its stores.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s95_season_markdown_plan/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s95_season_markdown_plan/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Make a *Markdown plan*: a title, a last day, two steps. Save, press **Add lines** and pick an item group. The lines come with their figures, the slowest sold through first.
- Give one line *60* under *Step 1 %* while step 2 is 50. Save and press **Work out**: the plan says that its price would go back up, and what to change.
- Open a line and read *Till price from each step's date*. Ring the item up with that percentage off: the till charges the same.
- Paste a column of item codes into the table, or take the lines out with **Download**, change them and bring them back with **Upload**.

## What it does not do

- It puts nothing on a till, tells no store, and has no approval.
- It takes percentages, never a new price such as $39.99.
- It leaves out goods sold by weight or length, and gift cards: they are listed, and the line says why.
- It shows a style whole. A line's worst sizes or stores are not named.
- A plan is for stores that sell in one currency. Where the stock's cost is kept in another, nothing is set against cost.
- Where the stores' prices include tax and the rate cannot be known for sure, nothing is set against cost, and the plan says so.

## Make it your own

The app's prefix is a setting (`MDP_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. To move a retailer's plans from one app to another, use `tools/deploy/copy_records.py`.

## Versions

### 0.1.0

- First version in the kit: the plan, its figures, and what must be put right in it.
