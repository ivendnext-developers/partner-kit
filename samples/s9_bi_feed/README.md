# S9: BI feed

This sample is a small program that copies the retailer's sales, lines, payments and returns into a data warehouse file for business intelligence (BI), and picks up where it stopped. It reads from the event feed, the list of changes iVendNext publishes for an app to follow. So it copies nothing twice, and a crash leaves each sale copied once or not at all. It checks each day's total against the till's end-of-day figure. The result is a warehouse file and CSV files on the analytics team's machine, not a screen.

**Industries:** every industry

**When to use it:** reports or dashboards outside the retailer's iVendNext need the retailer's sales, kept up to date and checked against the till's end-of-day figures.

## Start from it

**Copy by hand: not an app made here.** Copy `samples/s9_bi_feed/` into your repository and run `bi_feed.py` on your machine.

## What to change

What a partner usually changes:

- **The warehouse:** the `SCHEMA` and the writes in `bi_feed.py`, if your reports want other columns or another database than the SQLite file.
- **What is exported:** the `export` command's CSV files.
- **The feed's name:** `--app`, the Registered Application the feed follows.
- **The starting day:** `--since` on `control`, `backfill` and `rebuild`.

More: the [recipe](../../recipes/bi_feed.md).

**The customer sets:**

- a user for the feed, with a separate role that can read POS Invoice and POS Closing Entry, and read and write the event log ([integration user](../../recipes/integration_user.md));
- a Registered Application (this sample calls it `PP BI`) that names that user and follows POS Invoice.

## Run it

```bash
BI_KEY=… BI_SECRET=… python3 samples/s9_bi_feed/bi_feed.py control --base https://shop.example --warehouse state/bi.sqlite --since "2026-10-04 00:00:00"
python3 -m unittest discover -s samples/s9_bi_feed/tests -p 'test_*.py'
```

`run` picks up what is new, `backfill` catches up after a gap, `rebuild` starts a fresh file, `export` writes the CSV files and `control` names a day that does not match the till's closing.

## Versions

### 1.0.1

- **An order counts once.** The warehouse had an order, each change of it, each payment on it and its hand-over as sales, so the day's totals were too high. An order is now one sale, as it was last changed, on the day of that change. The order that a change replaced has the status `replaced`; a hand-over is a `delivery` and a payment on an order a `payment` (`kind`), and the control totals leave them out. Two new columns, the last in `sales.csv`, say what the till booked: `mode` and `replaces`. `lines.csv` and `payments.csv` still have the rows of every document: join them to `sales.csv`, keep the status `booked`, and for units the kinds `sale` and `return`. If you copied S9, take `bi_feed.py` again and run `rebuild --since` your first day: it replaces the whole file, and the rows of a file made before keep their old kind until then.
- `rebuild` and `backfill` name 80 invoices in one read, not 200: a site refuses an address over 4,094 bytes.

### 1.0.0

- First version in the kit: sales, lines, payments and returns into a warehouse file, picking up where it stopped.
- The set-up steps say the install makes a separate user for the app (POS 2.1.0.667 or later).
