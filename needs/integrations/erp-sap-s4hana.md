---
id: erp-sap-s4hana
title: An ERP on SAP S/4HANA
area: integrations
topic: erp
asks: Our SAP S/4HANA, with or without SAP Retail, sends articles, prices and customers and receives the stores' sales and stock moves
status: ready-with-limits
door: our-connector
blocked-by: -
recipe: guide/10_integrations.md
sample: none
request: -
app: ivendnext_sap_s4hana = SAP S/4HANA
verified: read 2026-12-13 · the App library's SAP S/4HANA card; not run on a site
---
## What you build
Our SAP S/4HANA connector, an App library app sold by key, speaking SAP's standard IDocs through the customer's own middleware. It brings articles with units, EANs and tax codes, prices, the category hierarchy, customers and exchange rates; it sends each sale and return (as SAP's store receipt, or as an accounting document and goods issue on standard SAP), payments on account, goods receipts, transfers, counts and write-offs. Each document's state shows, from sent to posted in SAP.

## Limits
- Ask us which release carries it for the customer before you quote it: each connector is proved against the customer's own system before it goes live.
- Needs middleware between SAP and iVendNext, run by the customer; nothing is installed in SAP.
- Documents wait until the customer's SAP team confirms the route refuses a document sent twice, and that day is recorded on the setting.
- The first load is sent by the customer's SAP team.
- One connection is one SAP system, client and company code, for one iVendNext company.

## Tell the customer
Our connector exchanges SAP's own standard documents with your S/4HANA through your middleware: articles, prices and customers in, your stores' sales and stock moves out.
