# S19: Unit codes at the scan

This sample lets the till's scan read the retailer's unit codes. It has one record for each unit, with its unique code, its item, its batch, and *Available* or *Sold*. It also has a scan source over that table. A scan source is a table that the till looks up when the cashier scans a code. A scanned unit goes on the sale as its item, with its batch. The till refuses a unit marked *Sold*. The sample is data only: it has no service, and nothing leaves the retailer's iVendNext.

![A unit's code scanned onto a sale with its batch and its code, and a sold unit refused](screenshots/01_unit_scanned.png)

**Industries:** Beauty and cosmetics, Electronics and phones, Pharmacy

## Start from it

```bash
ivn new acme_units --from s19
```

## What to change

What a partner usually changes:

- **The unit's fields:** `unit_code`, `item`, `batch` and `status` on the record `PP UNC Unit` in `manifest.json`.
- **The scan source:** `PP UNC Units` in `manifest.json`, which reads that table.
- **Marking a unit *Sold* and *Available*:** the app does not do this. Your service sets *Sold* after a sale and *Available* after a return, from the event feed (the [event feed recipe](../../recipes/event_feed.md)).

More: the [recipe](../../recipes/unit_codes.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:** the units (one record per unit in Desk, or written by your service), and, if the sale's line should keep the unit's code, **Record the code as** on the scan source, set to one of the retailer's active line attributes.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- In Desk, open Retail Scan Source and open the app's units.
- Scan a unit's code; it goes on the sale as its item, with its batch. Scan a sold unit; the till refuses it.
- Close the till day when you are done.

## Versions

### 0.1.3

- Desk shows plain names (Unit code) through the manifest's `translations` block, so a search for *unit code* finds the record. The stored names are unchanged: an installed site keeps its records.

### 0.1.2

- The README's first lines say that the till refuses a unit marked *Sold*. Nothing marks a unit *Sold* until a step or service of the retailer's marks it. The manifest changes only its version.

### 0.1.1

- The description a chain reads at install says *a chain's own unit codes* and *nothing leaves your site*; no behavior changes.

### 0.1.0

- First version in the kit: unit codes read at the scan, as a scan source.
