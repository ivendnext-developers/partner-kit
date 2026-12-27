---
id: hold-bill-money-for-the-biller
title: Money taken at the till for another company, kept out of our sales
area: till
topic: payment
asks: Take money at the till that belongs to another company (a bill, a school's fees) and keep it out of our sales income until we pay them
status: ready-with-limits
door: configure
blocked-by: -
recipe: recipes/bill_payments.md
sample: none
request: -
related: pay-a-bill-at-the-till, cash-in-cash-out-and-expenses
verified: 2026-12-27 · our test bench, v16 (Data Import kept both marks on the item; 120.00 beside taxed goods: in the liability account after the close, with no tax on it; a till whose POS Profile names an income account booked the money as sales)
---
## What you build
Nothing: set an item up for each company. The cashier adds it and types the amount, and the money is booked to a liability account of yours, with no tax, in place of your sales income. You pay the company from that account.

1. Add an account under Liabilities. Its *Account Type* is not *Payable* or *Receivable*.
2. Create an item with *Maintain Stock* unticked and no price. In *Taxes*, give it a 0% item tax template that names every tax account your stores charge, with 0 typed in each **Rate**.
3. Set its *Open Price* to 1, and that account as *Default Income Account* for the company, with **Data Import** (update existing records). The Item form does not keep these two on such an item.
4. Leave *Income Account* empty on the POS Profile of each till that sells it: a till that names one books the money as sales.
5. On the cashiers' *Retail Permission*, set **Price Override Lower Limit** or **Price Override Upper Limit** above 0%, or they can type no amount.

## Limits
- Nobody tells the other company: you do, from your own list of the item's sales. To look an account up at the till and pay the company at once, see *Customers pay their power, water or phone bill at the till*.
- The cashier types the account number under **Description** on the *Open price* sheet, and nothing checks it.
- A discount on the sale is taken off this money too, and a loyalty plan rewards it unless you exclude the item's group.
- Reports that total sales count these lines; the ledger does not.

## Tell the customer
The money you take for others sits in its own account, never in your sales income, so what you owe each company is plain to see.
