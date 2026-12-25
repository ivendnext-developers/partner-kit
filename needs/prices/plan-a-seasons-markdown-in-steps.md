---
id: plan-a-seasons-markdown-in-steps
title: Plan a season's end in steps, and see what each step is worth
area: prices
topic: promotions
asks: Decide which seasonal lines to mark down at which stores, when and how deep, with the stock, what it cost and what it has sold beside each line
status: ready-with-limits
door: desk-action
blocked-by: -
recipe: recipes/season_markdown_plan.md
sample: samples/s95_season_markdown_plan
request: -
related: expiry-markdown, this-weeks-tag-colour-markdown
verified: 2026-12-25 · laptop (69 tests, 48 of 48 canaries RED) · our test bench, on the code of release 26.12.0 (two worked examples to the cent, tax in the price and added; an outlet's own list; a price dated inside a step; a sale rung before and after its day was closed; 300 lines at 40 stores)
---
## What you build
One record in iVendNext Desk, your manifest's own: the stores, up to four steps and up to 300 lines. A button reads stock, cost, prices and sales, and writes every figure of the plan, with what must be put right before it is approved.

## Limits
- It plans. It changes no price and sets up no promotion: the recipe says what your app sends to put a step on the tills.
- Percentages off the ticket price, never a new price such as $39.99.
- Goods sold by weight or length are left out.

## Tell the customer
You pick the lines and the stores, and type the dates and how deep each step goes. The plan shows what the stock is worth at every step, how it stands against cost, and which lines would sell at a loss. It forecasts nothing: every figure is a sum of your own stock, prices and sales.
