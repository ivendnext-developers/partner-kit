# Daily flash report: yesterday against target and last year, approved first — the recipe

This recipe builds a chain's morning flash as one record a company and day, made by a hosted service on a schedule, approved through iVendNext's own workflow and mailed by its own notification with the record's print attached. **Reference implementation:** `samples/s68_daily_flash/`.

**Doors it uses:** a Desk button (the Desk action extension point), a hosted service with a schedule, the record API's own sums, a report run through `run_report`, and a manifest with two record types of its own and four tables inside the flash, a workflow, a save rule, a print format, one notification and one report. It adds nothing to the till.

**Who meets it:** finance every morning (it reads, and approves); management every morning (it receives the mail); whoever sets the targets, once a month or a year.

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record types, the workflow, the role *PP FLS Reader*, the app's own user and the button, and gives the app's role the Tender Collection Report and its reads.
2. **Give *PP FLS Reader*** to the people who receive the approved flash: each needs a user on the site, with an e-mail address.
3. **Import the targets** (below).
4. **Each morning**, open yesterday's flash and approve it.

## The flash

![A daily flash in Draft on a demo site: the day, its company and version, and the day's sales against target and last year](../samples/s68_daily_flash/screenshots/01_flash.png)


One *PP FLS Report* a company and day, named by them. The service makes yesterday's for each company that sold, in its first state, *Draft*, and works out every draft of the last four days again each hour, so a till closed late is in by the morning; *Work out again* does the same on one flash at once. It writes, in one save:

- the day's **sales before tax**, the **till** against the **invoices**, the **takings** of every tender, and how many **stores** sold;
- **by store:** sales, target and the share of it, last year and the change on it, *like-for-like* (sold on both days), the till and the invoices;
- **tills not closed:** each till day still open, or closed with its closing queued or failed, with its store, cashier and when it opened;
- **by till**, and **by store and tender** (with the change given as a tender of its own, taken off);
- a **summary** in one paragraph, which the mail carries.

An unchanged flash is not written again. **Approve** (Accounts Manager) locks the figures (a save rule) and the notification mails the summary and the print, as a PDF, to everyone holding *PP FLS Reader*. **Reopen** (Accounts Manager) marks it reopened (the workflow state writes a field); the next work-out raises its *Version* by one; **Approve** sends that version. The earlier figures stay in the record's history (the record type tracks its changes), and the earlier mail with its PDF on the record.

![The approved flash's PDF, as the readers receive it: version 2 after a reopen](../samples/s68_daily_flash/screenshots/03_print.png)

## Targets

One *PP FLS Target* a store and day: the store (a warehouse), the day and the target sales before tax, named by the store and day, so a second row for the same store and day is refused. Import them with Desk's own **Data Import** (*Insert new records*), one row a store and day; to change targets already imported, export them with their *ID*, edit the amounts and import the file with *Update existing records*. A store with no target shows no share of one in the mail and the print (its form shows 0), and the flash's share reads only the stores that have one. In a first year on iVendNext, the same row may carry *Last year's sales before tax* from the old system: the flash uses it where iVendNext holds no sales for that store on last year's weekday.

## Limits

- **Last year** is the same weekday 52 weeks back. A retail calendar of its own is a partner's version.
- **The day** is the site's: its time zone.
- **The invoices' store** is their *Set Source Warehouse*; an invoice with none is under *No store*.
- **One currency:** every figure is the company's; a flash is per company.
- The approval is not refused while a till is not closed: finance decides; the summary says how many were not.

## Technical notes

- **Sums, not lines:** the till's totals come from `GET /api/resource/POS Invoice` with `fields` `sum(base_net_total) as net`, `sum(base_total_taxes_and_charges) as tax`, `sum(base_grand_total) as gross`, `count(name) as count`, `sum(base_change_amount) as change_given` and `group_by` `pos_profile`, leaving out a sale with nothing sold (`base_net_total` 0); the invoices' from Sales Invoice with `is_consolidated` 0 and `group_by` `set_warehouse`. One read each, for the day and for last year.
- **The engine's report:** `POST /api/method/ivendnext_mpos.api.v1.run_report` with `report_name` *Tender Collection Report* and `filters` `{"report_by": "POS", "from_date", "to_date", …}` (every filter sent, blank as `""`). The report refuses a user that lacks a look-up on a filter's record type (417), so the app's role has *Select* on Mode of Payment and User. See [reports](shop_reports.md).
- **The closed-till check** reads POS Opening Entry and POS Closing Entry: a till that never closed has no closing, and a closing's merge leaves its till day *Open* until it works, so a closing still *Queued* or *Failed*, of any day, is read first.
- **The change given:** the report adds up cash as it was handed over; the POS Invoices' `sum(base_change_amount)` by till is taken off, as the till's close does.
- **What it sends outside:** nothing to anyone else. The service reads the site as the app's own user, as totals, and writes the app's own flash; the mail goes from the retailer's own site to the retailer's own people.
