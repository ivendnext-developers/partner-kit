# Aged stock

Let each store decide what to do with its old stock, have head office approve it, and follow each step to its end. Sample: [S75](../samples/s75_aged_stock/README.md).

iVendNext's *Stock Ageing* report shows how old each store's stock is, but nothing records what the store will do about it, who approved it, or whether it was done, or which store could still sell it. This app reads the report for each store, keeps the store's decision on a record of its own, and follows it.

**Who needs a licence** for *Aged stock*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Add a field on Item Group for the days after which stock counts as aged (a group below takes the nearest figure above it: read the groups' `lft` and `rgt`), and one on Warehouse for the store's reviewer.
2. Make a *Review* record type with a child table of lines (item, stock, the quantity past the age, the oldest unit's age, the treatment, the quantity, the store a transfer goes to, the act-by date), and a workflow: the store's *Propose*, head office's *Approve* and *Send back*. A step's condition can read the review's own lines, for example that one of them has a treatment. A condition hides the button without a word, so keep it for what your form already says; for what a person forgets on a line, such as a transfer with no store, let the step be taken and refuse it in words with a [save rule](save_rules.md) on the lines (`required_when`, with `parent.workflow_state` among its conditions). Give *To store* `ignore_user_permissions`, so a store-fenced user can name another store.
3. Each day, at an hour before the stores open on the site's own clock (a schedule every hour that works only at that hour), run *Stock Ageing* as your app's user (`ivendnext_mpos.api.v1.run_report` with [`ignore_prepared_report`](shop_reports.md#1-run-a-report), and the right to run it in `role_rights`), for one store at a time and once for each distinct number of days, with that number as the report's one age boundary: its `range2` column is then the quantity older than it. Run it on the site's own date (its time zone), or stock booked since is left out.
4. Keep one open review per store: refresh a draft one with the day's figures and keep the store's decisions; leave a proposed one alone. Desk's **Duplicate row** lets a person split an item over two lines, so match the old lines to the day's items as a list for each item, never as one line for each (`refresh` in `ags.py`): a refresh keyed on the item alone keeps the last line and loses the others. Then share the item's stock out over its lines (`parts`), and never write your own figure over a 0 in a draft: tomorrow you could not tell it from one somebody typed.
5. Suggest a store that sells each item (the next section), before you write the day's reviews.
6. When a review is approved, make one *Action* per line that needs doing, with the line's note, an owner and a to-do, and draft the stock entries a person submits: a Material Transfer per destination store, with both stores in its heading (`from_warehouse`, `to_warehouse`), a Material Issue for the write-offs. Give a transfer to whoever approved it (the review's `modified_by` when your pass finds it approved: write nothing on it before its actions are all made), because head office submits it; give the rest to the store. Read the store's stock first and draft no more than is there, less what customers have ordered (**Reserved Qty** on the stock record, `reserved_qty`): a site that allows negative stock refuses nothing when the draft is submitted. Take the ordered units off the review's lines too, or a store is asked to send away what a customer will collect. A review can wait for weeks, so give a line whose act-by date has passed at the approval a new one: otherwise its action is late at once, and a notification *Days After* that date never goes. An action is done when its draft is submitted with the action's item still on it, or, with no draft, when its owner closes the to-do. Whoever checks the shelf may take an item off the draft: let that action go of the draft, so its owner can finish or cancel it.
7. Approving is not sending: a notification *Days After* the action's `creation` rings its owner's bell the next day while the draft still waits. Another, *Days After* the act-by date, e-mails the owner of an action still open. Tick a *Late* field on it in the same pass, so that head office can filter and count.
8. When an action is cancelled, take its item off the draft (the next section).

## Suggest a store that sells it

Each store's review is worked out from its own stock, so suggesting the best store line by line gives one store's room away many times: ten stores with the same slow shirt would each send twelve to the one that sold twelve. Work out every store's old items first, then share.

1. **Units sold:** one read of *Stock Ledger Entry* for all the day's items, summed by the site: `fields` `["item_code", "warehouse", "sum(actual_qty) as moved"]` with `group_by` `item_code, warehouse`, for *Sales Invoice* and *Delivery Note*, not cancelled, since the days you count. A till sale, a return, a set's parts and an order handed over later each reach it once, when the goods move. Count over the item group's own days, at most 90: four weeks is too short for goods that are slow by nature.
2. **What the store has and expects:** *Bin* (`actual_qty`, `indented_qty`, `ordered_qty`), and its maximum from the item's *Item Reorder* rows, read through *Item*: `` `tabItem Reorder`.custom_mpos_max_stock_level as most ``.
3. **Which places are stores:** the warehouses of the POS Profiles that are not disabled, of the sender's company. A warehouse that ships web orders sells the most of everything, and an entry between two companies is refused when it is submitted.
4. **Share once** (`ags.py` `share`): the oldest stock first, each line to the store that sold the most of those with room left. A store that sells what it has itself sends none: otherwise two stores with a remainder each are told to swap them. Take off what is promised already: your own open transfers and the lines marked *Transfer*, since a draft stock entry is in none of the site's figures.
5. Names go in short batches (100 at most, and under 2,400 bytes in the address): a site refuses a request line over 4,094 bytes.

Leave *Qty* at 0 on a new line (Desk shows an empty number as 0) and say in its help what 0 means. Had it come filled with all of the old stock, one tap on *Transfer* would send sixty to a store that could take twelve. Write the store and the figure in once the review is proposed, so whoever approves reads what will go, and take the figure out again when it is sent back, or a line changed to *Write off* would write off twelve of the sixty.

## What it is worth

A planner decides by money: one sprinkler is not worth its carton. Add the worth to each line, from the store's own shelf price.

1. **Which list:** the warehouse's *Selling Price List* (`custom_selling_price_list`), which the site gives the store's POS Profiles; where every profile sells from another list, that one.
2. **Which price:** read *Item Price* by item, in short batches, with `customer`, `supplier` and `batch_no` *not set*, so nobody's own price leaves the site. Ask for `packing_unit`, `valid_from` and `valid_upto`, and take the row the till would (`price_of`): in force today, in the item's stock unit, the newest *Valid From* first, passing over one whose *Packing Unit* the quantity does not fit.
3. **No price is not a price of 0:** say why the value is 0 in a field of its own.
4. **Value it again when it changes.** A person changes the quantity on the form, and no code of yours runs there: on each pass, find the proposed reviews' lines whose value is no longer the price times the quantity, and write only those reviews. Leave one alone that was saved in the last ten minutes: a person who is still typing on it would be refused the next save. A review approved in between is valued as its actions are made.
5. **Add up by company and currency,** never over all of them. The site does it in one read: `` sum(`tabPP AGS Line`.value) as worth `` with `group_by` company, currency and treatment. A report's own total row adds two currencies together, and only the rows on screen. Add up only the reviews whose actions are not made yet: what is left of a decided one is listed again in the store's next review, and would count twice.

## One list of every store

A report over the review's lines (`"columns": ["store", "lines.item_name", …]` in the manifest) is the list head office works from. Filter it on the mark your service sets once a review's actions are made (`actions_made` is 0), so it holds what still waits: a filter on dates would lose a review that a store left waiting. Put the review's `currency` among the columns, or every amount shows in the site's own.

A second report over the same lines is the list of what was decided: the same table with `actions_made` at 1, the newest review first. Filter such a report on the parent record's own fields only. On release 26.12.0, Desk's **Export** sends the parents' names, not a filter on a line: the file then has as many lines as the screen, and can have an undecided one in place of a decided one. Your service writes nothing for it, because an approved review keeps its lines and their worth. Do set the review's date to the day of the approval, in the save that marks its actions as made: dated the day it was made, a review that a store sat on for three weeks is missing from the list of this week's decisions. Two records that both have a field called `value` trip Desk's **Add Group**: *Value* there is the review's, added once for every line. Tell your reader to take *Value (Aged item)*.

## What a part move leaves

A store approves 6 of 18. Leave out the 6 and list the 12 again, by quantity: while the move is open, take it off the report's figure (the oldest units leave first); once its draft is submitted the stock is gone and the report already counts what is left. A markdown is different: the stock stays on the shelf until it sells, so leave the item off for a while. Two drafts can now hold the same stock, so before you make the second, take off what the first still holds.

## Did it work?

The Monday after, a planner asks what sold. The stock ledger answers with the right your app has already (`results` and `arrived` in `service/app.py`, `since_then` in `ags.py`).

1. **Count from the moment.** A transfer counts from the first ledger row of the item at the receiving store: `min(posting_datetime)` and `sum(actual_qty)` where `voucher_no` is the draft and `actual_qty` is above 0. A markdown has no document: count from the action's `modified` on the first pass that finds it done, and keep that moment in a field, because your own next save moves `modified`. Two of the three ways a company posts its till sales write them at the day's close, with the close's time: there the whole first day counts, so say it to whoever reads the figure.
2. **A transfer can arrive later, and in parts.** Sent through a transit warehouse, the draft's own rows are at that warehouse. The entries that receive it name the draft in `outgoing_stock_entry`: read those too, and count from the first. A clerk who cancels and amends it leaves a new entry with `amended_from`. A transfer finished with no document at all has nothing that says it arrived: don't write that it did.
3. **Then the sales:** `item_code`, `posting_datetime` and `sum(actual_qty) as moved` for one store at a time, *Sales Invoice* and *Delivery Note*, not cancelled, grouped by item and moment. Returns come off by themselves, an order is there once, when it is handed over, and an opening invoice is not there at all, since it moves no stock.
4. **Say it in words beside the number.** A number field cannot be empty in iVendNext: a transfer that arrived this morning reads 0, like one that nobody wanted. *Too early to say* until a whole day has passed, *Nothing has arrived there yet* before that. Put the figure first in the sentence, since a list cuts the end off.
5. **Write only what changed,** and stop after a while (90 days here). With the date in the sentence instead of *six days ago*, a step that sold nothing is not saved again every night.
6. **Say what it is:** all the store sold of the item since. Units are not marked by where they came from, so two transfers of one item to one store can count the same sale twice.

## When somebody cancels

A planner who takes **Cancel** tells the store that it is stopped, and the draft must agree before anyone submits it (`dropped` and `take_off` in `service/app.py`).

1. Read the draft whole, leave out every row of that item and store (whoever packs may have split it by batch or carton), and send the other rows back with `modified`: rows sent with their names alone come back empty, and `modified` keeps you from writing over a clerk who is saving. A clerk with the draft open is told to reload it before they can submit.
2. A stock entry with no rows cannot be saved, and an app that can delete stock entries asks for more than it needs. So when nothing else is on the draft, write *Cancelled: delete this draft* in a read-only field of your own on Stock Entry, shown only when it is filled.
3. Let the action go of the draft in both cases: a linked record cannot be deleted.
4. When the draft was submitted with the item on it, change nothing and say so on the action: the stock has moved.

## The review

The store manager opens the review from their to-do, picks a treatment per line and takes **Actions** → **Propose**. Head office takes **Approve**, or writes why in *Head office's note*, saves and takes **Send back**. Each action's to-do tells its owner what to do; a drafted stock entry is opened from the action, checked and submitted.

Two rules on the review, and where each belongs:

- **A reason to send back** is a [save rule](save_rules.md) in the manifest: `required_when` on the note, with the condition that `workflow_state` is *Sent back*. The site checks a step's save too, so the button is refused with your message. It asks for a note, not for a new one: say in the field's help to replace the last reason. At an update, first write a reason on the reviews already sent back without one: until then their stores cannot save them.
- **An approved review's lines stay as they were approved:** `read_only_depends_on` on the table, by the mark the workflow writes. On release 26.12.0 the save rule `locked_in_state` refuses everyone, your own service too, so there use it only where your service writes nothing after the approval. From release 27.1.0 the rule may name your service's role in `bypass_roles` ([chapter 7](../guide/07_manifests.md)), and then only your service still writes there.

## Limits

- What sold since a move or a markdown is in units, with no price and no comparison.
- It suggests a store for old stock only, never for best sellers that run low.
- The app never submits: a person submits each draft, and the site's own stock check applies then.
- The value is at the shelf price, never at cost: a store manager reads it too.
- A markdown is done the usual way; a supplier return needs its receipt and is not drafted.
- A store whose *Stock Ageing* takes longer than 55 seconds is not brought up to date that night.

## When the retailer changes the steps

Both workflows are the retailer's to change. A state of their own, *Area manager checked* for example, is one your service does not know, so S75 keeps to these rules:

- **A review is being decided until it is approved,** whatever its state is called (`deciding`): no second one is made of the same stock, and its transfers keep their room. The workflow writes `finished_as` at *Approved* and clears it at the steps before it, so a review moved on a moment after *Approve* still gets its actions (`approved`).
- **An action is open until it is *Done* or *Cancelled*** (`unfinished`), and stays finished in a state after them, by the same mark.
- **A step the site refuses leaves its record where it is, and the pass goes on** (`moved`: iVendNext answers 417 for a step it does not have, and for a state an update took away).
- **The app's own *Done* asks for a mark** (`checked_move`), so no person is offered it, the administrator included. The site reads a step's condition from the record as it was last saved, so the service saves the mark first and takes the step in a second save.

To add a check before *Approved*: search Desk for **Workflow** and open the one for *Aged stock review*. Under **Document States** add a row, type *Area manager checked* as its **State** and pick **Create a new Workflow State**, with *Aged stock approver* under **Only Allow Edit For** (head office writes its note there). Give the role that checks *Read* and *Write* on *Aged stock review* in **Role Permissions Manager**. Under **Transitions**:

1. Add a row from *Proposed*, **Approve** to *Area manager checked*, for the role that checks.
2. Add a row from *Proposed*, **Reject** to *Sent back*, for the same role. *Sent back* gives the store manager a new to-do; *Draft* would not.
3. On both of the app's own rows that start from *Proposed* (to *Approved* and to *Sent back*), change the **State** to *Area manager checked*. Left as it is, the first is a way round the check; without the second, head office could only approve.
4. Under **Document States**, on *Proposed*, change **Only Allow Edit For** to the role that checks: its *Reject* needs a reason in *Head office's note* too, saved first.

For *Aged stock action*: a row from *Open*, **Approve** to the check; a row from the check, **Reject** back to *Open*; and the **State** changed to the check on both rows that lead to *Done* (one is the app's own). For a state after *Approved*, *Done* or *Cancelled*, give it the same **Update Field** and **Update Value** as the state before it. Every step added before the app's last one leads on to it or back to *Sent back* (*Open* for an action): a review left anywhere else is still being decided, and its store gets no new one. Never rename or delete the app's own states and actions.

## Make it your own

The prefix is a setting (`AGS_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually adds a value threshold for a second approval, a drafted price change for markdowns, or a supplier return against its receipt.
