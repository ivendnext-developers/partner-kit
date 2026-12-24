# Returned goods checked and sent on

List the goods in a returns store with the return each came from, record what was found, and draft the stock entries that send them on. Sample: [S88](../samples/s88_returned_goods/README.md).

The till puts returned goods in a store its POS Profile names, and *Stock Ageing* shows what waits there. Nothing in iVendNext puts the return and the customer's reason beside the piece, keeps what the check found, or moves many pieces in one press. This app does. For a store with a few returns a week, two fields and a saved report are enough ([how](../needs/stock/returns-store-checked-and-sent-on.md)).

**Who needs a licence** for *Returned goods check*: the app itself needs none. Its people: a Desk user for each person who checks returned goods or submits the stock entries. Cashiers need none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Make a sheet record type, one open for each returns store, with a row a piece. Name it by its store and a number (`format:{store} {sheet_number}`), so the site refuses a second one.
2. Add one field to Stock Entry that links to the sheet, with `no_copy` and `search_index`: **Duplicate** leaves it out, **Amend** keeps it, and every look-up has an index.
3. Take the count from the stock, and only the detail from the till (below).
4. Give the sheet two buttons, each with a service of its own. **Refresh list** brings it up to date; **Send on** checks, takes the workflow's step, then drafts.
5. Draft, never submit: give your app's role *Read* and *Create* on Stock Entry and nothing more. A person submits, and the site checks the stock then.
6. Finish in a 5-minute pass what a press left: a draft whose answer was lost, a store with no open sheet.

## The sheet

![A returns store's sheet on our test bench: each piece with its serial number or lot, the reason the cashier picked, an outcome and a finding](../samples/s88_returned_goods/screenshots/01_sheet.png)

A person changes five things on a row: the quantity, the outcome, the finding, where it goes, and a note. The return and the stock entry are plain text, never links: a link to the draft would stop the person from deleting it.

## Count from the stock

> pieces on the sheet = what the store holds − what waits to leave it

*What it holds* is the item's *Bin*, the serial numbers in that store, or the site's own lot read with `for_stock_levels`, which includes expired and recalled lots. That read names the lot and not its item, so ask *Batch* for the item. *What waits to leave* is the lines of draft stock entries that name one of your sheets, read from the drafts themselves: a draft lowered by hand, deleted, or canceled and amended then counts as it stands now.

Read in one order: sheets, drafts, stock. A change between two reads then leaves the list short, never long, until the next refresh.

## Find the return

Read the till's lines **by item**, with the store and the mode as filters: the item has an index, the store has none.

| Read | What to take from it |
|---|---|
| **POS Invoice Item**, mode *Sale Return* or *Item Return* | the return, the quantity in the stock unit, the serial number and lot. An *Item Return* has no *Is Return* tick, so go by the line's mode |
| **Packed Item** | the parts of a returned set. **A part's own store is the till's, even when the set went into the returns store:** take the store, the mode and the reason from its set's line (`parent_detail_docname`) |
| **Serial and Batch Bundle** | the serial numbers and lots of a line that names only a bundle |
| **POS Invoice** | the date, and whether the stock has posted: `custom_consolidated_credit_note` for a return with a receipt, `consolidated_invoice` for one without |
| `custom_reasons` on it | one reason for a whole *Sale Return*; one a line for an *Item Return*, where `item_row_reference` **counts from 0** and the lines count from 1 |

Leave out a line whose sale line has the mode *FulFillment* and was never handed over: its refund brought no goods in.

On our test bench, among a million till sales, this read took under a second for 20 items, 2 to 5 for 100 and 5 to 10 for 500. A press waits 10 seconds at most. So the press looks for 2.5 seconds, lists what it could not name all the same, and the next pass adds the return.

The site can round a weight as it posts: 0.345 kg came back and the store held 0.35. Put such a crumb on the same row, or the person sees a second row of 0.005.

## Send on without drafting twice

1. Check every decided row first. If one cannot go, change nothing and name it.
2. Write a hidden mark, then take the step to *Sent on* with the time in the same save. The workflow's condition looks for the mark and for your app's user as the last saver, so **Actions** offers the step to nobody, the administrator included.
3. Draft one entry a destination. Before each, look for one of that sheet to that store, in any state, **that your app's user made**: a person can add an entry to the sheet too, with the **+** beside *Stock Entry*. Make the store's next sheet once every draft has answered: a draft whose answer was lost would count twice, and take a like piece off the list.
4. **No answer is not a refusal.** After a timeout the site may still have made the entry. Leave the row without a result, and let the pass look again once the press and the site's slow insert are surely over: ten minutes.
5. When the site refuses an entry, put its own words on the row and give the piece back to the person, with what they found, but not with where it was going: another outcome would send it there.

## When the customer's administrator changes it

The service never lists the open states. A sheet with no *Sent at* is the store's open one, whatever its state, and it is brought up to date in *Open* only; one with a *Sent at* is finished, whatever comes after. So a retailer can add *Manager checked* before *Sent on* or a state after it. At a step of theirs, **Send on** says that their own step comes first and writes nothing. Allow the action into their step to whoever approves, not to the checker: **Send on** works at that step for everyone who holds the button. Give their step a way back to *Open*, or a sheet with a row that cannot go is stuck. [More on changed workflows](approvals.md#when-the-customers-administrator-changes-it).

## Limits

- The reason is there only where the retailer ticked **Sale Return** and **Item Return** under *Reason Code Required* on Retail Setting. Both are off at first.
- The app submits nothing, so the stock is right only once somebody has submitted. Show them how many wait: a number card on Stock Entry with your field set and *docstatus* 0.
- A stock entry typed by hand with no sheet on it does not count as waiting, until it is submitted.
- When a stock entry is made, the site's answer holds each item's cost. Say so in the consent, and keep only the number.
- From release 27.1.0 only what the cashier marks *Not for sale* goes to the returns store, unless the till's profile starts every return that way. A retailer who updates sees the list run dry: say it on the sheet.
- An item ticked *Returnable container* (from 27.1.0) comes back in numbers. Give it one row, not one a return.

## Make it your own

The prefix is a setting (`RGC_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually changes the outcomes and findings, adds a photo, or writes the supplier's return as well.
