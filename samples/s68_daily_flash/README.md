# S68: Daily flash report (`pp_fls`)

This app makes a daily flash report: yesterday's sales against target, approved by finance first. A flash is a short report of yesterday's sales. A chain's head office reads one every morning: yesterday's sales by store against the day's target, last year and the like-for-like stores, with every till's close confirmed. Finance approves it before it reaches management. With this app, the flash is a record, **Daily flash**. iVendNext makes it by itself overnight for each company that sold. A day on which the whole company was shut, but sold a year before, has one too (0.9.2). It works the flash out again every hour for four days until finance approves it. A flash shows:

- sales before tax by store and till;
- the till's sales against the invoices: till orders, on the day they are handed over or billed, and invoices made in Desk or by a connector;
- takings by store and tender;
- each store against its **target** and its **last year** (the same weekday 52 weeks back);
- the **like-for-like** stores (those that sold on both days);
- every **till not closed**, named with its store and cashier;
- how many till sales **named a customer**, by store and cashier, rather than leaving the sale on the store's cash customer;
- the **till use board**: each store's sales and refunds in each quarter of each hour, with how many tills rang them, for planning how many checkouts to staff.

Beside the flash, two lists that nobody approves (0.4):

- **Store visitors:** how many of a store's visitors bought, by day and hour and over the last seven days, when a door counter's system sends its counts or someone loads its file;
- **Sales against target:** each store's week and month, and any season you name: how far behind or ahead of its targets in money, the furthest behind first, with its area, where it ends at this rate and last year; printed for the meeting, and as a list to export (0.5). *PP FLS Stores week by week* shows one store's weeks in a row (0.6). Each store's line says its share of target in the last two whole weeks (0.8). A planner writes a **store note** against one store for one period (0.7): it keeps how far behind the store was when the note was written, shows beside it how far behind the store is now, and prints under the store's line; its writer ticks it done (0.8).

Finance reads the flash and **approves** it. **Work out again** takes a change at once, such as a target or a till that has closed since. iVendNext then locks its figures and e-mails the summary with the flash's PDF to everyone who receives it. A flash that finance reopens and works out again becomes its next version; the earlier figures stay in its history.

![By store, tills not closed and by till on a demo site: two airport stores against target and last year, one till still open](screenshots/02_stores.png)

**Industries:** every industry

**When to use it:** a retailer with more than a few stores wants yesterday's figures, checked against every till's close and signed off by finance, in management's mailbox before the day starts.

## Start from it

```bash
ivn new acme_flash --from s68
```

## What to change

What a partner usually changes:

- **The figures:** `fls.figures` (sales before tax by store and till, from the till's totals and the invoices'; takings by store and tender from the Tender Collection Report). Sales with tax, margin or units are a partner's version.
- **Last year:** `fls.LAST_YEAR_DAYS` (364, the same weekday). The months follow the retailer's trading calendar (0.9.0).
- **Like-for-like:** a store that sold on both days (`fls.figures`). A rule by opening date is a partner's version.
- **Who approves:** the workflow in `manifest.json` (Accounts Manager approves and reopens). The retailer can change its steps in Desk, and the app still works after: figures are worked out in *Draft* and *Reopened* alone, so a flash waiting at a step of their own stays as it was checked, and one moved on after *Approved* stays approved (`finished_as`, which the workflow writes). `tests/test_retailer_steps.py` holds it.
- **Who receives it:** the notification's role, *PP FLS Reader*, and its words and print (`notifications`, `print_formats` in `manifest.json`).
- **A door counter's own link:** `POST` and `PUT` on *PP FLS Store Visitors* with the key of a user that has *PP FLS Visitor Counter* alone (the [recipe](../../recipes/daily_flash.md#store-visitors) has the call). Who counts as having bought is `visits.py`.
- **What a note holds:** *PP FLS Store Note* in `manifest.json` (an *Act by* date), and `periods.then_of` for the figures it keeps.
- **What a period compares:** `periods.py`. A season is the retailer's own record: a name and two dates. A store's *Area* is the group it sits in, in the retailer's warehouse tree (`areas_of`).
- **When it is made:** the pass every hour (`app.json` `schedule`); yesterday is the site's day, in its time zone.
- **The names:** the record types in `manifest.json`; `FLS_PREFIX` names them for the service.

