# S57: Donation intake (`pp_don`)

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
- **The steps:** the three states of the workflow in `workflows`. The retailer can change them too ([the recipe](../../recipes/donation_intake.md#when-the-retailer-changes-the-steps)).
- **The lock:** the save rule in `save_rules`, which locks the donor (the customer's name included), store, day and goods once the store gives the receipt.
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

## What a walk on release 26.12.0 met

Walked on two demo sites on iVendNext release 26.12.0 (19 Dec 2026): an update from an earlier version, and a fresh install.

- Staff open the **Donations** page from Desk search (*Donations*). From release 27.1.0 it is also in the *Retail* menu, in the app's group.
- An update keeps every donation; an update from 0.1 also gives each one **Receipt** *Wanted*. If Desk still shows the earlier version's words after the update (*Donation intakes*, or a code such as *PP DON No receipt yet*), choose **Reload** in the user menu; if they stay, the site's words need refreshing by its support (the App library writes the words before its update commits).
- Right after typing in the goods table, the first click on **Save** can do nothing: a second click saves, and Ctrl+S (⌘S on a Mac) saves at the first press.
- *No receipt yet* showed no name in **Donor** for a donor who is one of the store's customers. Since 0.2.1 both reports show the **Customer name** beside **Donor**, and an update brings the column. A customer's donation is still titled by its number in the list and on the form (the title is **Donor**); the list's **Customer name** column names the donor.

![The Donations page: today's count, the donations, No receipt yet and the report](screenshots/05_donations_page.png)

![A new donation on a fresh install: the donor first, then the door, the day and Receipt](screenshots/06_new_donation.png)

## Versions

### 0.4.1

- **The donor receipt names the company on a new site.** On a site made new on release 26.12.0, the default letter head prints the record's company and its type's name. This record holds no company, so the head read *None* and *PP DON Donation*. It now reads the company of the store, and no code. A letter head of the retailer's own prints as they made it, less that name. In a copy, take the first line of the print format: [A print under the letter head](../../recipes/manifest.md#a-print-under-the-letter-head).
- The print format alone: nothing new to agree to.

### 0.4.0

- **A receipt that was given keeps the customer's name.** The donation took the name from the customer again at every save. So after a customer was renamed, or erased, a word typed under **Notes** changed the name on a receipt already given, to *Erased* in the second case. The name is now copied once, when the customer is chosen (`fetch_if_empty` on `customer_name`), and locked with the rest of the receipt. A lock without the first half would refuse every later save, the manager's **Cancel** too ([why](../../recipes/donation_intake.md#the-workflow-and-the-lock)).
- A customer's name corrected before the receipt is given: clear **Customer** on the donation and choose it again.
- An update keeps every donation, with the name it has that day: one that already reads *Erased* stays so. It writes the lock rule again: a retailer that added a state of its own to it adds it once more.

### 0.3.0

- **The steps are the retailer's to change.** With a step of their own before *Receipt given* (a manager checks each donation), a donor waiting there was on no list; with one after it, a given receipt printed *Not yet a receipt* and could be changed. The workflow now writes a hidden mark, `finished_as`, at *Receipt given* and *Cancelled*, and clears it at *Received*. *No receipt yet* lists every donation that has not finished, whatever its step; the receipt and the *Donations* report go by the step or the mark; and on the form a finished donation's donor, store, day and goods are read only (one that finished before this version still takes typing, and the save refuses it, as before). An ordinary donation takes the same presses as before. An update keeps every donation, but it changes the workflow: on release 26.12.0 it writes over steps the retailer added, and on any release a donation already past *Receipt given* comes back to it first ([how](../../recipes/donation_intake.md#when-the-retailer-changes-the-steps)).
- The app is now called *Donation intake*, and its menu in Desk has that heading, not the prefix. Its id, prefix and record types stay.

### 0.2.1

- From the walk of 19 Dec on release 26.12.0: *No receipt yet* and the *Donations* report show the **Customer name** beside **Donor**; the **Customer** help says *type the name in Donor*, true in either order of the form; a search for a donation finds a customer donor by the customer's name. An update brings all three. The title stays **Donor** (filling it from the customer would change a given receipt's locked donor at its next save).

### 0.2.0
What the donation door's walk asked for: the **Donations** page (the donations, *No receipt yet*, the report); the **Donor** first on a fresh install (on release 26.12.0 an update keeps an installed form's order), the customer's name in the list; **Receipt** *Wanted* or *Not wanted*, so *No receipt yet* lists only the donors waiting (after an update every old *Received* donation counts as waiting); no receipt for a donation that lists no goods (*Give receipt* shows once a row is there) (*What they dropped off*); the words *Donation*, *Door*, *Day* and *1 Box*; a count of today's donations on the page. The listed records, lock and receipt keep their names, so an update keeps every donation.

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
