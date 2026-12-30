# S75: Aged stock (`pp_ags`)

This app lets each store decide what to do with its old stock, has head office approve it, and follows every step until it is done. Every day, at 02:00 on the site's own clock, each store's review lists the items that have sat longer than their item group allows, with the store's stock, the quantity past the age and the oldest unit's age. Each line also suggests a store that sells the item and how many it could take, with each store's room given out once over the whole chain, and says what it is worth at the store's shelf price. One report lists every store's lines. The store manager picks a treatment for each line, head office approves, and each approved line becomes an action with an owner, a date and a to-do. Transfers and write-offs arrive as drafts for a person to submit, and an action that is cancelled comes off its draft. A finished transfer or markdown then says what sold since. A second report lists what was decided, with its worth, and the owner of a transfer whose draft still waits the day after is told.

The day's review comes from the site's own *Stock Ageing* report, run by the app's service as the app's user, once for each *Aged after (days)* set on the item groups, so each store sees only its own lines: a store manager never needs the report itself, which in its default layout shows every store.

| Where | What happens |
|---|---|
| **Review** (*Draft*) | the store's aged items, oldest first, at most 200; the store manager picks *Mark down*, *Transfer*, *Return to supplier*, *Write off* or *Keep* per line, and takes **Propose** (offered once one line has a treatment; a *Transfer* with no store is then refused, with what to fill in). A transfer goes to the *Suggested store* unless *To store* names another; *Qty* left at 0 is what that store could take, or, for anything else, all of the old stock. A line with no treatment is not decided and comes back in the next review. For two decisions on one item, tick its line, press **Duplicate row** and give each line its own treatment and *Qty* (**Add row** makes a row whose item nobody can fill) |
| **Review** (*Proposed*) | within a quarter of an hour the service writes in the stores and quantities left as they came, so head office reads what will go (sent back, the figures it wrote are 0 again), with what each line is then worth; head office takes **Approve**, or writes why in *Head office's note*, saves and takes **Send back** (refused with no reason; the store's reviewer gets a new to-do). A line that is no transfer any more loses its *To store*. A review still *Proposed* the day after it was last saved rings the approvers' bell. Give no one both roles where a store's decision needs a second pair of eyes; where head office decides, one person may hold both, and then decides, proposes and approves a store's review |
| **Review** (*Approved*) | its lines are read only in Desk; it lists its actions at the top and counts those *still open* |
| **Action** (*Open*) | one per approved line that needs doing, with the line's note, an act-by date (a fortnight, unless the store changed it) and a to-do. A transfer is owned by whoever approved it, any other by the store's reviewer. A transfer is drafted as a Stock Entry (Material Transfer) per destination store, with both stores in its heading, a write-off as one Stock Entry (Material Issue), for no more than the store still has that day besides what customers have ordered (the action's note says when it is less; with none left there is no action, and the review's line says so): submitting the draft moves the stock and finishes the action |
| **Action** (*Done*) | its draft was submitted, or, for a markdown or a return (no draft), its owner closed the to-do or took **Done** (a step with a draft is not offered it). A transfer or a markdown then says what sold since: see [below](#what-sold-since). An open action is ticked *Late* the day after its act-by date, and its owner gets an e-mail |
| **Action** (*Cancelled*) | **Cancel** (the reviewer or head office) drops an action, and the item comes back in the next review. Within a quarter of an hour the item is off its draft. When nothing else is on the draft, the draft says *Cancelled: delete this draft*: the app may not delete a stock entry, and an empty one cannot be saved. When the draft was submitted with the item on it, the action says that the stock has moved |

A draft transfer moves stock into another store: it is submitted by someone with the Stock User role who may see both stores (a store manager fenced to their own store may not). An open action of the store's own follows its reviewer: name someone new on the store and those actions and their to-dos move to them. A transfer stays with whoever approved it; when that person has left, whoever follows them submits the draft or takes **Cancel**.

**A split item keeps every line** on the nights that follow (`refresh` and `parts` in `ags.py`). A line with *Qty* at 0 is for what the item's other lines leave. That is written in when the review is proposed, and a line they leave nothing is then taken out, its note with it: so type *Qty* on each line. When the store has sold some since the split, that night's refresh makes the typed lines fit what is left: the last give way first, and one with nothing left goes. Nothing stops two typed lines that together are for more than the store has: head office reads both. Decide every line before you propose: with *Mark down*, *Return to supplier* or *Keep* on one line, the item is left off the reviews that follow as long as that one is, a line without a treatment too. Sent back, a line whose *Qty* is what the item's other lines leave reads 0, typed or not, and means the same.

What an open transfer or write-off takes is left off the next review, and the rest of the item is listed: 6 of 18 approved, 12 still to decide. Once its draft is submitted the stock is gone, and the report counts what is left. An item with an open markdown or return, one done in the last 30 days (it takes time to sell the stock) or a *Keep* still before its *Act by* date is left off whole. A line not yet decided is always due a fortnight from the day's review.

## The suggested store

For the day's old items the service reads, once for the whole site, what every store sold in the item group's own days (at most 90), what it holds, has requested and has on order, and its maximum. A store is the warehouse of a POS Profile that is not disabled, in the sender's company: a warehouse that ships web orders sells the most of everything and is never suggested.

- **Room** is what a store sold, less what it holds and has coming, up to its maximum, less what is promised to it: open transfers, and every line marked *Transfer*, in a draft review too.
- **It is given out once** (`share` in `ags.py`): the oldest stock first, each line to the store that sold the most of those with room left. Ten stores with the same slow item are not each told the same store could take it. When that store is full the line names the next best, or none.
- **A store that sells what it has itself is told to send none,** or two stores with a remainder each would be told to swap them.
- **A decided line keeps the store and the figure it was decided on** on the nights that follow; the lines not decided are worked out again. Only a line marked *Transfer* holds that room.
- Goods sold at the till count on the day the stock leaves: an order paid now counts when it is handed over.

## Every store in one list, with its value

- **The report *Aged stock in all stores*** lists every store's lines: status, treatment, quantity, value, where they go, their age, what this store and the suggested store sold. It holds every review whose actions are not made yet: approved, a review leaves the list within a quarter of an hour, and its own form keeps its value. A store manager with a user permission on one store sees that store.
- It opens with the store that holds the most first; press the head of *Value* to sort the lines.
- **Value** is the quantity at the store's own shelf price; all of the aged stock while nobody has decided. The price is the general one in force on the price list the store's tills sell from, in the item's stock unit, and one with a *Packing Unit* only where the quantity fits it (`price_of`). With none, **Why no value** says so.
- ***Aged stock value*** adds the list up for each company, in its own currency, by treatment. Both hold only what still waits, so no stock is counted twice. The report has no total row: it would add two companies' currencies together, and only the rows on screen.
- **Sold here** and **Weeks left**: what the store itself sold in the same days as *Sold there*, and how long its stock lasts at that rate (999: it sold none). **Last sold there** is a date to read, and hides nothing: a season's line sold until October still counts in December.

## What was decided

**The report *Aged stock, decided*** is the list for the trade meeting: every line of the reviews whose actions are made, with its treatment, quantity and worth, the newest review first. Its lines keep the worth they were approved at. A line nobody decided stands there without a treatment: a filter would hide it on the screen and still let it into the exported file, in place of a decided one.

- **For one meeting,** filter it first: *Review date* (the day head office approved), and *Company* where you have more than one, or two currencies are added together.
- **Moves apart from markdowns:** then **Add Group** on *Treatment*, *Sum* and *Value (Aged item)* gives each treatment's worth. Not the plain *Value* in that list: it is the whole review's, added once for every line.
- **A *Keep* can show a *Qty* of 0:** its worth is then all of the item's old stock. A move drafted for fewer than were approved keeps the approved figure here; its action says how many went.
- **A move cancelled later stays,** since it was decided; *Aged stock action* says what became of it. A line whose stock had gone when it was approved says so in its *Note*, and made no action.
- **Review date** is the day the review was made until it is approved, and then the day it was approved: a review that a store sat on for three weeks is among this week's decisions. One approved before this version keeps the day it was made.
- It reads the reviews as they are: no field and no right is new.

**A transfer that still waits:** approving a transfer drafts it, and the goods leave only when a person submits the draft. The day after, each transfer whose draft is still not submitted rings its owner's bell once. After its *Act by* date the overdue e-mail follows, as before.

## What sold since

A planner asks on Monday whether last week's decisions worked. **Since then**, on each finished transfer and markdown, answers in one line: *5 sold since 16 Dec 2026; 8 arrived*.

- **A transfer** counts what the receiving store sold of the item, from the moment the first of it arrived there. How many arrived is what the stock ledger says: a clerk may send fewer than were approved, or through a transit warehouse in two parts. *Nothing has arrived there yet* until then.
- **A markdown** counts what the store sold from the moment it was marked done. A transfer finished with no draft counts the same way, and says *marked done by hand*: no document shows that anything arrived.
- **The first day can count whole.** Where a store's till sales are posted at the day's close, they carry the close's time, so that morning's sales count too. Where each sale posts at once, it counts from the minute.
- **It is all the store sold of the item,** the units it had before included, less what came back. Two transfers of one item to one store can count the same sale twice, so never add the lines up.
- **The first day is no verdict:** with no sale yet it says *Too early to say* until a whole day has passed.
- It is worked out within a quarter of an hour, then again each night for 90 days, and the figure stands. A till sale counts once it is posted, an order when it is handed over.
- The report *Aged stock, sold since* lists them all, the newest first; filter it on **Store** for one store's decisions. A planner with a user permission on one company sees that company's (an action now carries its company; one still open from before the update gets it when it is finished). *Aged stock in all stores* does not show it, because that list holds only what still waits.

**Industries:** Grocery, Liquor and wine, Hardware and DIY, Fashion and footwear, Electronics and phones

**When to use it:** a chain holds stock for months and wants each store's decision on old stock recorded, approved and followed to its end, with old stock sent where it sells, instead of a mailed list nobody follows up.

## Start from it

```bash
ivn new acme_aged --from s75
```

## What to change

What a partner usually changes:

- **The rules:** `ags.py`: which items are listed (`candidates`, `MAX_LINES`), the act-by date (`ACT_BY_DAYS`), how long a done step keeps an item off (`DONE_DAYS`), which store is suggested and for how many (`share`, `MOST_DAYS`), what a finished step says of its sales (`since_then`), what a line is worth (`price_of`), the drafts (`drafts_of`).
- **The steps:** the two workflows in `manifest.json` (a second approval above a value, a *Return to supplier* drafted against the receipt).
- **Who is told:** the three notifications in `manifest.json` (an action overdue, a review left proposed, a transfer whose draft waits), and who owns an action (`actions_of`).
- **The names:** the record types in `manifest.json`; `AGS_PREFIX` names them for the service.

More: the [recipe](../../recipes/aged_stock.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets, in this order:**

1. On the item groups to review, **Aged after (days)**: 180 on hardware, 90 on a fashion season. A group below takes the figure above it; a group with none is not reviewed (leave dated perishables blank).
2. On each store's warehouse, **Aged stock reviewed by**: the store's manager, a Desk user. Blank: the store is not reviewed; it can still be suggested as a store that sells.
3. The role *Aged stock reviewer* for store managers, each with a user permission on their own store, and *Aged stock approver* for the stock controllers who approve. Give no one both, unless head office decides for the stores. A person with a role profile loses a role ticked by hand at the next save: add it to the profile.
4. The first review comes at the next 02:00 on the site's clock; the store manager finds it in their to-dos.

What the app's role may do, and no more:

- on the record types the app adds, read, write and create the reviews, the actions and the totals (`permissions` in `manifest.json`), and take an action's *Done*;
- from `role_rights`, read Warehouse, Item Group, Company, System Settings (the site's time zone), Item, POS Profile (which stores sell), Stock Ledger Entry (the units sold, and when a transfer arrived), Bin (the stock by store) and Item Price (the shelf prices), run the *Stock Ageing* report, and read, create and write Stock Entry (the to-dos it makes are its own, so it needs no right on them).

It never submits a stock entry: a person does, under their own sign-in, and the site's own stock check applies then. With these rights the app's key could change any draft stock entry on the site, and submit none. It reads no customer, and of the prices only those made for everyone; the report's rows and the ledger also carry stock values, which it keeps nowhere.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s75_aged_stock/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Set *Aged after (days)* on an item group with stock received long ago, and name a reviewer on the store.
- Sell some of the item at another store, and leave it little stock there.
- After the next daily run, open the review from the reviewer's to-do: the line suggests that store. Pick a treatment per line and take **Propose**.
- As head office, take **Approve**. Within a quarter of an hour the actions, their to-dos and the drafts appear.
- Open a draft transfer, check the quantity on the shelf, change it if you must, and submit it: the next pass sets its action *Done*.

## What it does not do

- It sets no price: a markdown is done the retailer's usual way (a price list, *Price approvals*), then the action is marked done.
- It drafts no supplier return: that needs the receipt it returns against.
- It does not stop a person from submitting a draft marked to be deleted: the mark is on the form, and Desk has no place for it in the list.
- It does not stop a change to an approved line that comes over the API, or in a cell of a report: the lines are read only on the form. The product's *locked in state* rule lets nobody through, so it would also refuse the figures this service writes there.
- **Since then** counts units, not money, and compares with nothing: whether 5 of 8 in a week is good is the planner's to say.
- It suggests stores for old stock only. Best sellers that run low in a store are a replenishment's work.
- A *Transfer* typed for more than *Room* is not refused: head office reads both figures.
- It shows what stock is worth at the shelf price, never at cost: a store manager reads it too.
- An item priced only by the box, or only by a pack the quantity does not fit, has no value.
- A review lists at most 200 items, oldest first; the rest come as these are decided.
- A store whose *Stock Ageing* takes longer than 55 seconds is not brought up to date that night; the others go on, and the log names it.

## Make it your own

The app's prefix is a setting (`AGS_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. A copy moves no records: its first daily run makes each store's review again.

## When the retailer changes the steps

Both workflows are the retailer's to change, and the service stays right when they do (`deciding`, `approved` and `unfinished`): a record in a state it does not know is still open, and one moved on after the app's last state stays finished, by the mark the workflow writes (`finished_as`). How to add a step, and what each part of the service does then: the [recipe](../../recipes/aged_stock.md#when-the-retailer-changes-the-steps).

## Versions

### 0.7.1

- **What the tool is for.** *Planning* says in one sentence what each tool is for, and a sentence and the line beside it are also there in Spanish, French and Arabic (from release 27.1.0; a release before it takes the package and shows neither). The manifest alone.

### 0.6.2

- **What customers have ordered is not offered to be sent away or written off.** The review counted every unit on the shelf, so a store with two grills, both ordered and not collected, was asked where to send them. A line is now for no more than the store has besides its open sales orders (**Reserved Qty** on the store's stock record), and so is a draft on the day it is made. Newer stock serves the orders first. Goods paid at the till and collected later, with no sales order, still count as stock.
- **A line approved after its *Act by* is due a fortnight from the approval**, a *Keep* too. Until now its action was late at once and its owner got no e-mail.
- Where a site no longer lets the app read item groups, the night's review stops. Without *Read* on items or companies it goes on, writes no new value or suggestion, and says why in the service's log. It took each field that did not come for an empty one, and valued every line at 0.
- The manifest is unchanged: in a copy of S75, take `ags.py`, `service/app.py` and `app.json` (it names one more file, `asked.py`).

### 0.6.1

- **The night goes on when iVendNext moves *Stock Ageing* to the background.** It does so after one run of over 15 seconds, anyone's, and no store's review was then brought up to date. The app now asks for the rows at once (`ignore_prepared_report`, [the recipe](../../recipes/shop_reports.md#1-run-a-report)).
- A store's report is waited for 55 seconds, not 30. The manifest is unchanged: in a copy of S75, take `service/app.py`.

### 0.6.0

**Manifest 0.7.0** (27 December; the service stays at 0.6.0):

- ***Aged stock in all stores* is on Desk's *Planning* page** (from release 27.1.0), with one line: *Reviews waiting for approval: 3*. A site on release 26.12.0 has no such page: the install's window there lists `'planning_screens' is not a kind this product installs`, and nobody has anything to do. An update that opens no window shows nothing.
- **An empty review can't be proposed.** *Propose* is offered once one item has a treatment. The words over the items say so, and that the review then waits for head office, who approve it or send it back.
- **A transfer with no store is refused in words.** *Propose* used to go away without one. Now it is there, and the site says to fill in *To store*, on each *Transfer* line that has no *Suggested store*. A half-filled line can still be saved. *To store* no longer offers a group of stores, a disabled one or a transit warehouse.
- **What a *Qty* of 0 means** stands over the items too: all of the aged units, or as many as the suggested store has room for when the transfer goes there.
- **To update a copy:** take `manifest.json`; the service does not change. No new right. The review's workflow changes (the condition on both *Propose* steps), so on release 26.12.0 steps the retailer added to it are written over: add them again. From 27.1.0 the retailer's own workflow stays: put the new condition on its *Propose* steps by hand, `[l for l in doc.lines if l.treatment]`, or a transfer with no store hides *Propose* as before.

**0.6.0:**

- A new report, *Aged stock, decided*: what was decided over the reviews already made, with its worth. (For some hours on December 25 it was filtered on *Treatment*, and its exported file could have an undecided line in place of a decided one: take `manifest.json` again if you copied it then.)
- A notice to the owner of a transfer whose draft still waits the day after it was made.
- *To store* and *Sold there* stand beside *Qty* in *Aged stock in all stores*, before *Value*. *Sold there* is what the *Suggested store* sold, as before.
- **Review date** becomes the day of the approval once a review is approved. Until now it stayed at the day the review was made. Every site you serve gets this from the service, updated or not.
- **To update a copy:** take `service/app.py` and `manifest.json`. No new right and no new field, and neither workflow changes, so the retailer's own steps stay. A retailer who saved a copy of a report keeps it as saved.

### 0.5.1

- An item split over two or more lines in a *Draft* review keeps every decision at the nightly refresh. Until now it kept one line for each item: *Mark down 1* and *Keep 1* of two came back as *Keep 1*. No stock moved wrongly; a decision was lost.
- On a split item, a line with *Qty* at 0 is for what the other lines leave. Until now it was for all of the old stock. Sent back, the figures the app wrote on a split item are 0 again too.
- Two transfers or write-offs of one item in one review never draft more than the store has.
- **To update a copy:** take `ags.py` and `service/app.py`. The manifest does not change, so every site you serve has this once your service is at this version, updated or not. A site still on 0.1.0 keeps every line; what a 0 stands for needs 0.2.0.

### 0.5.0

- A finished transfer says what the receiving store sold of the item since it arrived, a finished markdown what the store sold since it was done: **Since then**, **Sold since** and **Counted from** on the action.
- A new report, *Aged stock, sold since*, lists them.
- **To update a copy:** take `ags.py`, `service/app.py` and `manifest.json` together. The service still serves the sites on 0.4.0 and before, which show nothing new. No new right is asked, and neither workflow changes, so the retailer's own steps stay. Steps finished in the last 90 days are counted within a quarter of an hour of the update; one finished before that says nothing. A markdown finished before the update counts from the last time its action was saved, which is when it was marked done, unless you have a step after *Done*.

### 0.4.0

- **Cancel** stops the goods: the item comes off its draft within a quarter of an hour, and a draft with nothing else on it says that it is to be deleted. Until now the item stayed on the draft, and only the action said to take it off. A site not updated gets this too, once the service is at this version, with the words in the draft's *Remarks*.
- A transfer is owned by whoever approved the review, so its to-do and the overdue e-mail reach head office, who submits it. The action says who approved it.
- The list of actions shows *To store*, and a draft's heading names its stores.
- An action is ticked *Late* the day after its act-by date: filter the list on it.
- A review lists its actions at the top and counts those still open. An approved review's lines are read only.
- A line's note reaches the action and its to-do.
- A move changed to a markdown no longer names a store.
- A review left proposed since yesterday rings the approvers' bell.
- **Send back** asks for a reason.
- **To update a copy:** take `ags.py`, `service/app.py` and `manifest.json` together. The service still serves the sites on 0.3.2 and before. No new right is asked; the update asks for consent all the same, since a notice now goes to a role. Neither workflow changes, so the retailer's own steps stay. A retailer who lets another role send a review back at *Proposed* gives that role **Only Allow Edit For** on that state, or it cannot write the reason. Transfers already open keep the owner they have, and follow the store's reviewer as before. An action cancelled before the update has let go of its draft already: take its item off by hand, as its own note says. A review that was sent back with no reason gets the words *Head office gave no reason.*, or the site would refuse the store's next save.

### 0.3.2

- An app that was removed and installed again: the to-dos of the records that went no longer stop the pass. The site refuses a change to them.

### 0.3.1

- An updated site shows the same form as a new one. Release 26.12.0 keeps a property that an update leaves out and puts new fields after the old ones, so the manifest writes `"in_list_view": 0` out, and *Value*, *Company* and *Currency* stand below the lines. The code did not change.

### 0.3.0

- *Aged stock in all stores*, a report of every store's lines, and *Aged stock value*, what they come to for each company, by treatment.
- Each line says what it is worth at the store's shelf price, what the store itself sold, the weeks its stock lasts, and the day the suggested store last sold the item.
- What is left of a part move or a part write-off is listed the next night, on a site not updated too, once the service is at this version. Until now the whole item was left off for as long as the step was open, and for 30 days after.
- A second draft of the same stock takes only what the first leaves.
- The store's page fits a normal window, with every column head whole. Three labels are shorter: *Aged* (was *Older than the group's days*), *Room* (*Could send*) and *Qty* (*Quantity*). *Stock here*, *Oldest unit (days)* and *Sold there* are in the row's own window and in the report.
- The first night on a new site makes every store's review. Up to five of twelve were refused, and came a night later, because the site makes a record type's number series with its first record.
- **To update a copy:** take `ags.py`, `service/app.py` and `manifest.json` together. The service still serves a site on 0.2.0 or 0.1.0. The update asks for consent once: the app's role gains *Read* on Item Price. Neither workflow changes, so the retailer's own steps stay. The new figures come the first night after the update, within a quarter of an hour on a review that was proposed, and once it is proposed again on one that was sent back.

### 0.2.0

- Each old item suggests a store that sells it, with what it sold there and how many more it could take; one store's room is given out once over the whole chain. *Quantity* left at 0 sends that many, or all of the old stock to a store you name yourself.
- A draft is for no more than the store still has on the day it is made; the to-do and the overdue e-mail say to check the shelf before submitting it.
- A step with a draft is finished by submitting the draft: **Done** is offered on the others. A cancelled step lets go of its draft, so the draft can be deleted; so does a step whose item was taken off the draft before it was submitted.
- The daily review no longer writes over a manager who is saving at that moment.
- A review or a step waiting at a state the retailer added is left there: no second review is made of the same stock, and one step the site refuses no longer stops the pass.
- With several retailers, each has its share of a run's time.
- The app is called *Aged stock*; its two roles have plain names.
- **To update a copy:** take `ags.py`, `service/app.py` and `manifest.json` together. The service still serves a site on 0.1.0, whose reviews it makes as before. The update asks for consent once: the app's role gains *Read* on POS Profile, Stock Ledger Entry and Bin. Both workflows change, so on release 26.12.0 steps the retailer added are written over (from 27.1.0 they are kept): add them again. The first night after the update clears the quantities 0.1.0 wrote itself on lines not decided, and on a *Transfer* of all the old stock; a figure somebody typed stays. A review proposed or sent back on the day of the update keeps its full quantities.

### 0.1.0

- First version in the kit: a daily review per store from *Stock Ageing* (the quantity past the item group's days), the store's proposal and head office's approval in a workflow, an action per approved step with an owner, a to-do, drafted stock entries for transfers and write-offs, and an overdue e-mail.
