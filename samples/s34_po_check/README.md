# S34: Purchase orders checked by your ERP

This sample is a document check: a service that iVendNext asks before a document is submitted, and that can stop the submit. A distributor's ERP knows things that iVendNext does not: which suppliers are on hold, and how much of the company's monthly purchasing budget is left. This app asks the ERP before every purchase order is submitted, from Desk, an import or the API. If the supplier is on hold, iVendNext does not submit the order. The order stays a draft, with the ERP's reason. An order over the month's budget needs a Purchase Manager's approval. When the ERP finds nothing wrong, iVendNext submits the order with the ERP's order number filled in.

![A draft Purchase Order the check stops at Submit, with the ERP's reason: the supplier has an unpaid invoice](screenshots/01_refused.png)

**Industries:** every industry

## Start from it

```bash
ivn new acme_pocheck --from s34
```

## What to change

What a partner usually changes:

- **Your ERP:** `StandIn` in `erp.py` (and `erp_standin.json`) with a client of your ERP that has the same three methods: `supplier_hold`, `budget_left` and `order_number`.
- **Your service's address:** every `host.docker.internal` address in `manifest.json` (`allowed_urls` and the check's address) is the sample's test address; write your service's address.
- **The rules and words:** `on_check` in `po_check.py`.
- **When your service is down:** the order goes on, with a flag on it. A customer who wants no order submitted without the check sets *When the service is down* to refuse on the record.
- **The field:** `pp_poc_erp_number` in `manifest.json`; the service takes its prefix from `POC_PREFIX`.

More: the [recipe](../../recipes/document_check.md).

**The customer sets:** who may approve an order over the budget: the role **Purchase Manager**, given to those people.

## Run it

```bash
ivn check
ivn try
```

## Versions

### 0.1.2

- The service turns the prefix it is given into the field's form (`PP POC`, `pp_poc` and `ACME DISTRIBUTION POC` each give `<prefix>_erp_number`), so an app made from S34 and another sample fills the ERP number. The manifest is unchanged.

### 0.1.1

- When the service is down, an order goes on with a flag on it, unless the customer chooses to refuse it.

### 0.1.0

- First version in the kit: purchase orders checked by your back-office system, as a document check.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
- The README says to put your service's address in the manifest before you install.
