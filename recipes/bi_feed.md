# Feed a data warehouse from iVendNext

This recipe copies the retailer's **sales, lines, payments and returns** into a data warehouse for BI (business intelligence) reports. It copies **only what is new**, so it is an incremental feed. It never misses a record that iVendNext wrote while the feed was down, and its figures **match** the retailer's day-end report. The recipe is for a retailer's analytics team. **Reference implementation:** `samples/s9_bi_feed/bi_feed.py` (Python, standard library only; SQLite and CSV as the warehouse, and the same logic loads any database). It uses the event-feed client (`tools/feed_client/`, `recipes/event_feed.md`).

**When to use it.** Use it when reports or dashboards outside the retailer's iVendNext need the retailer's sales, kept up to date without a full copy every night.

## What it keeps

- `fact_sale`: one row per POS Invoice, with kind (*sale*, *return*, *delivery*: an order's hand-over, or *payment*: a payment on an order), status (*booked*, *cancelled*, or *replaced* by a later change of the order), day, customer, grand total, net, tax, discount, profile, the sale a return is against, and the creation and modified times.
- `fact_line` and `fact_payment`, for every row of `fact_sale`. To add up units or payments, join to `fact_sale` and keep status *booked*; for units, also keep kind *sale* or *return*: a hand-over has the order's lines again.
- A **watermark per record type** (sale, return: the latest `modified` extracted).
- The feed's **seen-set**: the events already handled.

The feed's key is **read-only on the business**: the log (to mark events done), and read on POS Invoice and POS Closing Entry.

## Steps

1. **Give the feed its key**, read-only on the business as above, and set it as `BI_KEY` and `BI_SECRET`.
2. **Run `run` as often as you want.** It picks up what is new from the event feed (below).
3. Check each day against iVendNext with **`control`** (below).
4. If the feed was off, or the file lost its last records, run **`backfill`**. To start a fresh file, run `rebuild`.
5. **Hand the warehouse on with `export`** (CSV).

## Four ways in, one result

| Command | How it picks up |
|---|---|
| **`run`** | the event feed: a sale booked, a return booked or a sale canceled names an invoice. The feed **reads the invoice over the API** (header, lines, payments) and **replaces its rows**. The seen-set and the warehouse are in the **same SQLite file**, and the feed writes both in one transaction. So a kill at any moment leaves each invoice extracted once or not at all, and the event feed hands back what was not marked done |
| **`backfill`** | independent of the feed: for each record type, the invoices **modified at or after its watermark**. Use it when the feed was off, or to fill a gap at the end of the file. An upsert does no harm when it runs twice, so `backfill` reads equal times again |
| **`rebuild`** | a full refresh into a fresh file: every invoice created since a date |
| **`export`** | the warehouse as CSV (`sales`, `lines`, `payments`, `control`): the same bytes for the same data |

## The control total: each day matches the retailer's report

```bash
BI_KEY=… BI_SECRET=… python3 samples/s9_bi_feed/bi_feed.py control --base … --warehouse state/bi.sqlite --since "2026-10-04 00:00:00"
```

The retailer's report for a day is the **POS Closing Entry**: the till's end-of-day figure.
- For each closing, the warehouse adds up the **booked** invoices the closing lists and compares the sum with the closing's grand total. It also names a closing that lists an invoice that the warehouse does not have as booked.
- The warehouse lists an invoice that **no closing lists** apart (`in_an_open_day`), but only after it asks iVendNext and iVendNext still has the invoice **booked**. If iVendNext has it canceled or gone (a cancel event that never arrived), the invoice is a **difference**. Without this check, the warehouse would count revenue that the retailer no longer has.
- A **canceled** sale stays in the warehouse as `cancelled` and **never counts** as revenue. The day's revenue leaves it out, and the closing that the till builds after the cancellation does not list it.

## When the feed is down, and when the till is offline

- **The feed or your process stops:** nothing is lost. The feed hands back everything not marked done, and a kill leaves each invoice extracted once or not at all.
- The file lost its last records, or **starts from a date** the feed never saw: run `backfill`.
- **iVendNext is busy:** events can lag the sale by a minute when the retailer's one background worker is busy.
- **The till is offline:** offline sales arrive late, when the till is back.

## Limits to know before you build

- **An order is one sale.** The till books a change as a new order beside the old one: the old one stays in the file as `replaced`. A hand-over is a `delivery` and a payment on an order a `payment` (the column `kind`); the control totals count neither.
- **Rows are as of extraction.** The feed follows a sale booked, a return booked and a sale canceled. It does **not follow** any other later change to a booked invoice. `backfill` reads again by `modified` if you need other changes.
- `backfill` moves forward from the watermark only. It does **not read again** a row deleted from the middle of the file: run `rebuild` for that.
- Today you **cannot limit the feed grant** to one application (`recipes/event_feed.md` §3).
- The one-transaction guarantee needs the seen-set and the facts in the **same** database.
- The feed does not extract drafts. Payments are the invoice's payment rows (the feed does not net the change given). Other record types (Stock Entry, Customer) are the same pattern with another handler.

## Technical notes

**Proven** on our test bench. The bench has POS Closing Entries, and also back-office Sales Invoices merged from them. The closing is the till's end-of-day figure.

### What the kit has proven (23 checks)
- **Extract:** three sales. Each header total, every line and every payment equals the retailer's record (read back with the BI key); a two-line transaction extracted both lines; the CSV files have one row per record (counts compared, not every value); exporting twice gives the same bytes.
- **Incremental:** four more invoices (two sales, a sale and its return). The warehouse has the old three and exactly those four; the run **did not touch the first three rows** (same extraction time); the return is a return of that sale with negative lines; a second run handles nothing.
- **Killed mid-extract:** the run crashed after 8 handled events and restarted. The result: four invoices once each; line rows equal the retailer's (none lost, none doubled); the seen-set has each event once.
- **Cancelled:** while its day is open the sale is booked and listed as in an open day; after the cancellation (and the day's close) it reads `cancelled`, and the day's revenue leaves it out (the warehouse adds that revenue up from the retailer's totals of the invoices it lists as booked) (the independent check of the day is the closing control below).
- **Control:** every POS Closing Entry since the start matches (5 closings). Canaries: a total one unit off turns it RED and names the closing; an invoice deleted from the warehouse turns it RED and names the invoice; the file put back, GREEN.
- **A rebuild equals the incremental file** row for row (sales, lines, payments, watermarks). One **`backfill`** repairs a file that is missing its last three invoices, with its watermark behind them, so that it equals the full file.

### Limits, stated
- **Rows are as of extraction.** The handler follows a sale booked, a return booked and a sale canceled. It does **not follow** any other later change to a booked invoice (the feed names the change, and the handler ignores it). Measured: after every test day had closed, a full rebuild equaled the incremental file row for row (including each invoice's `modified`), so the day's close changed nothing that the warehouse has. `backfill` reads again by `modified` if you need other changes.
- `backfill` moves forward from the watermark only. It does **not read again** a row deleted from the middle of the file: run `rebuild` for that.
- Today you **cannot limit the feed grant** to one application (`recipes/event_feed.md` §3). Events can lag the sale by a minute when the retailer's one background worker is busy; offline sales arrive late.
- `backfill` is the watermark's use, not a second path for a queue: the feed already hands back everything not marked done. It is for a file that lost its last records, or one started from a date the feed never saw.
- Volume: tens of invoices on the bench; one invoice read per event. `backfill` and `rebuild` read a page at a time (three list calls per page, `recipes/bulk_reads.md`; tested against a stand-in iVendNext, not yet on the bench). SQLite stands in for a warehouse database; the one-transaction guarantee needs the seen-set and the facts in the **same** database.
- The feed does not extract drafts; payments are the invoice's payment rows (the feed does not net the change given); other record types (Stock Entry, Customer) are the same pattern with another handler.
