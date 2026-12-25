---
id: finance-stays-in-your-erp
title: Finance stays in your ERP: the ledger, payables, fixed assets, budgets and treasury
area: integrations
topic: erp
asks: General ledger, accounts payable, fixed assets, budgets, treasury and supplier rebates for the whole company
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: guide/10_integrations.md
sample: none
request: -
app: ivendnext_sap_s4hana = SAP S/4HANA; ivendnext_acumatica = Acumatica; ivendnext_sage_300 = Sage 300; ivendnext_sage_x3 = Sage X3
related: erp-sap-s4hana, erp-acumatica, erp-sage-300, erp-in-step-both-ways
verified: read 2026-12-25 · the help site's *Which systems connect today* (page checked 25 Dec: SAP Business One *Coming soon*, Sage 300 and Sage X3 *Available*); not run on a site
---
## What you build
Nothing in iVendNext: the company's finance stays in its own ERP, and iVendNext runs the stores. Our connector for the customer's ERP takes items, prices and customers from it and sends the stores' sales and returns into it, with the payments and stock moves each connector's own card lists, so the ledger, payables, fixed assets, budgets and treasury are kept where they are kept today.

## Limits
- Connectors available today: SAP S/4HANA, Acumatica, Sage 300 and Sage X3 (their own cards list what each sends). SAP Business One, NetSuite and Business Central are coming, with no date; any other ERP is connected by a partner's outside app (the card *erp-in-step-both-ways*).
- iVendNext keeps what a store needs: each till's takings, cash, stock and the store's own purchase receipts. The company's accounts are closed in the ERP.
- Supplier rebates, supplier portals and payment runs are the ERP's.

## Tell the customer
iVendNext does not replace your finance system: your ERP keeps the ledger, payables, fixed assets, budgets and treasury. Our connectors for SAP S/4HANA, Acumatica, Sage 300 and Sage X3 send your stores' sales and returns into it; for another ERP a partner builds the link.
