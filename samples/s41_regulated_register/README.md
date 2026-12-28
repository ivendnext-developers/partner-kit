# S41: Drug register (`pp_rsr`)

A pharmacy keeps legal books for controlled medicine and poisons, and an inspector can ask for them at any time. This app keeps them. The same code keeps the register of any other regulated stock, such as liquor or tobacco. Each market's books are a **data set**: a file that says which book, which items, which movements, which columns and which printed layout. So a second market is a new data set file, with no code change. The app writes each line in the same save as the sale or the receipt, numbers it without a gap, and never edits it.

![A Poisons Book page as Print book prints it: three numbered sales, each with the buyer's name and address, occupation and purpose](screenshots/02_poisons_book_page.png)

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
- the printed layouts: `layouts/register.html` and `layouts/purchaser_slip.html`;
- the app's name, for a register of another stock: `TITLE` in `build.py`.

Name the pharmacy counter app's drug schedules and their axes exactly as each data set's `classes` and `class_source.axis` read them: a misnamed one installs cleanly and writes nothing to the book.

More: the [recipe](../../recipes/regulated_register.md).

**Who needs a licence:** cashiers need no licence beyond their till; a Desk user for the others.

**The customer sets:** which of their market's books to switch on, the register stores on each book before the first sale, each item's opening count, and who has the role **Register Approver** (*PP RSR Register Approver* in the system).

**The purchaser's slip**, where a book asks for one. From POS build 2.1.0.748, the till's receipt screen offers **Purchaser's slip** after an online sale that wrote a line in the book. It offers the slip to anyone who may read the book's entries. For a till sale of Kenya's Poisons Book, it prints *PP RSR ke_pharmacy poisons slip till*. For a Desk sale, a sale taken offline (print it once it has sent), or a till sale on an older build, open the sale in Desk, choose *Print* and the format named for the book's slip (*… slip Desk* for a Desk sale). The slip lists the sale's entries that the person printing may read. For anyone who may not read the book's entries, it says the sale has none they may read.

To let pharmacists who are not approvers print the slip, and see it offered at the till, open Desk's *Role Permissions Manager*. Pick *Retail Register Line*, press *Add A New Rule* for their role at level 0, keep *Read* and untick *Export*. Level 0 is what the slip prints (item, lot, quantity, date), with the prescriber, the prescription number and who dispensed. The purchaser's and the patient's name, address and details are at level 1, which only a book's approver role reads, unless you give another role that level. The rule covers every store's entries; a *User Permission* on Warehouse limits a pharmacist to the entries of their store.

**Counts due after a loss.** Fill *Full count after a loss within (hours)* on a book that keeps a balance, and each loss makes a count of every item of that book at that store due within those hours. No data set here fills it. The register's page (type *Drug register* in Desk's search) lists the items to count with *Counts due after a loss*. The dashboard's card of that name shows how many there are; from release 27.1.0, pressing the card opens the list. On release 26.12.0 it opens nothing (*Not permitted*), because Desk has no page there for the record the list reads.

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

### 0.3.2

- *Counts due after a loss* opens. In the left menu it opened on *Not permitted* for everyone, because the list reads *Retail Register State*, a record type that Desk gives no page. The register's page now opens the same list by its address, and only the site's own Administrator still sees the row. The update asks for consent to that address, which is a page of the retailer's own Desk.
- *Stock counts to watch* leaves the left menu too: the approver's role has no right to read a stock count, so it opened on the same refusal. An approver who may read stock counts opens them with *Stock counts* on the register's page.
- The app is called *Drug register*. The left menu, the role and the till's sale details show plain names, and the description speaks of pharmacy books, which are the ones it holds.
- No book, line, count or figure changes.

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
