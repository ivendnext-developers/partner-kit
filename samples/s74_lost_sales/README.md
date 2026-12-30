# S74: Lost sales report (`pp_lsr`)

This app shows which items customers asked for and left without, store by store and week by week, beside the stock each store has today. When an item is out of stock, the till's out-of-stock sheet offers **Not today**. One tap saves the item as a lost sale: on the sale when one is open, or on the cashier's POS day when the basket is empty. The till keeps every tap, but nothing adds them up. A buyer cannot see which items customers asked for most, in which store, while the shelf was empty.

With this app, a buyer makes a **Lost sales** run in iVendNext Desk and presses **Work out lost sales**. The app writes one line per store, week and item, each once: the latest run's count.

- **Times asked:** the *Not today* taps, and **Of which, no sale open**;
- **On hand now:** what the store could still sell of the item today: its stock record, less what customers have already bought from its shelf. **On order** and **Requested:** what has been ordered or asked for and has not arrived;
- **None here** when the store has none left to sell.

A run left blank covers the last four whole weeks and every store. The app works out one store after another while the press lasts, and says how many stores are left. Every 15 minutes it carries on by itself, so the buyer presses once and the run reads **Done** when it is. Each line is its own record, so a store manager limited to their store sees only that store's lines, and the report lists each store, week and item once.

**Industries:** Electronics and phones, Fashion and footwear

**When to use it:** a retailer whose cashiers tap *Not today* wants its buyers and store managers to see the demand an empty shelf turned away, store by store, beside what is on hand and on order.

## Start from it

```bash
ivn new acme_lost_sales --from s74
```

## What to change

What a partner usually changes:

- **What counts as a sale:** `lsr.SALE_MODES` (*Sale* and *Order*). A layaway mode, or a delivery, is a partner's version.
- **The week:** `lsr.week_of` follows the site's *First Day of the Week*. A retail calendar (4-4-5 weeks) is a partner's version.
- **The period of a blank run:** `lsr.WEEKS` (4) and `lsr.period`.
- **What a store is:** `lsr.stores_of` (a warehouse marked a retail store, or one an enabled POS Profile sells from).
- **What follows:** a transfer request for an item asked for in one store and in stock in another, or a value at price for each line. Both read the same lines.
- **When it carries on:** the pass every 15 minutes (`app.json` `schedule`).
- **The names:** the record types in `manifest.json`; `LSR_PREFIX` names them for the service.

