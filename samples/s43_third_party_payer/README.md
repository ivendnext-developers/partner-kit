# S43 — Third-party payer (`pp_icp`): an insurer, or anyone else, paying part of a sale

In many markets a pharmacy cannot sell to most of its patients without their insurer: the insurer pays part of the sale and the patient pays the rest. The same shape serves an optical plan, and a company paying for what its staff buy. This app is one payer service for any third party that pays part of a sale. Its payers, plans, formularies and members are records the retailer fills. It answers the till's payer door line by line, so the customer pays only their share, makes a claim from each sale, files the claims as a file, and follows each claim to payment. The payer's share plus the customer's always equals the sale, to the minor unit.

**Industries:** Optical, Pharmacy

The first data set is one generic insurer, a sample and not a real insurer: a partner replaces it with each real payer's terms. A second data set, a company paying 70% of what its staff buy, loads with no code change.

**When to use it:** a third party pays part of a sale, the retailer claims it afterwards, and the customer pays only their share at the till.

## Start from it

```bash
ivn new acme_payer --from s43
```

## What to change

What a partner usually changes:

- the payers, plans and formularies: the data set files in `datasets/` (`generic_insurer.json`, `corporate_account.json`); `python3 samples/s43_third_party_payer/dataset.py records datasets/generic_insurer.json` lists the records a set makes;
- how a sale is split: `copay.py`;
- how claims are made, filed and matched: `claims.py` and `service/app.py`;
- the service's address: `allowed_urls` and the payer service's endpoint in `manifest.json` name the sample's test address; write your own.

More: the [recipe](../../recipes/third_party_payer.md).

**The customer sets:** where a payer needs each line's dose and frequency, a line detail named *Frequency* (a Transaction Item Attribute, active) beside the counter-rules app's *Dose*, both typed on the till's line, which the claims read; the clearing mode (its own mode of payment of type Custom, named in the payer service's settings as `clearing_mode`, and on each payer till's POS Profile), *May Sell on a Payer* on the cashiers' Retail Permission, and the payers and members. The role **PP ICP Integration** needs no read from the retailer's administrator: the install gives it read on POS Invoice and Sales Invoice, the two record types the feed follows, and the manifest's `role_rights` give read on Retail Payer Record, Item, Item Price, Price List and Customer. The role **PP ICP Claims Clerk** is the one you give whoever enrols members and files claims; the manifest's `role_rights` give it *Select* on Customer, so the *Customer* box of a new plan member or payer lists the store's customers to pick from. *Select* fills that list only, with what the customer search shows for each customer: its ID (its name, unless your customers are numbered by a series), group, territory, mobile number and main address. The clerk cannot open a customer's record or read anything else on it. Plans and formularies pick a price list, items and item groups, which the clerk's role does not read: your administrator makes them, as the payers. **Needs POS build `2.1.0.691` or later:** on an earlier site the install warns `role_rights` as unknown and skips it, and gives the feed's user no read and the clerk no *Select*, so the events wait (a build older still stops the install at the payer service, whose `line_net` it does not know); the service's log says which record type was refused (`ivn logs`). Members and claims are health data for a pharmacy: run the service where the retailer's country's law lets that data go.

**Switching the payer on (once, after the install):** the install leaves the payer service off until the store names its clearing mode, which a manifest may not carry. In Desk, open **Retail Extension Subscription** *Third-party payer* and add `clearing_mode` to **Settings for this extension point**, naming the store's own mode of payment. Keep the two settings already there (`bill_back_role`, `line_net`) as they are: changing `line_net` clears the consent. The settings then read:

```json
{"bill_back_role": "PP ICP Integration", "line_net": true, "clearing_mode": "Billed to payer"}
```

Then tick **Enabled** and save. Only one payer service may answer a POS Profile: if another payer service is on for the same tills, give each its own tills in **Only for these POS Profiles**, or switch the other off; otherwise the save says *One payer service per POS Profile*.

**A discount on the whole sale:** on prices without tax the service asks the till for each line's net (`line_net` in `manifest.json`) and puts the discount on the amount's basis with the line's own ratio, so the plan is billed to the cent. This is exact when every tax on the line is a percentage of its net; a fixed charge's share over-states the discount's tax. A till that does not send the net gets the older reading, which under-reads the discount's tax by up to the co-pay on it.

**A medicine the plan does not list:** when the plan names a price list, an item the list does not carry, or carries at zero, is the customer's to pay in full, on the same sale: the plan's leg shows the plan's share of the lines it lists, and the rest, the co-pay and any medicine off the list, stays as the customer's balance on the same sale, paid with their own tender. From POS build 2.1.0.749 the split names it: the cashier reads the service's message (*⟨item⟩ is not on ⟨payer⟩'s list: the customer pays it.*, or *has no price on* for a zero) under the payer's leg; before that build no screen names it. The till keeps that line at the price it gives it without the plan (the customer's own default list, else the store's). A sale with no line on the list is *no cover*: sell it without the payer. On a plan *Returned whole or not at all*, a return that takes any line the plan paid part of takes every line it paid part of, each in full; the line the customer paid in full is not part of that and comes back on its own (from POS build 2.1.0.749; before it, a return took back every line of the sale). The off-list line otherwise lives under the payer sale's rules: a plan that switches the store's promotions off switches them off for that line too; and a tender with a payment discount is refused on a payer sale.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Choose an insured customer, press Pay, then press Payer on the payment screen.
- The payer's share is taken as one line; the customer pays the rest.
- Close the till day when you are done.

