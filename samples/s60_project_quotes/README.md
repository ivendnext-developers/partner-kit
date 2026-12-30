# S60: Building projects (`pp_pqt`)

This app keeps a hardware or DIY store's builder projects in iVendNext Desk. A builder buys for a project: the store quotes the project's materials, the builder takes all or part of the quote, and the goods go to the site as the work reaches each stage, over months and several orders. iVendNext already quotes, orders, takes deposits and delivers an order in parts, but no record keeps the builder's project together. This sample adds one record per project, a **Project** field on the quote, the order, each delivery and the invoice, a **Stage** on their lines, and a **project sheet** that lists the project's documents together. The app moves no money and no stock, and calls nothing outside.

![What installing it changes, read before the install](screenshots/01_install.png)

**Industries:** Hardware and DIY

**When to use it:** a store sells to builders or contractors whose projects run over several quotes, orders and deliveries, and today it keeps each project on paper or in the builder's purchase order numbers.

## Start from it

```bash
ivn new acme_projects --from s60
```

## What to change

What a partner usually changes:

- **The report named by the card's title:** `PP PQT Projects` and its word in `translations` (*Building projects*) carry the card's title, so Desk's search finds the app by it; change them together with the title.
- the project's fields and stages: the `PP PQT Project` record type and its table `PP PQT Stage` in `manifest.json`;
- the project and stage fields on the documents: `custom_fields` in `manifest.json`. One field name on every document carries the project down Desk's Create chain, where each document is made from the one before; the till's POS Invoice uses a different field name;
- the project sheet: the print format *PP PQT Project sheet*, which reads each document type with `ivn_rows`;
- the project's number: the naming series `PQT-`, in the project's `autoname`.

More: the [recipe](../../recipes/project_quotes.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets:**

- who keeps the projects: Sales User for the trade desk, Stock User for whoever sends goods out, Accounts User for accounts and for naming a booked till sale's project, and Retail Manager to see every section of the sheet;
- the retailer's name and address on the Letter Head the sheet prints under.

## Run it

```bash
ivn check
ivn try
```

## Versions

### 0.1.5

- **The project sheet names the company on a new site.** On a site made new on release 26.12.0, the default letter head prints the record's company and its type's name. This record holds no company, so the head read *None* and *PP PQT Project*. It now reads the company of the store, and no code. A letter head of the retailer's own prints as they made it, less that name. In a copy, take the first line of the print format: [A print under the letter head](../../recipes/manifest.md#a-print-under-the-letter-head).
- The print format alone: nothing new to agree to.

### 0.1.4

- **The app is called *Building projects*** (until now *Project quotes and deliveries by stage*): a shorter name that matches its record, *Building project*. The heading of its menu in Desk had shown the code *PP PQT*; `translations` now words it. The app's id, prefix and record types are unchanged.
- **The sheet no longer says *None yet.* of documents the reader may not see.** A salesperson with *Sales User* alone may not read invoices, nor till sales on a site made new on release 26.12.0, and `ivn_rows` answers no rows either way. A deposit paid at the till then read *At the till: None yet.* A section with nothing to show is now left out, and the sheet's last line says that it lists only what the person printing may see.

### 0.1.3

- A search in Desk for the card's title, *Project quotes and deliveries by stage* or any start of it, now finds the projects: the manifest adds a Report Builder report, *PP PQT Projects*, worded with the title in `translations`. It lists every project; who sees a project still depends on the read right on the record.

### 0.1.2

- *Print* on a project opens the project sheet: the manifest makes *PP PQT Project sheet* the record's default print format (a `default_print_format` property setter), so the sheet prints without picking it from the list.
- Desk shows plain names (Building project, Building project stage, Project sheet) through the manifest's `translations` block, so a search for *building project* finds the record. The stored names are unchanged: an installed site keeps its records.

### 0.1.1

- The project sheet shows the store's name (a read-only *Store name* field), not the warehouse's record name with the company suffix. A sheet saved before the update prints the old name until someone saves it again.

### 0.1.0

- First version in the kit: a builder's project across its quotes, orders and deliveries in stages, from a manifest only.
