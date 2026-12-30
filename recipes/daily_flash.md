# Daily flash report

A daily flash report shows yesterday's sales against the target and against last year, and finance approves it before anyone receives it. This recipe builds the flash as one record for each company and day. A hosted service makes the record on a schedule. Finance approves it through an iVendNext workflow, and an iVendNext notification mails it with the record's print attached. **Reference implementation:** `samples/s68_daily_flash/`.

**Doors it uses:**

- a Desk button (the Desk action extension point, a published way to add a button to a Desk record);
- a hosted service that runs on a schedule;
- the sums that the record API works out;
- a report run through `run_report`;
- a manifest (a file of data, not code, that adds record types and settings to the retailer's iVendNext) with the app's four record types, six tables inside the flash, a workflow, a save rule, two print formats, one notification and three reports.

It adds nothing to the till.

**Who meets it:** finance every morning (it reads, and approves); management every morning (it receives the mail); whoever sets the targets, once a month or a year; a store or area manager each week, where the doors are counted.

**Who needs a licence** for *Daily flash report*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record types, the workflow, the role *PP FLS Reader*, a separate user for the app, and the button, and gives the app's role the Tender Collection Report and its reads.
2. **Give *PP FLS Reader*** to the people who receive the approved flash: each needs a user on the site, with an e-mail address.
3. **Import the targets** (below).
4. **Each morning**, open yesterday's flash and approve it, as an Accounts Manager who also has Accounts User: with Accounts Manager alone, Desk cannot show the stores (warehouses) and answers *Insufficient Permission for Warehouse* on a target.

## The flash

![The day on a flash, on a demo site: the sales before tax, the till and the invoices, the takings, the target and last year](../samples/s68_daily_flash/screenshots/01_flash.png)


Each *PP FLS Report* covers one company and one day, and is named by them. Every morning the service makes yesterday's flash for each company that sold, in its first state, *Draft*. A day on which the whole company was shut has a flash too, when it sold on last year's same weekday (`shut_days`): without it, the week and the month lose that day's last year and read too high. Every hour it works out each draft of the last four days again. The *Work out again* button does the same for one flash at once. The service writes, in one save:

- the day's **sales before tax**, the **till** against the **invoices** (a till order counts here once, on the day it is handed over or the back office bills it), the **takings** of every tender, and how many **stores** sold;
- **by store:** sales, target and the share of it, last year and the change on it, *like-for-like* (sold on both days), the till and the invoices;
- **tills not closed:** each till day (named by its POS Terminal, else its POS Profile) still open, or closed with its closing queued or failed, with its store, cashier and when it opened;
- **customers named:** how many of each cashier's till sales, and each store's, named a customer rather than the till's or the store's cash customer (refunds are not counted), and the share;
- **till use by hour:** each store's sales and refunds in each quarter of each hour, with how many tills rang them, for planning the checkouts' staff;
- **by till** (each POS Terminal, else its POS Profile), and **by store and tender** (what the tills kept, the change given off);
- a **summary** in one paragraph, which the mail carries.

![By store, tills not closed and by till on a demo site: two airport stores against target and last year, one till still open](../samples/s68_daily_flash/screenshots/02_stores.png)

![Customers named by store and cashier: sales rung, sales with a customer, and the share](../samples/s68_daily_flash/screenshots/04_customers.png)

![Till use by hour: each store's sales and refunds in each quarter of the hour, and how many tills rang them](../samples/s68_daily_flash/screenshots/05_till_use.png)

The service does not write a flash again when nothing has changed. When an Accounts Manager clicks **Approve**, a save rule locks the figures. The notification then mails the summary and the print, as a PDF, to everyone who has *PP FLS Reader*. An Accounts Manager can click **Reopen**. The workflow marks the flash at both steps (`finished_as`), so the next work-out raises its *Version* by one, and **Approve** sends that version. The earlier figures stay in the record's history, because the record type tracks its changes. The earlier mail and its PDF stay on the record.

![The approved flash's PDF, as the readers receive it: version 2 after a reopen](../samples/s68_daily_flash/screenshots/03_print.png)

## Targets

Each *PP FLS Target* is one store and day. It has the store (a warehouse), the day and the target sales before tax. A store has one target for a day: a [save rule](save_rules.md) in the manifest (`unique_across`) refuses a second, whether it is typed, imported or sent through the API. The name is no such guard: it holds the day as it was typed, and a day from a sheet with real dates reads *2027-06-10 00:00:00*.

Import the targets with Desk's **Data Import** (*Insert new records*), one row for each store and day. It opens for a System Manager, or for a person in finance who has the role *PP FLS Target Import* beside *Accounts User*. That role sees every import on the site, so give it to the one or two people who load the targets. A row that names a store the site does not have stops the import before any row is written. To change targets you have already imported, export them with their *ID*, edit the amounts, and import the file with *Update existing records*.

**A site from before 0.10 may already have two targets for a day,** one from a sheet and one from a text file or the form, and they used to be added up. Now the one changed last counts, and the flash and *PP FLS Period* name the store and the day. Nothing is deleted for the retailer. Note the days, since they are no longer named once a single target is left. An Accounts Manager deletes the wrong target in *PP FLS Target*; then someone presses **Work out again** on each approved flash of those days, and on each one older than four days (reopen an approved one first), because those keep the target they were worked out with. Until the wrong one is deleted, an import with *Update existing records* that carries the *Day* column is refused for that store and day.

A store with no target shows no share of a target in the mail and the print (its form shows 0%, with *No target* beside it). The flash works out the share from the stores that have a target. In a retailer's first year on iVendNext, the same row may carry *Last year's sales before tax* from the old system. The flash uses that figure where iVendNext has no sales for that store on last year's weekday.

## Store visitors

A store sold less this week. Were there fewer visitors, or did fewer of them buy? *PP FLS Store Visitors* is one record for each store and day: the visitors by hour, how many **bought**, the **share who bought**, and the share over the **last seven days**. The flash itself is not touched: finance approves it, and a door counter should not hold it up.

The counter's system writes a day in one call, with the API key of a user that has the role *PP FLS Visitor Counter* and no other:

```text
POST /api/resource/PP FLS Store Visitors
{"store": "Harbour Mall - AR", "day": "2026-12-22", "hours": [{"hour": 9, "visitors": 41}, {"hour": 10, "visitors": 63}]}
```

- `store` is the warehouse the store's tills sell from. An `hour` is 0 to 23, on the store's own clock: 9 is 09:00 to 09:59.
- **A second call for the same day is refused** (409). To correct a day, or to send it hour by hour, change the same record: `PUT /api/resource/PP FLS Store Visitors/<store>-<day>` **with all the day's hours each time**, because the new hours take the place of the old.
- **A day that someone loaded from a sheet has another name,** so the first call for it is refused too (417, *This store already has a count for this day*). Read its name with the same key, `GET /api/resource/PP FLS Store Visitors` with `filters` on `store` and `day`, and change that record. Where there are two for the day, change the one made last (`creation`): it is the one that counts.
- **A store with two doors sends one total for each hour.** An hour that is there twice is not added up.
- The name in the address is URL-encoded, spaces too: take it from the answer to the first call. The counter's user cannot list your stores, and a store that does not exist is refused (417), so give the counter each store's exact name.
- Send only what was counted: an hour left out is left out of the share, sales and all.

With no link, someone who may use **Data Import** (as shipped, a System Manager) loads the counter's file (*Insert New Records*): the columns *Store*, *Day*, *Hour (Hours)* and *Visitors (Hours)*, one row for each hour, with the store and the day on the first row of each day alone. To correct a day already loaded, change it on its record. Where a site from before 0.10 has two counts for a day, the one made last counts; the other shows no share, and *Worth knowing* on both says so: an Accounts Manager deletes the wrong one.

Within the hour the pass fills in the rest. **Who bought** is counted when the visitor was in the store: a sale, or an order on the day it is placed. The flash counts an order when it is billed, which is right for money and wrong for a visit. Leave a closed day out: the cleaners would make it 0%. A share above 100% says to check the counter.

A manager reads the list with *PP FLS Visitor Reader*. A User Permission for their store, applied to *PP FLS Store Visitors*, keeps them to it. That role is not the flash's: *PP FLS Reader* is the flash's mailing list, for the whole company.

## Sales against target

*PP FLS Period* adds up the flashes for a week, a month or a season. It is a planner's Monday page: which stores are behind, by how much in money, worst first, and where the period ends if nothing changes. For each store it has the area (the group it sits in, in the warehouse tree), **behind or ahead** (the sales of the days that had a target, less those targets), the share, **at this rate** (the whole target times that share), its **last two weeks**, last year, and what is still to sell. For the company it adds the **same stores** on last year, and how far ahead of or behind its target the period ends. **Print** gives it on one page for a chain of about 30 stores, with the areas added up; the report *PP FLS Stores against target* lists every store of every month and season, to sort and export. The app makes each week's and each month's record once it has a flash and a target. For a season, make a record with its name and two dates.

The figures are the flashes' own as they stand, approved or not yet, up to yesterday. Load the targets before the month starts: a flash keeps the target it was worked out with. The share compares the sales of the days that had a target with those targets, and a store with no target shows none. Finance opens it (*Accounts User*, *Accounts Manager*), and so does whoever has *PP FLS Reader*, which also mails them the approved flash.

**Which stores are getting worse?** *Last two weeks* on each line is the store's share of target in the last two whole weeks, the older first: *82.7%, then 74.8%*. They are the weeks that ended by yesterday or, once the period is over, by its last day, so on the 3rd of a month both began the month before. The line at the top names the two weeks. A week with no target for the store, or that the app holds no record of (it has a week only once it has a flash with a target from it), reads *none*, and a store shut with its targets left in reads low.

**One bad week, or the season?** The report *PP FLS Stores week by week* lists every store of every week, the newest first: type the store under the *Store* heading and its weeks stand in a row. That box looks through the 2,500 lines the report has loaded, the newest first: eight weeks of some 300 stores. The first line is most often a week still running: *Days with a flash* says how many days it has, so read its share, not its money, against the weeks before. To go further back, press **Filter** and choose *Store*, *Like* and the store's name. Choose *Month* under *Kind* to read its months the same way. *Export* there gives every store: keep yours in the spreadsheet.

![One store's weeks in a row, on a test site: 93% of its target in November, falling to 65% by the week of 21 December](../samples/s68_daily_flash/screenshots/06_weeks.png)

**One month in a file.** In *PP FLS Stores against target*, type the month in the **Period** box above the list, not in the one under the heading: *Export* reads the first and leaves out the second. The file is in no order, so sort it by *Behind or ahead* in the spreadsheet.

A week starts on the **First Day of the Week** in System Settings, which iVendNext sets to Sunday: check it before the first pass. That pass makes the week of yesterday and the seven before it. If the setting changes later, the weeks already made stay, and the app makes none over them: after the next pass, delete them (an Accounts Manager may) and it makes the last eight again within the hour. Until then, up to six days are in no week.

**The same stores** are the flashes' like-for-like lines, so a store counts on each day it sold both this year and last. A day it was shut counts on neither side.

**A store that was shut** still has its targets, so it reads further behind than it trades. Finance sets the target of each shut day to 0 and works that day out again (an approved flash is reopened first, and mailed again once approved). Do not delete the row: it may hold last year's sales. The whole target goes down by the same amounts. A day the whole company was shut is the same: its flash is there by itself when the company sold a year before.

## Store notes

*What are we doing about each store behind its target, and what did we say last Monday?* A planner opens the period, presses **+** beside *Store note*, chooses the store and writes the note: the period is filled in already. Within the hour the pass adds two figures; until then the note shows none:

- **Then:** how far the store was behind or ahead of its target when the note was written, its share, and the last day those sales count. It never changes.
- **Now:** the same figure as the period stands. It moves with the period, until 7 days after a week ends and 35 days after a month or a season does.

So the Monday after, the list reads *Brattleboro, 24,535 behind then, 25,243 behind now* beside what was said. Its writer ticks **Done** on a note once it is done, and the print says so; *Now* goes on moving, so you see whether it worked. For the notes still to do, press **Filter** and choose *Done*, *No*. *Store and its notes* opens one store: its notes on every week, month and season in a row. The period's **Print** has each note under its store's line at once, without waiting for the pass: it is the page for the trade meeting.

Write on the month or the season to see the store move: a week that is over moves only when one of its flashes does.

![A printed month on a test site: each store's line, the furthest behind first, with its last two weeks, and its notes under it: the date, who wrote it, how far behind the store was then, and one that is done](../samples/s68_daily_flash/screenshots/07_notes.png)

Anyone who reads the period may write a note. Only its writer changes it or hands it on, and only its writer or an administrator deletes it. Two people may each write one on the same store. The planner's role reads none of the retailer's own records, the warehouses included, so the app keeps the list of stores to choose from. A person with a **User Permission** for one store reads that store's notes alone, in the list and on the print.

A note stays when its month ends. Desk refuses to delete a period that has notes, and names the note. To change the weeks' first day, change the setting, wait for the next pass, then delete the old weeks: their notes stay, with the week's name and figures.

**If your app keeps what a person wrote beside a figure that moves,** do as `service/app.py` `file_notes` does: give the note a record of its own, never a field on a line your service writes again, and copy the figure before you work it out again.

## Limits

- **Last year** is the same weekday 52 weeks back. From release 27.1.0 the months are the periods of the retailer's *Retail Trading Calendar*, where one is kept (`calendar` in `service/app.py`); its same day last year is 52 weeks back too.
- **The day** is the site's: its time zone.
- **An order delivered by the back office and not billed yet** is not in the flash: it counts on the day of its invoice.
- **An opening invoice** is no sale, this year or last: it brings over what a customer owed in the old system.
- **The invoices' store** is their *Set Source Warehouse*, or that of the invoice a credit note names; an invoice with neither is under *No store*.
- **A share is text**, so that an empty one is not 0%: a list sorts 9.5% above 41.2%. To rank stores, sort *Behind or ahead*.
- **At this rate is arithmetic, not a forecast:** it knows nothing of the days to come but their targets. Where only part of a season's targets are loaded, it ends that part.
- **A note is not a task:** it has no due date and reminds nobody. Its writer hands it on with Desk's **Assign**, which takes a date and lets that person open the note, with no role of this app's.
- **One currency:** every figure is the company's; a flash is per company.
- The approval is not refused while a till is not closed: finance decides; the summary says how many were not.

## Technical notes

- **Sums, not lines:** the till's totals come from `GET /api/resource/POS Invoice` with `fields` `sum(base_net_total) as net`, `sum(base_total_taxes_and_charges) as tax`, `sum(base_grand_total) as gross`, `count(name) as count` with `custom_pos_terminal as terminal` and `group_by` `pos_profile, custom_pos_terminal` (a till is its terminal, else its profile), leaving out a sale with nothing sold (`base_net_total` 0) and every order, hand-over and quotation (`["transaction_mode", "not in", ["Order", "Delivery", "Quotation"]]`: what an order sold is on its Sales Invoice, [the event feed recipe, section 4](event_feed.md#4-the-published-labels)); the invoices' from Sales Invoice with `is_consolidated` 0 and `is_opening` not *Yes* (an opening invoice is a balance brought from the old system, sold there), and `group_by` `set_warehouse, return_against.set_warehouse` (a credit note has no store of its own). One read each, for the day and for last year.
- **The engine's report:** `POST /api/method/ivendnext_mpos.api.v1.run_report` with `report_name` *Tender Collection Report* and `filters` `{"report_by": "POS", "from_date", "to_date", …}` (every filter sent, blank as `""`), and `ignore_prepared_report` 1: iVendNext moves the report to the background after one run of over 15 seconds, and it then answers no rows without it. The report refuses a user that lacks a look-up on a filter's record type (417), so the app's role has *Select* on Mode of Payment and User. See [reports](shop_reports.md).
- **The closed-till check** reads POS Opening Entry (with `custom_shift_start_on_terminal`, the till day's terminal, which a suspend or a closing leaves in place) and POS Closing Entry: a till that never closed has no closing, and a closing's merge leaves its till day *Open* until it works, so a closing still *Queued* or *Failed*, of any day, is read first.
- **One sale a row, counted:** `GET /api/resource/POS Invoice` with `fields` `pos_profile as till`, `custom_pos_terminal as terminal`, `owner as cashier`, `customer`, `posting_time`, `is_return` and the sums' own filters, no `group_by`. The cash customers are a store's `custom_cash_customer` and the `customer` of each POS Profile of that store; a till is the sale's `custom_pos_terminal`, else its POS Profile; an hour is on the store's own clock (`custom_mpos_time_zone`, else the site's); read with `fields` `["*"]` on Warehouse: naming a field a site's record type lacks is refused with 417, the wildcard never is. The service writes only counts.
- **Which counts to work out:** the pass lists the records whose `modified_by` is not its own user (`GET /api/method/ivendnext_mpos.api.v1.get_logged_user`), the oldest first, and the last four days' again. Each save sends the record's `modified`: a count that arrived meanwhile is refused with 417 (`TimestampMismatchError`) and taken by the next pass.
- **A percentage that may be empty is text.** Desk shows an empty number as 0, and a day nobody has read yet is not 0%. Put a number that ranks beside it: here the money behind or ahead.
- **A version that adds figures to a record the service writes every hour** must know a site that has not updated yet: that site drops the new fields, so the record would differ and be saved again each hour. A record read on its own leaves out an empty text field but holds a number as 0, so the service looks for one of the new **number** fields (`periods.changed`). A list read with `["*"]` returns every field the site has, empty ones too, so there the field's name alone tells (`make_weeks` waits for it). A new text field that is never written empty (*None*, where there is nothing to say) also tells which records were worked out before it, so each is worked out once more and not every hour.
- **A new field lands at the end of the form when a site updates.** A property setter `field_order` on the app's own record type puts it where a new install has it.
- **A right on Desk's Data Import** is a `role_rights` entry for a role of the app's own (`read`, `write`, `create`); the same role has `import` on the record type. The page opens for a System Manager alone without it.
- **The change given:** since release 26.12.0 the report counts cash less the change, so take nothing off yourself.
- **What it sends outside:** nothing to anyone else. The service reads the site as the app's user: totals, and each till sale's till, cashier, customer and time, which it only counts. It writes only the app's own records. The mail goes from the retailer's site to the retailer's people.
