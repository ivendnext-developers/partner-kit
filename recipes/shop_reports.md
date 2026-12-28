# Reading the retailer's reports

**What it is for.** Your service needs a figure that iVendNext already has a report for: stock by store, a stock balance over a period, sales by item. You run the retailer's report, with its filters, and read its rows. You do not rebuild the figure from records. The retailer's report stays the one source of the figure.

**The short version.**
- Run a report with `run_report`: the report's name and its filters. You get its columns and rows, as Desk shows them.
- **Send `ignore_prepared_report: 1` on every read that must answer now.** iVendNext runs some reports in the background (a *prepared* report, such as *Stock Balance*), and it can move any report that is written in code there by itself, after one run of over 15 seconds, whoever ran it. Without the argument, `run_report` then answers your service no rows, from one day to the next.
- A report too slow to wait for: queue a run with `prepare_report`, wait for it, then read it.
- **What your service's user sees** (release 26.12.0 and later, version 16):
  - `run_report` reads **as the caller**: your service's user, with its report rights, its filters and its User Permissions. A `user` in the call is ignored.
  - For a prepared report it answers **your user's own** last finished run for those filters, never a run another user queued.
  - A run named by its record name (`prepared_report_name`) is read when your user queued it for that report. Any other run needs your user's read right on *Prepared Report*.
  - `prepare_report` checks your user's right to run the report: its roles, and the report right on its record type.
  - So give your service's user the reports and the stores it needs, and nothing more.
- **On an older site** (version 15), three things differ: `run_report` reads as a `user` named in the call; a named run is read whole, whoever made it; and `prepare_report` checks no right. Never pass a `user` or a run name that iVendNext did not give you.

<a id="change-a-report"></a>
## Change a report, and keep the change after an update

The retailer wants one of iVendNext's reports with a column of their own. You cannot edit the report itself: Desk opens its record read-only, because each update brings that report again. So the change goes in the retailer's own copy. Choose the first way that fits:

| The retailer wants | Do this | After an update |
|---|---|---|
| more columns, fewer columns or saved filters | **Add Column** and **Save** on the report's screen (the example below) | the copy keeps its columns and filters. Its figures come from iVendNext's report, so a correction we make there reaches the copy too |
| a list of records, such as open orders by store | a report of your own in your manifest (`reports`, [the manifest recipe](manifest.md)) | it is part of your app. An update of iVendNext does not touch it |
| a report that an app brought, changed | **Save As** on the report's screen, under the retailer's name, then change the copy. If you change the app's own report, a new version of the app can write over your change | the copy stays |
| a new figure or another calculation | your service reads the report with `run_report` (below) and shows the figure on its own page or writes it to your own record | your code reads the columns by name, and says so if one is gone |

**A worked example: the supplier's tax ID on *Accounts Payable Summary*.**

1. In Desk, sign in as a user with the role *System Manager* or *Report Manager*, and a role that opens the report (here *Accounts User*), and open **Accounts Payable Summary**.
2. Set the filters, so that the report shows rows.
3. In the menu (⋯), press **Add Column**. In **From Document Type** choose *Supplier*, in **Field** choose *Tax ID*, and in **Insert After** the column it follows. Press **Submit**.
4. In the menu, press **Save**. Type a name of the retailer's own, such as *Payables with tax ID*. The copy opens. It is in the *Report* list, of type *Custom Report*.
5. Give the retailer that name. They open it by search, and a scheduled e-mail or `run_report` can use it by that name.

