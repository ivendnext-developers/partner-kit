---
id: plan-a-seasons-markdown-in-steps
title: End a season in steps, and see what each step sold
area: prices
topic: promotions
asks: Mark seasonal lines down in steps at the stores that need it, with the stock and what it cost beside each line, an approval, the tills changing by themselves, and what each step sold
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/season_markdown_plan.md
sample: samples/s95_season_markdown_plan
request: -
related: expiry-markdown, this-weeks-tag-colour-markdown
verified: 2026-12-25 · laptop (147 tests, 119 of 119 canaries RED) · our test bench, on the code of release 26.12.0 (a plan set up at a real till, changed while it ran, put right after an edit by hand, stopped, and ended with its results; 300 styles in six sizes at 40 stores)
---
## What you build
One record in iVendNext Desk, your manifest's own: the stores, up to four steps and up to 300 lines. A button reads stock, cost, prices and sales, and writes every figure of the plan, with what stands in the way of its approval. Once it is approved, your service sets each step up as a promotion with its own dates, tells each store its prices, and after the last day adds up what each step sold.

## Limits
- A step is a promotion: the ticket price, the shelf label and a price checker do not change.
- Goods brought back without their receipt are offered at the full ticket price on release 26.12.0, and at what the item sells for today from release 27.1.0.
- Percentages off the ticket price, never a new price such as $39.99.
- Goods sold by weight or length are left out.

## Tell the customer
You pick the lines and the stores, and type the dates and how deep each step goes. The plan shows what the stock is worth at every step, how it stands against cost, and which lines would sell at a loss. After your manager's yes every till charges each step from its day, and each store is told what to sign. It forecasts nothing: every figure is a sum of your own stock, prices and sales.
