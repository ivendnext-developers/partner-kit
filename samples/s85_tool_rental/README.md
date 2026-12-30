# S85: Tool rental (`pp_rnt`)

This app keeps a store's rental tools and who has them, in iVendNext Desk. Each time a tool goes out, the counter makes one **Rental**: the tool by its tag, the customer, when it is due back, its condition and what went with it, and a note of the deposit. A rental agreement prints under the retailer's letter head for the customer to sign. When the tool is back, staff fill in **Came back**, and **Take back** closes the rental. **Tools out** lists every rental not yet closed, by the day its tool is due, and the person who made the rental gets one bell in Desk the day after, if the tool is still out. The app moves no money and no stock: the till rings the rental, the extra days and the damage. It calls nothing outside.

![A rental: the tool by its tag with what it is and its store, the customer with their phone, when it went out and when it is due back, its condition, ID seen and the deposit as staff typed it](screenshots/01_rental.png)

![Tools out: four rentals, the one due longest ago first. Desk puts the state in two columns; then come the tool, what it is, the day it is due, and who has it with their phone](screenshots/02_tools_out.png)

**Industries:** Hardware and DIY

**When to use it:** a store rents out tools or equipment by the hour, the day or the week, and keeps who has what on paper cards today.

## Start from it

```bash
ivn new acme_rentals --from s85
```

## What to change

What a partner usually changes:

- the rental's fields: the `PP RNT Rental` record type in `manifest.json` (a meter reading, fuel, a second contact);
- the steps and who moves them: the workflow's states and `allowed` roles in `manifest.json` (the retailer can change them too: [what holds after that](../../recipes/tool_rental.md#when-the-retailer-changes-the-steps));
- when the late bell rings: the notification `PP RNT Late`, one day after *Due back*;
- the agreement: the print format `PP RNT Rental agreement`, the rental's default. The rental terms are the retailer's own, in the letter head's footer;
- the rental's number: the naming series `RNT-`, in the rental's `autoname`.

More: the [recipe](../../recipes/tool_rental.md).

**Who needs a licence:** a Desk user for each person who uses it. Customers: none.

**The customer sets, in this order:**

1. An item for each rental rate, priced in the price list, and one for damage or a lost tool, *Maintain Stock* unticked on each.
2. **Rental tool:** each tool by its tag code, with what it is, its store and the item to ring for its rental.
3. *Is Desk User* on each person at the rental counter; *Retail Cashier* is the role they need. People who also hold *Retail Manager* keep the list of tools, close a rental as not returned, cancel and reopen.
4. A **Letter Head** for rentals with the retailer's terms in its footer, chosen when they print. If the site has no letter head yet, make the usual one first: Desk makes the first one the default for every document.

## Run it

```bash
ivn check
ivn try
```

## Versions

### 0.1.1

- **The rental agreement names the company on a new site.** On a site made new on release 26.12.0, the default letter head prints the record's company and its type's name. This record holds no company, so the head read *None* and *PP RNT Rental*. It now reads the company of the store, and no code. A letter head of the retailer's own prints as they made it, less that name. In a copy, take the first line of the print format: [A print under the letter head](../../recipes/manifest.md#a-print-under-the-letter-head).
- The print format alone: nothing new to agree to.

### 0.1.0

- First version in the kit: rental tools, rentals and their return, from a manifest only.