**Add Column** offers any field of a record that the report's rows name, one you added in your manifest included. So a figure that the retailer keeps on the item or the customer goes on that record as a field first, and then into the report. A column that iVendNext adds to its report later does not appear in the copy: make the copy again to get it. The retailer's own steps are on the help site: [Add columns in Standard Report and Export](https://docs.ivendnext.com/docs/user/manual/en/how-to-add-columns-in-the-standard-report-and-export).

Read in release 26.12.0's code; not run across an update.

<a id="sell-through-by-size-and-colour"></a>
## Sell-through by size and color

The worked sample of this recipe is [S54](../samples/s54_sell_through/README.md) ([what the buyer sees](../samples/s54_sell_through/screenshots/02_run.png)). A fashion buyer names a range (an item group, or one style), a start date and the stores, and presses *Work out sell-through* in Desk. The service reads two of the retailer's reports for each store: *POS Sale Report* for the units the till sold since the date, and *Stock Projected Quantity* for the stock still there. It reads the items' size and color. It writes one row for each style, color, size and store: sold, in stock, the sell-through and *None left*.

**Who needs a licence** for *Sell-through by size*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

What it shows a builder:
- **A report can count one thing twice.** *POS Sale Report* counts a till order and, again, each delivery made against it, so S54 also reads the deliveries (*POS Invoice* with its lines, paged) and takes their units off. It counts a changed order twice too: a change is a new order that names the old one in `custom_pos_recall_reference`, and both stay submitted. S54 takes the old one off (`order_lines_off` in `sst.py`).
- **Read the retailer's figure.** Both numbers start from the retailer's reports. The stock matches what the retailer's staff see in Desk; the units sold are lower than *POS Sale Report* by the hand-overs and the replaced orders that it counts again: say so in your guide.
- **Read the columns by name**, never by position, and say so in words if a report answers without them.
- **Give the app's role its rights** in the manifest: the reports, and what they check. Both reports belong to other roles (accounting, stock). A `report` entry for each in `role_rights` adds the app's role to the report at install (POS build `2.1.0.697` or later). Without it, the retailer would add the role in *Role Permission for Page and Report*. A report also checks its reader's right on every record type that its filters name, blank or not (Read or Select), and on what its code lists (Read). Find the smallest set of rights, one right at a time, and give each as a `role_rights` entry with its `rights`. S54's entries are the reference.
- **Stock that has not left yet.** *Stock Projected Quantity* names the till's sales whose stock has not left yet (*Reserved for POS*). Take them off the actual stock. A plain till sale then counts once, before and after its day closes.

---

## Technical notes

### 1. Run a report

```
POST /api/method/ivendnext_mpos.api.v1.run_report
  {"report_name": "Total Stock Summary", "filters": {"company": "Demo Retail", "group_by": "Warehouse"}}
```

The answer's `message` has `columns` and `result` (the rows). The filters are the report's filters, as its filter bar in Desk names them. If you leave out a required filter, iVendNext refuses the call in the report's words. It also refuses a report that the retailer has switched off (*Report … is disabled*). The call accepts every HTTP method.

**Ask for the rows now.** A report that is quick on your sandbox can take over 15 seconds on a chain with a large stock, once, for one person in Desk who sets no filter. iVendNext then makes it a prepared report for everybody, and leaves it so. Your service's own small read still takes a moment, so ask for it:

```
POST /api/method/ivendnext_mpos.api.v1.run_report
  {"report_name": "Stock Projected Quantity", "filters": {"item_code": "TENT-4", "warehouse": "Boston - DR"}, "ignore_prepared_report": 1}
```

- The report runs while your service waits, with the same rights and the same rows. Give the read a time limit that fits the caller: a Desk button waits ten seconds.
- When the read runs out of time, say what makes it shorter (fewer stores, a later date), and write nothing.
- Never tell the retailer to untick *Prepared Report* on the report: Desk cannot save a standard report. The tick that works is **Enable Prepared Report** in *Role Permission for Page and Report*, and iVendNext sets it again at the next slow run.

S54, S68, S75 and S86 read this way.

### 2. A prepared report

```
POST /api/method/ivendnext_mpos.api.v1.run_report
  {"report_name": "Stock Balance", "filters": {"company": "Demo Retail", "from_date": "2026-01-01", "to_date": "2026-10-21"}}
→ {"message": {"prepared_report": true, "doc": null, ...}}            # no finished run for these filters yet

POST /api/method/ivendnext_mpos.api.v1.prepare_report
  {"report_name": "Stock Balance", "filters": { …the same… }}
→ {"message": {"name": "<the run's record name>"}}                     # one new run on each call

GET /api/resource/Prepared Report/<the run's record name>             # poll until status is Completed (or Error)

POST /api/method/ivendnext_mpos.api.v1.run_report  { …the same as the first call… }
→ {"message": {"prepared_report": true, "doc": {"name": "<the run>", ...}, "columns": [...], "result": [...]}}
```

- `run_report` reads the last finished run for those **exact filters** that your user queued. If you change a filter, you need a new run. Read by its filters, a run another user queued is never answered.
- `prepare_report` inserts a record on every call, even a GET: queue once, then poll. Delete the run's record when you are done with it (its output file goes with it).
- To read one run by its name, add `"prepared_report_name": "<the run>"` to the filters. Your user must have queued it for that report, or hold the read right on *Prepared Report*.
- The run is computed in the background, as the user who queued it, with that user's User Permissions.

### 3. Rights, plainly

| Call | What it checks | What it does not |
|---|---|---|
| `run_report` | the caller's right to the report's record type; the filters the caller may use. It reads as the caller, whatever `user` the call names | on version 15: a `user` named in the call is read as (their filters and their User Permissions) |
| `run_report` with `prepared_report_name` | the right to run the report; that the caller queued the run for that report, or else the caller's read right on *Prepared Report* | on version 15: whose run it is. A named run is read whole |
| `prepare_report` | the caller's right to run the report (its roles, and the report right on its record type) | on version 15: anything. Any signed-in user may queue any report |

The calls behave this way on the retailer's site; iVendNext offers them under iVendNext names, and the names add no rights. A report's code may check more, as the caller.

### What was proven where

- **A sandbox site** (2026-10-21, POS 2.0.0.658, the Administrator's key): `run_report` on *Total Stock Summary* answered 4 columns and 59 rows; on *Stock Balance* (a prepared report) it answered `doc: null` before any run; `prepare_report` answered a run's name, the run was *Completed* within seconds and owned by the caller; `run_report` then read it by its filters (60 rows, 16 columns) and by its name (60 rows); a second `prepare_report` made a second run. Both runs were deleted, and their files with them. A report switched off on the site was refused.
- **The product's tests** (2026-10-16, version 15): a caller naming another user reads that user's last run; `prepare_report` queues for a user with no report right; the three documents built from their source; `ignore_permissions` dropped from a web call.
- **Version 16** (release 26.12.0): read in its code. `run_report` keeps `user` only for older callers and reads as the caller; a prepared report answers the caller's own last run; a named run is read when the caller queued it for the report, else with the read right on *Prepared Report*; `prepare_report` checks the report right first. The POS app's own tests read both answers, each on its version.
- **A bench** (2026-12-28, version 16): one run of over 15 seconds moved each of four reports (*Stock Ageing*, *POS Sale Report*, *Stock Projected Quantity*, *Tender Collection Report*) to the background; the next `run_report` answered no rows, and with `ignore_prepared_report` it answered the same rows as before.
- **Not run on a sandbox:** a call naming another user, a user with fewer rights, and a report's extra checks.
