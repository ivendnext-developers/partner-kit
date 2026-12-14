# Reading the retailer's reports

**What it is for.** Your service needs a figure that iVendNext already has a report for: stock by store, a stock balance over a period, sales by item. You run the retailer's report, with its filters, and read its rows. You do not rebuild the figure from records. The retailer's report stays the one source of the figure.

**The short version.**
- Run a report with `run_report`: the report's name and its filters. You get its columns and rows, as Desk shows them.
- Some reports iVendNext runs in the background (a *prepared* report, such as *Stock Balance*). For those, `run_report` never starts a run: it answers the last finished run for those filters, or nothing. Queue a run with `prepare_report`, wait for it, then read it.
- **Before the retailer gives you a key**, they must know these facts:
  - On the v15 release customers run, `run_report` reads **as the user the call names** (a v16 site ignores `user` and reads as the caller). A call that passes `user` there reads that user's view of the report: their report rights, their filters and their User Permissions, not your service's.
  - A run named by its record name (`prepared_report_name`) is read whole, whoever made it.
  - `prepare_report` checks no right. Any signed-in user may queue any report, and the run reads with that user's User Permissions only.
  - So: never pass a `user` or a run name iVendNext did not choose, and give your service's user only the reports and stores it needs.

<a id="sell-through-by-size-and-colour"></a>
## Sell-through by size and color

The worked sample of this recipe is [S54](../samples/s54_sell_through/README.md) ([what the buyer sees](../samples/s54_sell_through/screenshots/02_run.png)). A fashion buyer names a range (an item group, or one style), a start date and the stores, and presses *Work out sell-through* in Desk. The service reads two of the retailer's reports for each store: *POS Sale Report* for the units the till sold since the date, and *Stock Projected Quantity* for the stock still there. It reads the items' size and color. It writes one row for each style, color, size and store: sold, in stock, the sell-through and *None left*.

What it shows a builder:
- **A report can count one thing twice.** *POS Sale Report* counts a till order and, again, each delivery made against it, so S54 also reads the deliveries (*POS Invoice* with its lines, paged) and takes their units off.
- **Read the retailer's figure.** Both numbers come from the retailer's reports, so they match what the retailer's staff see in Desk.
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

- `run_report` reads the last finished run for those **exact filters**, owned by the user it reads as. If you change a filter, you need a new run.
- `prepare_report` inserts a record on every call, even a GET: queue once, then poll. Delete the run's record when you are done with it (its output file goes with it).
- To read one run by its name, add `"prepared_report_name": "<the run>"` to the filters.
- The run is computed in the background, as the user who queued it, with that user's User Permissions.

### 3. Rights, plainly

| Call | What it checks | What it does not |
|---|---|---|
| `run_report` | the caller's right to the report's record type; the filters the user may use | ⚠ on the v15 release customers run, a `user` named in the call: the report is read **as that user** (their filters and their User Permissions); a v16 site ignores it |
| `run_report` with `prepared_report_name` | the right to run the report named in the call | ⚠ that the run belongs to that report or to the caller: a named run is read whole |
| `prepare_report` | nothing | ⚠ any signed-in user may queue any report and read its output, filtered by their User Permissions |

The calls behave this way on the retailer's site; iVendNext offers them under iVendNext names, and the names add no rights. A report's code may check more, as the caller.

### What was proven where

- **A sandbox site** (2026-10-21, POS 2.0.0.658, the Administrator's key): `run_report` on *Total Stock Summary* answered 4 columns and 59 rows; on *Stock Balance* (a prepared report) it answered `doc: null` before any run; `prepare_report` answered a run's name, the run was *Completed* within seconds and owned by the caller; `run_report` then read it by its filters (60 rows, 16 columns) and by its name (60 rows); a second `prepare_report` made a second run. Both runs were deleted, and their files with them. A report switched off on the site was refused.
- **The product's tests** (2026-10-16): a caller naming another user reads that user's last run; `prepare_report` queues for a user with no report right; the three documents built from their source; `ignore_permissions` dropped from a web call.
- **Not run on a sandbox:** a call naming another user, a user with fewer rights, and a report's extra checks.
