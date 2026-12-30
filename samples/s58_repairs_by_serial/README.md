# S58: Repairs (`pp_rpr`)

This app keeps a store's repairs and services in iVendNext Desk, against each unit's serial number (or IMEI). A repair records what the customer says is wrong, the unit's condition and what came with it, the tests run and their results, and the work done and the parts fitted, from the counter to the hand-over. It follows a unit you send on to its maker or a repair centre: where it went, when it is due back, and a bell in Desk when it is late. Every repair shows under its serial number, so the unit's service history is one list. A repair slip with a unit tag prints under the retailer's letter head. The parts leave stock with the engine's Material Issue, which names the repair. The app moves no money: the till charges the repair as a service item. It calls nothing outside.

![A repair: the serial with its item and warranty date, the customer, the store, the dates and the fault](screenshots/02_repair.png)

![A unit sent on to a repair centre: who has it, when it went, the day it is due back and their reference](screenshots/05_sent_away.png)

**Industries:** Electronics and phones, Grocery

**When to use it:** a store repairs or services the units it sells (phones, laptops, appliances), and its repairs are on paper or in a separate system today.

## Start from it

```bash
ivn new acme_repairs --from s58
```

## What to change

What a partner usually changes:

- the repair's fields, tests and parts: the `PP RPR Repair` record type and its tables `PP RPR Test` and `PP RPR Part` in `manifest.json`;
- the steps and who moves them: the workflow's states and `allowed` roles in `manifest.json` (the retailer can change them too: [what holds after that](../../recipes/repairs_by_serial.md#when-the-retailer-changes-the-steps));
- when the bell rings for a unit that is late back: the notification *PP RPR Repair overdue*, one day after *Due back*;
- what a collected repair locks: `locked_fields` of the save rule;
- the slip and the unit tag: the print format *PP RPR Repair slip*, the repair's default;
- the queue: the report *PP RPR Open repairs*;
- the repair's number: the naming series `RPR-`, in the repair's `autoname`.

More: the [recipe](../../recipes/repairs_by_serial.md), which also shows a store how to recall units by serial number, with no app.

**Who needs a licence:** a Desk user for each person who uses it. Customers: none.

**The customer sets:**

- *Read* on Serial No for Sales User and Sales Manager, in Role Permissions Manager, so the counter's form shows the serial's item and warranty date;
- who has Sales User at the repair counter, and Stock User for the parts;
- a Stock Entry Type named *Material Issue*, if the site has none;
- the retailer's name and address on the Letter Head the slip prints under.

## Run it

```bash
ivn check
ivn try
```

## Versions

### 0.2.1

- **The repair slip names the company on a new site.** On a site made new on release 26.12.0, the default letter head prints the record's company and its type's name. This record holds no company, so the head read *None* and *PP RPR Repair*. It now reads the company of the store, and no code. A letter head of the retailer's own prints as they made it, less that name. In a copy, take the first line of the print format: [A print under the letter head](../../recipes/manifest.md#a-print-under-the-letter-head).
- The print format alone: nothing new to agree to.

### 0.2.0

- **A unit sent on to a repair centre.** A new step, *At the repair centre*: **Send away** leads to it from *Received* and *In repair*, once **Sent to** and **Due back** (today or later) are filled and saved; **Back from repair centre** leads to *In repair*. **Sent on** and **Their reference** are optional. If the unit is still away the day after *Due back*, the person who took it in gets one bell in Desk. *Open repairs* shows where a unit went and when it is due back, and the lock holds the four fields once the repair is closed. A repair that never leaves the store takes the same presses as before.
- **The steps are the retailer's to change, after the last one too.** With a step of the retailer's own after *Collected* or *Cancelled*, a finished repair came back on *Open repairs*, could be changed again, and its slip lost the work (since 0.1.0). The workflow now writes a hidden mark, `finished_as`, at those two states and clears it at the others. The report, the slip, the bell and the form go by the state or the mark. The lock itself names states: the retailer adds theirs to it ([how, and what to do before an update](../../recipes/repairs_by_serial.md#when-the-retailer-changes-the-steps)).
- ***Open repairs* opens for whoever keeps stock.** Their role, *Stock User*, had *Read* on repairs and not *Report*, so Desk put them on the plain list. The role now has both. On release 26.12.0, a site that changed the rights on *Repair* itself ticks **Report** for **Stock User** by hand after it.
- The app is now called *Repairs*. Its id, prefix and record types stay.

### 0.1.4

- The workflow opens laid out in the Workflow Builder: the manifest carries its picture (`workflow_data`) and each state's and step's box (`workflow_builder_id`). Nothing else changed.

### 0.1.3

- Desk shows plain names (Repair, Received, Start work, Hand over) through the manifest's `translations` block, so a search for *repair* finds the record. The stored names are unchanged: an installed site keeps its records.

### 0.1.2

- The repair slip says *Taken in at* with the store's name (a read-only *Store name* field), not the warehouse's record name with the company suffix. A slip saved before the update prints the old name until someone saves it again.

### 0.1.1

- A repair for a customer made in Desk shows that customer's Mobile No in a new *Customer's mobile* field (Desk hides *Customer's phone* while it is empty).
- *Print* opens the repair slip, not the plain layout (the repair's default print format).

### 0.1.0

- First version in the kit: repairs recorded against each unit's serial number, from a manifest only.
