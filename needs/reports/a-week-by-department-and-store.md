---
id: a-week-by-department-and-store
title: Which department holds a store back, week by week
area: reports
topic: reports-and-bi
asks: See each Monday how each department and each store sold last week against the same week last year in the same stores and against the plan, which department holds a store back, and where the season ends at this rate; with sales value, margin, sell-through, stock turn and ABC classes
status: ready-with-limits
door: partner-page
blocked-by: -
recipe: recipes/assortment_planning.md
sample: samples/s94_assortment_planning
request: -
related: open-to-buy-by-category
verified: 2026-12-26 · laptop (773 tests, 577 of 577 canaries RED) · our test bench, on the code of release 27.1.0 (a week and the same week a year ago by the product's own invoices against a hand sum, a return and a store that opened since among them; a month's sales against the site's own two reports; the stock at a week's end against *Stock Balance*; a till's sale before its day is closed and after; what a store is asked for, and the department that holds it back; stock turn against the ledger; sales value, margin and class of each item against the database's own sum; a week that starts on another day; 3 million stock ledger lines and 1.2 million till lines; as planner and reader)
---
## What you build
A page in Desk with last week by category: sales and units beside the same week last year, the change in the stores that sold in both, the plan, and the stock at the week's end. A press on a category lists its stores, the one furthest behind first. A press on a store lists its categories, each beside what the plan asks of it, and a press on one of those the styles and sizes behind it. Below stands one category week by week, with where its season ends at the rate of the last four weeks. Your service asks the site for sums of its sales, never for a sale. Two reports list stock turn by category and the items that make most of the sales.

## Limits
- It needs release 27.1.0.
- The plan is for the whole chain, by category and month. What it asks of one store is that store's own last year, moved as the plan moves the category. It is not a target typed for the store.
- A store that opened within the year is shown and not compared.
- Which department a store sold in is worked out for one week or the last four, when somebody asks.
- *At the rate of the last four weeks* is arithmetic, not a forecast.
- In the first year on iVendNext there is no last year here.

## Tell the customer
On Monday morning you open one page and see how each department sold last week against last year and against your plan. You press the store your manager asks about, and see which of its departments is behind, by how much, and which styles and sizes it was. For any category you see where the season ends if it goes on like this, and how many weeks of stock are left.