## Versions

### 0.5.6

- **On a plan *Returned whole or not at all*, a medicine the customer paid in full comes back on its own** (POS build 2.1.0.749 and later). The till now counts only the lines the plan paid part of: a return that takes any of them takes every one, whole, and the unlisted medicine is no part of that. The plan's field says so in Desk, and the sample's own return rule (`copay.return_split`, which the claims follow) counts the same lines (give it every sale line, a line the plan paid nothing of with a payer share of 0: a filed claim leaves those out), refusing in the till's words: *A sale ⟨payer⟩ paid part of is returned whole: return every line it paid for.*

### 0.5.5

- **A medicine off the plan's list no longer stops the cover.** Where the payer refused the whole sale (*The payer won't cover these lines*) and the pharmacist voided the medicine and rang it again as a second sale, typing the customer, the prescription and the policy twice, the plan now pays its share of the medicines it lists and the customer pays the unlisted one in full on the same sale: the plan's leg shows the plan's share, and the rest stays as the customer's balance. A medicine at zero on the list is the same. A sale with no medicine on the list is *no cover*, as before. The claim bills only the listed lines, as the door booked them. On a plan returned whole or not at all, a return took back the unlisted line too, until POS build 2.1.0.749 (see 0.5.6).

### 0.5.4

- **The claims file names each claim by its sale's own number** (the receipt's, such as `WLD-26-000070`) and each line by its position on the sale (1, 2, …), where it named the till's long reference and the sale line's internal row. A clerk matching a remittance types the sale number in its *Claim* box and picks the claim (the claim is found by its sale). The claim keeps its own reference, which the payer door and the receipt share, and every amount is the one the door booked.
- **Dose and frequency** fill from the sale's line details: the counter-rules app's *Dose*, typed on the till's line for the dispensing label, and *Frequency* where the store has made a line detail of that name. A claim shows its sale's number in Desk (its title), and the clerk finds it by that number. A Desk sale has no line details: the clerk types them on the claim where the payer needs them.
- **One press of *Build claims* reads a busy day.** It reads 500 sales at a time and opens only those that carry a payer leg, where it opened every sale: after 430 ordinary sales it took 17 presses to reach one insured sale; now it takes one. An incomplete claim names its line by position.

### 0.5.3

- The claims clerk enrols members. The role **PP ICP Claims Clerk** gets *Select* on Customer (`role_rights`), so **New Plan member** lists the store's customers in its *Customer* box; before, it said *Not permitted* for Customer and emptied the box on save, and only the site's Administrator could add a member. *Select* fills the list (each customer's ID, group, territory, mobile number and main address), never opens a customer's record. The update asks the administrator's consent for this right. Updating an installed copy needs POS build `2.1.0.696` or later (an earlier build refuses the update with *name a role of your own*; a fresh install works on `2.1.0.691`).

### 0.5.2

- Desk shows plain names (Payer, Payer plan, Claim, Claim batch, Remittance) through the manifest's `translations` block, so a search for *claim* finds the record. The stored names are unchanged: an installed site keeps its records.

### 0.5.1

- **Make the claims file** also attaches the file to its claims batch as a private file named after the batch (`<batch>.csv`), so the claims clerk downloads it from the batch's attachments instead of copying it out of the field. The field keeps the same text. A site whose allowed file types leave out csv still gets the batch, and the press says to copy the file from the field.
- The README shows the exact settings line that switches the payer on, and what to do when a second payer service answers the same tills.

### 0.5.0

- Asks the till for each line's net (`line_net`), so a discount on the whole sale bills the plan to the cent: on a 50.60 sale at a 20% co-pay, 15% tax and 20% off, the plan was billed 0.33 too much before and nothing too much now.
- **The consent text changes.** It now also says *each line's amount before tax and charges*: the service gets each line's net, which the price, discount and amount it already had imply. Updating from the App library keeps the payer service on, and its consent carries over with the new words recorded. Only a store whose administrator edits the payer service's settings by hand in Desk has its consent cleared and ticks it again.
- *Store* where the manifest said *shop*.

### 0.4.0

- The role's reads beyond the feed's (Retail Payer Record, Item, Item Price, Price List, Customer) move into the manifest (`role_rights`), and the install gives the feed's user its two reads, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 0.3.1

- The claims file writes each value as it is.

### 0.3.0

- Reads a payer sale's details from its payer record (POS 2.1.0 build 672 or later): the sale, then the Retail Payer Record it names, each record line matched to its sale line by position. Asks for a read on seven record types.

### 0.2.0

- Installs the payer service on the POS app's payer door (POS 2.1.0 build 667 or later) and the claims clerk's Bill to the customer button, in one manifest.
- Answers in the shipped payer contract, money in whole minor units, checked against the contract's own schema.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.

### 0.1.0

- First version in the kit: an insurer's or a company's share of a sale, split by the plan's rules and claimed from the sales.