More: the [recipe](../../recipes/daily_flash.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets, in this order:**

1. The role **PP FLS Reader** for the people who receive the approved flash (the install makes it with no user). Each needs a user on the site, with an e-mail address.
2. The day targets: in *PP FLS Target*, **Data Import** a spreadsheet of store, day and target sales before tax, one row a store and day. *Data Import* opens for a System Manager, or for a person in finance with the role **PP FLS Target Import** beside *Accounts User* (0.5). That role sees every import on the site, not only the targets': give it to the one or two people who load them. In the first year on iVendNext, add *Last year's sales before tax* from the old system in the same row: the flash uses it where iVendNext has no sales for that store and weekday. A store has one target for a day: the site refuses a second, however its day was typed (0.10). To change targets, export them (Data Import's *Export*, with the *ID* column), edit the amounts and import the file with *Update existing records*.
3. Each morning, yesterday's flash is ready in *PP FLS Report*: an Accounts Manager reads it and approves it. Give that person **Accounts User** as well: with Accounts Manager alone, Desk cannot show them the stores (warehouses) and answers *Insufficient Permission for Warehouse* on a target. Someone who only prepares the flash needs Accounts User: it gives them **Work out again**.
4. For store visitors: a user for the counter's system with the role **PP FLS Visitor Counter** alone and its API key, or the counter's file, which someone who may use **Data Import** (as shipped, a System Manager) loads in *PP FLS Store Visitors*. Give **PP FLS Visitor Reader** to the managers who read them, each with a User Permission for their store that applies to *PP FLS Store Visitors*.
5. **First Day of the Week** in System Settings: the day the app's weeks start on. iVendNext's own default is Sunday, so set it before the install, or before the update to 0.6, if your trading week starts on a Monday. To change it later, change it there, wait for the next hourly pass (it lets go of the weeks that have store notes), then have an Accounts Manager delete the weeks already made (*PP FLS Period*, *Kind* Week): within the hour the app makes the last eight again, and none older. Until they are deleted, up to six days are in no week.
6. For a season: a *PP FLS Period* with its name, company, first and last day. The app makes each week's and each month's by itself. A planner reads, prints and exports both with **PP FLS Reader**, and writes store notes with it.
7. For a store that was shut: the target of each shut day set to 0, and that day's flash worked out again (reopen it first if it is approved; it is mailed again when you approve it). The month then reads the store on the days it was open, and its whole target goes down by those days.

What the app's role may do, and no more:

- on the record types the app adds, read the targets, read and write the store visitors, read, write and create the flashes and the periods, add a store to the list a note chooses from, and fill in a note's figures (`permissions` in `manifest.json`);
- from `role_rights`, for the app's own user: run the Tender Collection Report, and read the day's POS Invoices (and report on them), Sales Invoices, till days and closes, tills, stores, companies and System Settings (the site's time zone and its week's first day), and from release 27.1.0 which week and period a day is in by the *Retail Trading Calendar*, with a look-up of payment methods and users (the report's filters).

It reads the invoices as totals, with no lines, and each till sale's till, cashier, customer and time, which it only counts: no customer is written on the flash. For store visitors it reads each till sale's till, day, time and kind, and writes counts. It posts nothing.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s68_daily_flash/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Ring a few sales at two tills of two stores and close one till's day.
- In Desk, make a *PP FLS Report* for today and your company, and press **Work out again**: the stores, the tills, the tenders, and the till still open, named.
- Close that till's day and press again: every till closed.
- As an Accounts Manager, **Approve** it: everyone with *PP FLS Reader* gets the summary and the PDF. **Reopen**, press **Work out again**: version 2.
- Ring one more sale with a named customer: **Customers named** shows the share by cashier, and **Till use by hour** counts it in its quarter hour.
- Tomorrow, today's flash is there by itself.
- Make a *PP FLS Store Visitors* for a store and yesterday, with an hour and its visitors: within the hour it says how many bought.

## How the figures are made

- **Sales before tax** are the till's totals (`base_net_total` of the day's submitted POS Invoices, returns taken off, orders left out) and the invoices' (`base_net_total` of the day's submitted Sales Invoices that a till's day close did not make: those are the till's sales again).
- **An opening invoice is no sale.** It brings over what a customer still owed in the old system, and its sale was made there. The app leaves it out of the day's figures and of last year's (`is_opening`; `app.INVOICED`), with any credit note made from it (iVendNext copies the mark).
- **An order counts once, on its invoice.** The till books an order, each change of it, its cancel and its hand-over as POS Invoices with the same goods (`transaction_mode` *Order* and *Delivery*): the app leaves them all out (`fls.NOT_SOLD`). The hand-over also makes a Sales Invoice of its own, and an order that the back office delivers is billed with one: that invoice is the sale, on its day and in its store, under *Invoices*. So an order still waiting, and one delivered but not billed yet, is not in the flash. A sale paid in full and collected later has no such invoice: it counts at the till, on the day it was rung. A credit note made in Desk has no store of its own: it counts in the store of the invoice it credits. *Customers named* and *Till use* count the same till sales. A deposit is in the **takings** on the day it is paid.
- The record API adds both sums up by till and by store (`sum(...)` with `group_by`), so a chain of 750 tills is one read. A till is the **POS Terminal** its sales name, else their POS Profile (a sale with no terminal on it, such as one entered straight as a POS Invoice, shows under its profile): a store with four terminals on one profile shows four tills in *By till*.
- **Takings** come from the retailer's Tender Collection Report, *Report By* POS, through `run_report`: each POS Profile's takings by tender, with refunds taken off and loyalty points redeemed shown as a separate tender, added up by store. The report counts cash less the change given (since release 26.12.0), so the takings are what the tills kept. Sales put on account and loyalty points redeemed are lines of their own in them: leave both out to match the bank.
- **A gift card sold** is in the sales of its day; the product's *POS Sale Report* lists it apart.
- The app does not count **a sale that sold nothing** (a payment on account or a layaway instalment taken at the till).
- **A till not closed** is a till day (POS Opening Entry) whose closing (POS Closing Entry) is still *Queued* or *Failed*, or a till day still *Open* with no closing, of the day or earlier. A closing's merge leaves its till day *Open* until it works, so the app reads the closing first. Each is named by its till day's POS Terminal, else its POS Profile.
- **Customers named:** the app reads the day's till sales one by one (the till, who rang it, its customer and its time; the same sales the sums count) and counts a sale as named when its customer is neither its store's cash customer nor the default customer (POS Profile *Customer*) of any of that store's tills. A refund is not counted. Only the counts reach the flash, never a customer's name. The stores are read with every field, so a site whose stores have no cash customer field still works the flash out.
- **Till use** counts the same sales, refunds included, by store, hour and quarter of the hour, from each sale's time on the store's own clock (its time zone, when the store has one, else the site's), and the tills that rang in each hour (each POS Terminal a sale names, else its POS Profile). Hours with no sale are left out.
- **The day** is the site's day, in its time zone from System Settings.
- The app does not write an unchanged flash again, so its history keeps only real changes.

- **Store visitors: who bought** (`visits.py`) is a sale at one of the store's tills, or an order on the day it is placed: that is when the visitor was in the store. A return (with a receipt or without), an order's hand-over, a quotation, the change of an order and a payment that sold nothing are left out. So on a day with orders it differs from the flash, which counts an order when it is billed.
- An hour with no count is left out of the share, its sales too, and the record says how many. An hour that is there twice is not added up: the record says so until one row goes. A day's share is empty until the pass has read its sales, never 0%.
- **The last seven days** are their sales over their visitors, never an average of seven shares, and say how many days there were when fewer than seven were counted. A day that arrives late moves the six after it.
- The pass reads a count that someone sent or changed, and the last four days' again, for sales that came late. Each save carries the record's `modified`, so a count that arrives meanwhile is never written over.
- **Sales against target** (`periods.py`) adds up the flashes' own store lines, up to yesterday, as they stand, approved or not yet. The share compares the sales of the days that had a target with those targets; a store with none shows no share. *Behind or ahead* is those sales less those targets, in money: the stores are written furthest behind first, those with no target last, and a list sorts by it (the share is text). *At this rate* is the whole target times the share so far, to the nearest whole: arithmetic, not a forecast; the company's is worked out from its own share, not added up from the stores'. *Still to sell* is the target of the whole period less all its sales, and 0 once the period is over, when *At this rate* is what it sold. Days with no flash are counted and said. A period is worked out until 35 days after its end (a week, 7 days), and later when a flash of it changes. A flash keeps the target it was worked out with: load the targets before the month starts, or work the day out again.
- **Last year for a period** adds up each flash's own last year (the same weekday 52 weeks back). *On last year* takes every store and day. **Same stores** adds up the like-for-like lines, so a store counts on each day it sold both this year and last, and a day it was shut counts on neither side: with a store shut for three days it reads +6.1% where the same stores over every day read +5.5%. The words stand under the figure and on the print.
- **A week** is seven days from the day System Settings name (`periods.weeks_of`), so it may hold days of two months or two years; last year's is the same seven weekdays 52 weeks back. The app makes the week of yesterday, and the first time the seven before it, for each company with a flash that has a target. *Kind* comes from the two dates: seven days from that first day is a week, a whole calendar month a month (or your trading calendar's period, 0.9.0), and any others a season, a sale of seven days from a Friday too. After a change of the first day, no new week is made over one that is there, so no day is in two of the app's weeks.
- **Last two weeks** (`periods.last_two`, `add_weeks`) is each store's share in the last two whole weeks that ended by yesterday or by the period's last day, read from the weeks' own records, so it is always the share that *PP FLS Stores week by week* shows. The pass works the weeks out before the months. A week with no target for the store, or that the app holds no record of, reads *none*; after a change of the first day, that is every store until the old weeks are deleted and made again.
- **A store note** (`service/app.py` `file_notes`, `notes_now`) is the planner's own record: the period, the store and the text. The pass fills in *Then* before it works the period out again, so it is the figure that was on the screen, and *Sales up to* says the last day it counts; *Now* moves with the period. *Then* is never written again. A note on a period not worked out yet waits for its first figures. Only its writer changes or deletes a note (`if_owner` in `permissions`); an administrator may delete one.
- **The stores a note may name** (*PP FLS Store*) are a list the app keeps, from the stores that have a line. A planner's role reads none of the retailer's own records, and this way it need not. Each carries its warehouse, so a **User Permission** for a store keeps a person to that store's notes, on the print too: the print reads the notes with the rights of the person who prints.
- **A period with notes cannot be deleted in Desk,** which names the note. Weeks made from another first day are the exception: the pass lets go of them, their notes keep the week's name and figures, and a week made again gets its notes back.
- **Where there is nothing to compare,** a line says *No target*, *No target yet* or *No last year*, on the period and beside the 0% of the flash's own table.

## When something is down

- A press that cannot finish its reads in the time Desk waits writes nothing and says so. The next hour's pass works out a draft, and pressing again works out a reopened flash.
- The app words each refusal (the app's user, its role, the report) with what to check; the pass logs a flash it could not work out.
- The pass works out the drafts of the last four days; it never touches an approved or a reopened flash, nor one at a step the retailer added.

## What it does not do

- It does not stop the approval while a till is not closed: finance decides, and the e-mail says how many were not closed.
- It sends no mail itself: iVendNext's notification does, from the retailer's e-mail account.
- The branch's end-of-day mail is iVendNext's **Auto Email Report** of any report, set up in Desk: no app is needed for it.

## Versions

### 0.10.0

- **A store has one target, and one door count, for a day.** A target loaded from a sheet, where the days are real dates, went in beside one from a text file, the form or the API, because the name holds the day as it was typed (*2027-06-10 00:00:00*). The flash, the week, the month and the season then added the two up, and a flash also added up *Last year's sales before tax* of both. Two save rules (`unique_across`) now refuse the second. The day has an index in both lists, because a rule on a list of over 10,000 records needs one.
- **Where a site already has two,** the target changed last counts, whole, and the summary of the flash and of *Sales against target* names the store and the day. Of two door counts, the one made last counts, and *Worth knowing* on both says so. Nothing is deleted for the retailer. Note the days; an Accounts Manager deletes the wrong target. An approved flash, or a draft older than four days, stays as it was worked out: press **Work out again** on it then (reopen an approved one first).
- **The service alone brings the second part** to every site, whichever version it is on. The rules come with the manifest, and ask for no new right.

### 0.9.3

- **No code name at the head of the two papers.** On a site made new on release 26.12.0, the default letter head prints the record type's own name, *PP FLS Report*, over the record's number. The papers now leave that name out: the title below says what it is. A letter head of the retailer's own prints as they made it, less that name. In a copy, take the first line of the print format: [A print under the letter head](../../recipes/manifest.md#a-print-under-the-letter-head).
- The print format alone: nothing new to agree to.

### 0.9.2

- **A day the whole company was shut has its flash.** The app made a flash only for a company that sold, so last year's sales on that weekday were left out of the week, the month and the season, and *On last year* read too high. A chain that sold 100.00 every day and was shut on 25 December read +7.1% for December where +3.4% was right. The pass now makes that day's flash when the company sold on last year's same weekday, or imported that day's last year with its targets (`shut_days`).
- **For days already past:** the first pass after the service is updated makes the flashes of the shut days of the last 35 days, and the weeks and months that hold them are worked out again in that pass. For a day before that, make a *Daily flash* by hand and press **Work out again**.
- It makes none for a day before the app's first flash, for a day shut in both years, or for a company with no sales in the last 35 days.
- The shut day's flash is a draft like any other, and its summary says *Nothing was sold this day*: approve it, or leave it. A target left in for that day now counts against its store, as for a store shut alone: set it to 0, then press **Work out again** on that day's flash.
- The help under *Tills not closed* said that a till's sales may still change. Closing a till does not change them: a sale counts on the day it reaches iVendNext, whether or not the till's day is closed.
- **Print** opens the flash's own sheet, with no format to choose.
- No new right. In a copy of S68, take `service/app.py`, `app.json` and `manifest.json`.

### 0.9.1

- **The flash goes on when iVendNext moves the Tender Collection Report to the background.** It does so after one run of over 15 seconds, anyone's. The flash of each new day then stayed empty. The app now asks for the rows at once (`ignore_prepared_report`, [the recipe](../../recipes/shop_reports.md#1-run-a-report)).
- A press that the report keeps waiting says so, and that the hourly pass works a draft out: the pass waits 55 seconds for each read, not 30. The manifest is unchanged: in a copy of S68, take `service/app.py` and `fls.py`.

### 0.9.0

- ***Sales against target* is on Desk's *Planning* page** (from release 27.1.0), with one line, *Stores behind this month: 7*, and *Daily flash target* stands under its *Set-up*. A site on release 26.12.0 has no such page: the install's window there lists `'planning_screens' is not a kind this product installs`, and nobody has anything to do. An update that opens no window shows nothing.
- **The month is your trading calendar's.** On release 27.1.0, where the retailer keeps a *Retail Trading Calendar* of four- and five-week periods, the app makes *Period 11 2026-2027* in place of *December 2026*. With calendar months, on an earlier release, or where the site refuses the calendar to the app's role, nothing changes. Weeks and last year are as they were: the calendar starts a week on the same setting, and its same day last year is 52 weeks back too.
- A calendar set, corrected or taken away while a month is running leaves the record that was running, which reads *Season* until it ends, so that no store is behind in two months at once. A corrected period is made again with its dates in its name: *Period 11 2026-2027, 29 Nov 2026 to 26 Dec 2026*.
- No new right, and the flash, its approval and its button are as they were. In a copy of S68, take `service/app.py`, `periods.py`, `app.json` and `manifest.json`.

### 0.8.0

- **Which stores are getting worse, on the page itself.** Each store's line on *Sales against target* says its share of target in the last two whole weeks, *82.7%, then 74.8%*, on the form, on the print and in *PP FLS Stores against target*. The print leaves out *Target so far* and *Last year* for it, and its table is a little smaller, so that a PDF in portrait is whole; the form's table leaves out *Sales*. All three are still on the store's line and in the report.
- **Where the period ends, against its target:** the line at the top says the gap, *24,445 USD ahead of its target*. The service alone brings it, on a site not yet updated too.
- **A note** shows no figure until the app has filled it in, where it read 0.00. Its writer ticks **Done** on it.
- No new right, and the flash, its approval, its service, its button and every figure are as they were. In a copy of S68, take `service/app.py`, `periods.py`, `app.json` and `manifest.json`.

### 0.7.0

- **A note against a store.** On *Sales against target*, press **+** beside *Store note*, choose the store and write what you will do. The app adds how far the store was behind or ahead then, and keeps beside it how far it is now, so the Monday after you see both. The notes are listed from the period and from the store, and the period's print has each one under its store's line.
- *PP FLS Reader*, *Accounts User*, *Accounts Manager* and *System Manager* write notes; only a note's writer changes it. **Whoever receives the flash may read the notes:** to keep a person to one store's, give them a User Permission for its warehouse.
- No new right on the retailer's own records. The flash, its approval, its service, its button and the three reports are as they were, and so is every figure. In a copy of S68, take `service/app.py`, `periods.py`, `fls.py`, `app.json` and `manifest.json`.

### 0.6.0

- **Weeks.** The app makes each week as it makes each month, with the same figures: behind or ahead in money, the share, last year, the same stores and where it ends at this rate. The week starts on the **First Day of the Week** in System Settings; the first pass after the update makes the last eight.
- **Is one store getting worse?** A new report, *PP FLS Stores week by week*: type a store under its heading and read its weeks in a row, the newest first, each with its days so far (*Days with a flash*). **Check First Day of the Week in System Settings before you update.** *PP FLS Stores against target* keeps the months and the seasons.
- Each period says its **Kind** (week, month or season), to filter the list by, and how many **stores are behind**.
- No new right, and the flash, its approval, its service and its button are as they were. A site still on an earlier version gets no weeks. In a copy of S68, take `service/app.py`, `periods.py`, `app.json` and `manifest.json`.

### 0.5.0

- **A planner's Monday page.** *Sales against target* says how far each store is behind or ahead in money and writes the furthest behind first. Each store has its area and where it ends at this rate; the company has last year and the same stores on last year, with the words that say which days count. A finished month that beat its plan no longer says *Still to sell*.
- **It leaves the screen.** The period has a print of its own, on one page for a chain of about 30 stores, with the areas added up. *PP FLS Reader* may now **export** the periods and the flashes. A new report, *PP FLS Stores against target*, lists every store of every period, and both reports say their currency. *PP FLS Daily flashes* also shows the target and last year beside their shares, so that a 0% with nothing to compare is seen for what it is.
- **Finance imports the targets itself,** with a role of its own, *PP FLS Target Import*. The update asks the administrator for it: Read, Write and Create on Desk's *Data Import*.
- The flash's table says *No target* or *No last year* where a share reads 0%.
- **Before the update** the new order, the finished month's words and the one-line summary come with the service; the new columns come with the update. **On release 26.12.0 an update leaves the flash's own rights as they were:** to let a reader export the daily flashes there, tick *Export* for *PP FLS Reader* on *PP FLS Report* in Role Permissions Manager. In a copy of S68, take `service/app.py`, `periods.py`, `fls.py`, `app.json` and `manifest.json`.

### 0.4.0

- **Store visitors, and how many of them bought.** A new record for each store and day, filled by a door counter's system in one call or from its file, with two roles of its own: one for that system, one for the managers who read it.
- **Sales against target:** each store's month against its targets, made by the app, and any season you name.
- The flash, its approval, its service and its button are as they were, and the app's role gains no right on your own records. A site still on an earlier version goes on as before. In a copy of S68, take `service/app.py`, `fls.py`, `visits.py`, `periods.py`, `app.json` and `manifest.json`.

### 0.3.1

- **An opening invoice is no longer counted as a sale.** Since 0.1.0 a balance brought from the old system was in the sales of the day it was posted, under *Invoices*, and in *last year* a year later. A day with nothing but opening invoices no longer makes a flash. The service alone cures it, from its next working out: a flash still in *Draft* is put right within the hour if its day is one of the last four, and by **Work out again** at any age. **An approved flash is never changed**, nor one waiting at a step of your own: reopen the one, send the other back, and press **Work out again**. In a copy of S68, take `service/app.py`.

### 0.3.0

- **A till order counts once.** Since 0.1.0 an order was in the flash on the day it was placed, again at its hand-over, a third time on the hand-over's own invoice (or the back office's), and once more for each change; a sale paid in full and collected later was there twice. An order now counts on the day it is handed over or billed, under *Invoices*. The service alone cures it, on a site not yet updated too, from its next working out; last year's figures are counted the same way. **An approved flash is never changed:** to correct one, reopen it and press **Work out again**. In a copy of S68, take `service/app.py`, `fls.py` and `manifest.json`.
- **The takings no longer lose the change twice.** Since release 26.12.0 the Tender Collection Report counts cash less the change given, and the app took the change off once more, so the takings read too low by the day's change. The line *Change given* is gone. The app needs release 26.12.0 or later.
- **A credit note made in Desk** counts in the store of the invoice it credits, not under *No store*.
- **A retailer's own steps:** a flash waiting at a step the retailer added, before or after *Approved*, was written over by **Work out again**, with no new version. Its figures now stay as they were checked or sent; sent back to *Draft* after an approval, it is the next version. **If you had already changed the workflow:** on release 26.12.0 the update writes it again, so make your change again. On release 27.1.0 it leaves a workflow you changed as you have it: in the workflow's form, set **Update Field** *finished_as* on *Approved* with **Update Value** *Approved*, and on *Reopened* with *Reopened*. Until a site has that, send a flash on from a step after *Approved* to *Reopened*, never straight to *Draft*.
- The form says what *Till* and *Invoices* count and calls the Tender Collection Report *by POS Profile*; the app's left menu has its title.

### 0.2.1

- **By till** and **Tills not closed** name each till by its **POS Terminal**, else its POS Profile: a store with four terminals on one profile reads four tills. Only the service changes, so every installed flash shows it from its next working out, with no update.

### 0.2.0

- **Customers named** by store and cashier, and the **till use board** by store, hour and quarter hour, on the flash's form; each store's share named is also in the PDF's *By store* and the summary. A store's hours follow its own time zone (the till's receipts' zone on the store), and a till is the POS Terminal a sale names. The service reads each till sale's till, cashier, customer and time as well, and keeps only counts. Its Desk button is unchanged, so an update keeps it switched on. A flash approved before the update keeps its figures; the next flash has the new tables.

### 0.1.3

- From the cold re-walks of 14 Dec: Every flash says who it is mailed to, in its *The day* section, also on a flash made before the update (an empty *Mailed to* stays hidden). Manifest only.

### 0.1.2

- Each flash says who receives it: **Mailed to** reads *Everyone with the role Daily flash reader, once approved*, and its help says how to add a manager. The target's store says the same. Desk names the flash *Daily flash (sales mail)*, so a search for *sales mail* finds it as well as *daily*. Manifest 0.1.1; the service is unchanged. From the supermarket walk of 10 Dec.

### 0.1.1

- The app reads the change given under a name the customers' release accepts (`change_given`): on that release, the site refused the sum on the first read (found in a test on the demo site).

### 0.1.0

- First version in the kit: the flash by store, till, channel and tender against target, last year and like-for-like; the tills not closed; made every hour by itself and by Work out again; approved through the workflow, locked, mailed with its PDF; reopened as the next version, the earlier figures kept.