More: the [recipe](../../recipes/lost_sales.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets:** the buyers and store managers (Stock User, with Stock Manager beside it where wanted: alone, it cannot choose a store on a site made new), and a user permission on their own store for a store manager who should see only that store's lines. Then the service's consent and the button, on the app's card.

What the app's role may do, and no more:

- on the app's record types, read and write the runs, and read, write, make and delete the lines (`permissions` in `manifest.json`). A Stock Manager may delete a wrong run and its lines; a Stock User deletes nothing;
- from `role_rights`, read POS Invoice, POS Opening Entry, POS Profile, Warehouse, Item, Bin and System Settings (the site's first day of the week and time zone).

It reads each sale's date, till, mode, return mark and lost-sale items, each POS day's date, till and lost-sale items, the asked items' name and group, the stores' stock of them, and the quantities of them that the tills sold and the stock record still holds (a sale not booked yet: of the last 14 days). It reads no customer and no amount, and posts nothing.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s74_lost_sales/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s74_lost_sales/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- At the till, add an item the till sells and the store has none of, and tap **Not today**; finish the sale. Tap **Not today** again on an empty basket. (An item the till does not sell answers *not sold at this till*, with no sheet.)

  ![The till's out-of-stock sheet: Keep it for a quote or a plan, and Not today](screenshots/01_not_today.png)

  ![A sale with two lost sales noted under the basket, kept with the sale](screenshots/02_noted.png)
- Do the same at a second store, and close both POS days.
- In Desk, open **Lost sales**, press **Add Lost sales**, **Save**, then **Work out lost sales**. Name today in *To*: a blank run covers the last four whole weeks, not this one; a *To* this week counts this whole week so far, and a blank *From* then counts the four whole weeks that end with it.

  ![A run that is Done: To named as a day this week and taken on to the week's last day, From filled in by the first press, two stores worked out](screenshots/03_run.png)
- Open the report **Lost sales by store and week** and filter it by your store, or by an item's name to read it across stores.

  ![The report filtered to one store: two wines asked for, none on hand, None here ticked](screenshots/04_by_store.png)
- Press again: a run that is done says to make a new run.

## How the figures are made

- **A sale counts** when it is submitted, is not a return, and its mode is *Sale* or *Order*. A quote is not a sale, and a delivery is not a customer asking. A return copies its sale's taps, so returns are left out and each tap counts once.
- **A tap with no sale open** counts on its POS day's date, and is shown again in *Of which, no sale open*.
- **The store** of a tap is the store its till's POS Profile sells from (a disabled till's past sales too). **The week** is the week of the sale's or the POS day's date, starting on the site's *First Day of the Week* (System Settings; Sunday when unset). A run counts whole weeks: a *From* or *To* in mid-week is taken to its week's first or last day, so a run never writes part of a week over a whole one.
- **The count** comes from the record API's own grouped read, one per store for the sales and one for the POS days: the lost-sale table joined, its rows counted by day and item. The app reads the asked items' name and group, and the store's stock record (Bin), only for the items asked.
- **Stock is today's**, read when the store is worked out: a line reads "asked when out; here is what you have now". *Requested* includes a transfer asked for from the warehouse, so a store restocked by transfer does not read as "nothing coming".
- **A blank run** gets its period and stores on the first press: *From* and *To* (the last four whole weeks), and every store (a warehouse marked a retail store, or one an enabled POS Profile sells from). Later presses and the pass work the same stores and dates.
- **Store after store:** before a store is worked out, every line of that store in the run's weeks is deleted, whatever run made it. Each store, week and item is read once, with the latest run's count, and a press cut short in the middle of a store never counts it twice. The run keeps its place in *Stores worked out*.
- **A site whose POS days have no lost-sale table** (a release before the till kept the taps with no sale open) counts the sales' taps only, and the run says so.

## When something is down

- A press whose iVendNext is slow keeps the stores already worked out and says how many are left, or that the run carries on by itself. The pass carries on within 15 minutes: nothing to press.
- A press holds its run for its own few seconds, and the pass holds a run while it works it out. While one holds a run, the other leaves it alone, and a press says the run is being worked out.
- A pass that cannot read what it needs says why on the run's *What happened*, in the press's words, and tries again within 15 minutes.

## What it does not do

- **Quantity:** *Times asked* counts taps. The till keeps no quantity, so two units asked may be one tap or two.
- **A quote converted in several passes** puts its taps on each sale made from it, and each is counted.
- **A tap the till could not save** is not counted: online, when the save is slow and the next customer's first item is already on the basket, the till drops the note.
- **A Done run** is not worked out again. Make a new run for today's figures; the report keeps each store and week's latest count. Once a run has left *Draft*, its form keeps its dates and stores as they are; Desk's report view and the record API do not, so leave them there too and make a new run for other weeks.
- It suggests no reorder and puts no value on a lost sale: both are a partner's version.

## Versions

### 0.1.2

- ***On hand now* takes goods sold at one store and sent from another off the store they leave.** A till can sell goods here and send them from another store (a delivery plan that names the store). They stand on that store's shelf until its till hands them over. The report took them off the store that sold them, so an item could read none here with one on the shelf, and one on hand where the last was already sold. The till's own stock figure still counts it that way.
- The service alone: the manifest is unchanged. In a copy, take `service/app.py` again.

### 0.1.1

- **On hand now** and **None here** count as the till does. Before, they read the stock record alone. An item sold out since the morning still showed as in stock where a company posts its till sales at the day's close, and so did units reserved for orders (*Reserve Stock for Orders*) and goods paid for and not yet collected. All of these now come off. Where each sale posts at once and no stock is reserved, nothing changes. The manifest is unchanged: in a copy of S74, take `lsr.py` and `service/app.py`.

### 0.1.0

- First version in the kit: the *Not today* taps on sales (Sale or Order mode, not returns) and on POS days, by store, week and item, beside the store's stock today, one line record each; worked out store after store by a press and a pass every 15 minutes; the report *Lost sales by store and week*.
- Manifest 0.1.1, words only: *From*'s help says what a named *To* does. Blank, it is the first day of the four whole weeks that end with *To*'s week; it named the weeks before this one, whatever *To* said. An update writes the words; the service and its package are unchanged.
