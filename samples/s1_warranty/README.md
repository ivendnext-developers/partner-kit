# S1: Warranty check (`pp_wrc`)

When the till books a sale, this app registers a warranty for each covered item, by the item's serial number. It then adds one comment to the sale in iVendNext Desk, with one line for each warranty and a line for each item that is not covered. A return, or a day's roll-up of till sales, registers nothing. A cashier can also press *Warranty* at the till to see how many months an item is covered. The retailer keeps the warranty terms (a covered item or item group, and its months) in Desk.

![A covered phone sold at the till](screenshots/01_till_sale.png)

**What is in it:** a till key, a warranty registered on each booked sale and one list (warranty term).

**Industries:** Electronics and phones, Hardware and DIY

**When to use it:** you want to do something with every booked sale (register it, notify someone, audit it) and show the result to staff on the sale itself.

## Start from it

```bash
ivn new acme_warranty --from s1
```

## What to change

What a partner usually changes:

- **The terms:** the retailer's *PP WRC Warranty Term* records, one for each item or item group (**Applies to**, the item or group, and **Months**). A term set for the item wins over a term set for its group. When the app runs on your server, `service/terms.json` keeps the same terms.
- **The answer the till gives:** `warranty_answer` in `core.py`.
- **The comment on the sale:** `comment_text` in `core.py`.
- **What is registered:** `registrations` in `core.py`, which decides which sale lines count.
- **The app's id:** `IVN_LIBRARY_APP` in `app.json`.

More: the [recipe](../../recipes/point_handler.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets:** the warranty terms. The install creates the role **PP WRC Integration** and a user for the app. It gives the role read rights on Sales Invoice, POS Invoice, Serial and Batch Bundle and Item, and read and create rights on Comment (`role_rights`), so the retailer's administrator has nothing to grant. The app needs POS build `2.1.0.691` or later. An update adds these rights to an app installed before 0.3.3 only on POS build `2.1.0.696` or later.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- In Desk, add a warranty term for an item. Start a sale with that item and press Warranty; the till names the item and its months.
- Sell it and scan its serial number. The item must be sold by serial number and have a serial in stock. The store's till profile must have a till theme (POS Studio), because a till key reaches only those tills; a site's move to release 27.1.0 gives a profile without one the theme *Standard*. Within a few minutes, the warranty's comment shows on the sale in Desk.
- Close the till day when you are done.

## Versions

### 0.3.8

- **One term for each item, and one for each item group.** A second term was taken without a word, and the row read last won. Now it is refused with the item's name (*Item PHONE-1 is already on another Warranty term.*): open that term and change its months. A term with no item, or no group, is refused too. Four save rules of the manifest do it (`unique_across` and `required_when`), so an import and an API write are held as well. Two terms from before both stay, and the service still takes the one it reads last: delete one of them (a System Manager can). **Item** and **Item group** are now filters above the list. Manifest 0.3.6; the service is unchanged.

### 0.3.7

- **An order gets its warranty once, when the goods leave.** The app wrote a comment on an order (*no serial numbers on the line*), registered the warranty at its hand-over, and handled the hand-over's Sales Invoice again. It now skips an order, a payment and that invoice, and registers at the hand-over; a line paid for now and collected later waits for its hand-over too. An order that the back office delivers and bills gets its comment on that invoice, as before; if the till hands over part of the same order on the day of that invoice, the invoice is taken for the till's and gets none. No new right; the manifest is unchanged.

### 0.3.6

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 0.3.5

- The hosted service now starts its first pass on a site at the install. A sale rung up between the install and that first pass now gets its warranty too; before, it got none. The manifest is unchanged.

### 0.3.4

- Desk shows plain names (Warranty term, Warranty terms) through the manifest's `translations` block, so a search for *warranty* finds the record. The stored names are unchanged: an installed site keeps its records.

### 0.3.3

- The role's rights move into the manifest (`role_rights`): read on Sales Invoice, POS Invoice, Serial and Batch Bundle and Item, and read and create on Comment. A sale gets its warranty comment right after the install, and the retailer's administrator has nothing to grant. Needs POS build `2.1.0.691` or later; an update adds the rights from `2.1.0.696`.

### 0.3.2

- The description says *your store's iVendNext* where it said *the shop*. No logic changed.

### 0.3.1

- The app writes its status to the log. The two admin routes and their token are removed. The app reads every warranty term, not only the first thousand.

### 0.3.0

- As an app we host, it registers warranties too: a scheduled pass over each site's booked sales (`service/hosted.py`, `service/register.py`).

### 0.2.0

- New app makes it into an app we host: the *Warranty* till key, reading the retailer's terms (`service/hosted.py`, `app.json`).

### 0.1.0

- First version in the kit: a warranty check against your service, connected to the retailer's iVendNext.
- The app treats a cut-short answer from a retailer's site as an unknown outcome, like a site that cannot be reached, and does not crash.
- The set-up steps say the install makes a user for the app (POS 2.1.0.667 or later).
