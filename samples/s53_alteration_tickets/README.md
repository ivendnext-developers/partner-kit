# S53: Alterations (`pp_alt`)

This app keeps a fashion store's ticket for each alteration and each made-to-measure piece, in iVendNext Desk. A ticket has what to do to which garment, the measurements, the fitting, the date the piece is ready and the tailor's progress. The app prints a slip for the customer with a tag for the garment, lists the tickets due, and records who collected each piece. Staff ring the charge and any deposit at the till as before. The app calls nothing outside: no service, no outside address.

![What installing it changes, read before the install](screenshots/01_install.png)

**Industries:** Fashion and footwear

**When to use it:** a store alters what it sells (a hem, a waist, a sleeve) or makes to measure (a suit, a dress), and its tickets are on paper today.

## Start from it

```bash
ivn new acme_alterations --from s53
```

## What to change

What a partner usually changes:

- **The ticket's fields:** `PP ALT Ticket` and its child tables `PP ALT Garment` and `PP ALT Measure` in `doctypes` in `manifest.json`.
- **The measurements:** the list of measures a store or a country uses (`PP ALT Measure`).
- **The steps:** the six states of the workflow in `workflows`; who may edit each (`allow_edit`).
- **The slip and tag:** the print format `PP ALT Ticket` in `print_formats`.
- **The report:** *Tickets Due* in `reports`.
- **The naming series:** `ALT-` in the ticket's `autoname`.

The ticket has no amount: the charge and the deposit belong to the till's sale and order.

More: the [recipe](../../recipes/alteration_tickets.md).

**Who needs a licence:** a Desk user for each person who uses it. Customers: none.

**The customer sets:**

- who gets the role **Sales User** (they take, move and print tickets);
- a Notification on **Ready to collect**, to tell the customer by e-mail or SMS. The app sends nothing itself.

## Run it

```bash
ivn check
ivn try
```

## Versions

### 0.1.6

- On release 26.12.0 the heading of the app's own left menu read *PP ALT*. The prefix now has its plain name in `translations`, as every other name has.

### 0.1.5

- **Print** opens the slip and the garment tag. The manifest named no default print format, so Desk opened its own plain sheet and staff had to choose *PP ALT Ticket* under **Print Format** (since 0.1.0). It is one `property_setters` entry, `default_print_format`.
- The app is now called *Alterations*. Its id, prefix and record types stay.

### 0.1.4

- The workflow opens laid out in the Workflow Builder: the manifest carries its picture (`workflow_data`) and each state's and step's box (`workflow_builder_id`). Nothing else changed.

### 0.1.3

- Desk shows plain names (Alteration ticket, Taken, With the tailor) through the manifest's `translations` block, so a search for *alteration ticket* finds the record. The stored names are unchanged: an installed site keeps its records.

### 0.1.2

- The slip says *Collect at* with the store's name (a read-only *Store name* field), not the warehouse's record name with the company suffix. A slip saved before the update prints the old name until someone saves it again.

### 0.1.1

- The *Ready to collect* field's help text reads as a sentence, not a code condition.

### 0.1.0

- First version in the kit: alterations and made-to-measure tickets, from a manifest only.
