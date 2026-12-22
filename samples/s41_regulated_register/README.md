# S41: Regulated stock register (`pp_rsr`)

A retailer who sells regulated stock keeps a legal register that an inspector can ask for at any time: a pharmacy's poisons and controlled-drug books, a liquor or tobacco register, or a duty-free ledger. This app keeps the register for them. Each market's books are a **data set**: a file that says which book, which items, which movements, which columns and which printed layout. So a second market is a new data set file, with no code change. The app writes each line in the same save as the sale or the receipt, numbers it without a gap, and never edits it.

![The purchaser's slip for a Desk sale, printed from the sale: the Poisons Book's entry number, the item, the quantity and the date](screenshots/01_purchasers_slip.png)

The first market is Kenya's three pharmacy books, in two data sets: the Poisons Book and the Prescription Book (`ke_pharmacy`), and the NPP Ledger Book (`ke_npp`), with the routing Kenya's law asks for. Seven more markets follow as data sets: Jordan, Nigeria, the UAE's Abu Dhabi, Saudi Arabia, Egypt, Ghana and Mexico. Every layout is a starting point, not certified for the country: a partner certifies it for a market, changes it, or adds a market.

No liquor or customs book ships with it: a state's liquor register or an airport's customs ledger is a partner's data set, made the same way.

**Industries:** Pharmacy

**When to use it:** the retailer's law names a book and its columns, and the book must have every sale or receipt of certain stock, in order, never edited.

## Start from it

```bash
ivn new acme_register --from s41
```

## What to change

What a partner usually changes:

- another market or another trade: copy `datasets/ke_pharmacy.json` (`datasets/ke_npp.json` for a book that keeps a balance and reads a receipt's number). Read the market's legal instrument (its law or regulation) and write its books. A line has six detail slots, so books that need more than six between them go in two data sets, as Kenya's do. Run `build.py` and the tests, then build a retailer's copy with `build.py --sets <id> --out <folder>`;
- certify a layout: set `certified: 1` in the data set once checked against the market's instrument, and change its `notice`;
- the printed layouts: `layouts/register.html` and `layouts/purchaser_slip.html`.

Name the pharmacy counter app's drug schedules and their axes exactly as each data set's `classes` and `class_source.axis` read them: a misnamed one installs cleanly and writes nothing to the book.

More: the [recipe](../../recipes/regulated_register.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:** which of their market's books to switch on, the register stores on each book before the first sale, each item's opening count, and who has the role **PP RSR Register Approver**.

**The purchaser's slip**, where a book asks for one. From POS build 2.1.0.748, the till's receipt screen offers **Purchaser's slip** after an online sale that wrote a line in the book. It offers the slip to anyone who may read the book's entries. For a till sale of Kenya's Poisons Book, it prints *PP RSR ke_pharmacy poisons slip till*. For a Desk sale, a sale taken offline (print it once it has sent), or a till sale on an older build, open the sale in Desk, choose *Print* and the format named for the book's slip (*… slip Desk* for a Desk sale). The slip lists the sale's entries that the person printing may read. For anyone who may not read the book's entries, it says the sale has none they may read.

To let pharmacists who are not approvers print the slip, and see it offered at the till, open Desk's *Role Permissions Manager*. Pick *Retail Register Line*, press *Add A New Rule* for their role at level 0, keep *Read* and untick *Export*. Level 0 is what the slip prints (item, lot, quantity, date), with the prescriber, the prescription number and who dispensed. The purchaser's and the patient's name, address and details are at level 1, which only a book's approver role reads, unless you give another role that level. The rule covers every store's entries; a *User Permission* on Warehouse limits a pharmacist to the entries of their store.

Install the pharmacy counter app (0.2.4 or later) first. The books read its drug schedules, prescriptions and patient records, and Kenya's Prescription Book reads the prescriber's address that the app keeps. To print a book in its market's layout, choose the print format named by its data set: *PP RSR ke_pharmacy* for Kenya's Poisons Book and Prescription Book, *PP RSR ke_npp* for its NPP Ledger Book.

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- Sell an item the register covers; the till asks for the register's sale details.
- In Desk, open the register's book for that day; the sale is in it.
- Close the till day when you are done.

## Versions

### 0.3.1

- The register's page opens on two lines: count each regulated item at month end, and print the day's pages with *Print book* on each book at close. The customer decides who can read the purchaser's slip (above).

### 0.3.0

- Each data set now has one print format, which prints each of its books; before, each book had a separate one. Every market's books now fit the App library's limit of 256 KB, so the library can list Kenya's beside Mexico's, Nigeria's and Ghana's. Print a book with its data set's print format.
- Kenya's NPP Ledger Book is now a separate data set, `ke_npp`, with a *Note* slot read from the document's Remarks and printed in its *Remarks* column: a loss written off by a stock entry prints its reason.
- Kenya's Prescription Book reads the prescriber's address that the pharmacy counter app (0.2.4) keeps on the prescription and fills at Pay, so the app no longer marks its lines incomplete for lack of it.
- Kenya's books take new ids: `ke_pharmacy.poisons`, `ke_pharmacy.prescriptions`, `ke_npp.npp_ledger`. An update may change nothing in an installed book except to add a detail slot. So on a site that kept Kenya's 0.2.3 books, the update switches them off, with their entries, and the site switches on the new ones right after the update. Sales in between enter no book, so map the new books' register stores and count the ledger's opening balances first. A Kenyan copy is built with `--sets ke_pharmacy,ke_npp`.
- Every market: update the pharmacy counter app to 0.2.4 before this version. The update installs Kenya's books, switched off, on every site, and the site checks each book's sources, the counter app's *Prescriber Address* among them.
- An update keeps 0.2.3's print formats, one per book: each still prints its book (Kenya's old books with them), and the uninstall removes them.

### 0.2.3

- Desk shows plain names (*Regulated stock register* on the register's page, *Register entries*, *Periods open*) through the manifest's `translations` block, and the register's page names the dashboard and the saved lists by them.

### 0.2.2

- Every data set but Kenya's (its six slots are taken) declares a *Note* slot (*Nota*, *ملاحظة* in the Spanish and Arabic books) read from the document's Remarks: a loss written off by a stock entry prints its reason in the plain print's *Particulars*. Until the POS app reads the engine's default remark as empty, a sale left without a remark, at the till or in Desk, prints *Note: No Remarks* on the book. No market layout changes.

### 0.2.1

- Kenya's data set sets no count deadline after a loss: it cited no source for one.

### 0.2.0

- The app installs its books on the POS app's register door (POS 2.1.0 build 667 or later; install S39 0.1.3 or later first).
- Each print carries its layout without comments or indentation, so the App library takes it.
- It passes its tests.

### 0.1.3

- The register format gains a value from the customer, a period's reminder, a date-column check, and the markets of one retailer.
- The app prints the prescription's date where the market asks for it (Jordan, Mexico).

### 0.1.2

- Seven more markets as data sets: Jordan, Nigeria, Abu Dhabi, Saudi Arabia, Egypt, Ghana and Mexico.

### 0.1.1

- First version in the kit: each market's books as a data set, Kenya's pharmacy books first.
