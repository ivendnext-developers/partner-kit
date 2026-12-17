# S57: Donation intake with a donor receipt (`pp_don`)

This app keeps a charity or thrift store's record of the goods people give it, in iVendNext Desk. A donation records who gave (one of the retailer's customers, a donor typed in at the door, or no one named), what came in (each kind of goods, how many, and its condition), and which store took it in and when. The store gives the donor a **donor receipt**, and nobody can change the donation once the store has given it. When staff put the sorted goods into stock with the engine's Material Receipt, the stock entry names the donation. The app moves no money, changes no stock and states no value for the goods. It calls nothing outside: no service, no outside address.

![What installing it changes, read before the install](screenshots/01_install.png)

**Industries:** Thrift and resale

**When to use it:** a store takes donated goods in at its door, and its donations and receipts are on paper or nowhere today.

## Start from it

```bash
ivn new acme_donations --from s57
```

## What to change

What a partner usually changes:

- **The donation and its goods:** `PP DON Donation` and its child table `PP DON Goods` in `doctypes` in `manifest.json` (kinds of goods, conditions, units).
- **The steps:** the three states of the workflow in `workflows`.
- **The lock:** the save rule in `save_rules`, which locks the donor, store, day and goods once the store gives the receipt.
- **The receipt:** the print format `PP DON Donor receipt` in `print_formats`, including its thank-you sentence, and the donation's default print format in `property_setters`. It states no value.
- **The report:** *Donations* in `reports`.
- **The naming series:** `DON-` in the donation's `autoname`.
- **A tax scheme or a till key:** a partner's version on top; the app has no money field.

More: the [recipe](../../recipes/donation_intake.md).

**Who needs a licence:** a Desk user for each person who uses it. Customers: none.

**The customer sets:**

- the charity's name, registration number and address on the **Letter Head** the store prints with (chosen in the print window);
- who gets **Sales User** at the donation door;
- a **Stock Entry Type** named *Material Receipt*, if the site has none.

## Run it

```bash
ivn check
ivn try
```

## Versions

### 0.2.0
What the donation door's walk asked for: the **Donations** page (the donations, *No receipt yet*, the report); the **Donor** first on a fresh install (an update keeps an installed form's order), the customer's name in the list; **Receipt** *Wanted* or *Not wanted*, so *No receipt yet* lists only the donors waiting (after an update every old *Received* donation counts as waiting); no receipt for a donation that lists no goods (*Give receipt* shows once a row is there) (*What they dropped off*); the words *Donation*, *Door*, *Day* and *1 Box*; a count of today's donations on the page. The listed records, lock and receipt keep their names, so an update keeps every donation.

### 0.1.4

- The workflow opens laid out in the Workflow Builder: the manifest carries its picture (`workflow_data`) and each state's and step's box (`workflow_builder_id`). Nothing else changed.

### 0.1.3

- Desk shows plain names (Donation intake, Donated goods, Give receipt, Donor receipt) through the manifest's `translations` block, so a search for *donation* finds the record. The stored names are unchanged: an installed site keeps its records.

### 0.1.2

- The donor receipt says *Received at* with the store's name (a read-only *Store name* field), not the warehouse's record name with the company suffix. A receipt saved before the update prints the old name until someone saves it again.

### 0.1.1

- *Print* opens the donor receipt, not the plain layout (the donation's default print format).

### 0.1.0

- First version in the kit: donated goods recorded in Desk with a donor receipt, from a manifest only.
