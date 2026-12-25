# A regulated stock register

Pharmacies, liquor stores and duty-free stores must keep a legal register of regulated stock. The register has one line for every movement, numbered with no gap, and a running balance. Nobody edits a line, and a correction follows only the way the market's law says. This recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who declares a market's books and sets a store up to keep them.

**The door:** the register books extension point (`contracts/pages/register_books.md`). Your app **declares** each book as data in its manifest (`register_books`, manifest version 2); the POS app writes every line in the same save as the document that moves the stock. Your code writes no line, and nothing you ship can edit one.

**Reference implementation:** `samples/s41_regulated_register/` declares the pharmacy books of eight markets as data sets, Kenya's three first. Each data set has one print format that prints each of its books (one format per book would not fit the App library's 256 KB limit). Its manifest installs on the door:

- the books, each declared with `"enabled": 0`, so the retailer switches on the books for their market;
- each book's print, drawn from the door's print (`ivn_register_print`), with Arabic books right to left;
- a purchaser's slip;
- the register's lists and a dashboard of open tasks.

Its `build.py` writes every key below from a data set. For a smaller book to start from, use the contract's sample, `contracts/extension_contracts/samples/register_book/accepted/01_ledger_by_item_group.json`. It is a liquor stock book over the retailer's item groups, with a running balance for each item.

**Who needs a licence** for *Drug register*: the app itself needs none. Its people: cashiers need no licence beyond their till; a Desk user for everyone else who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the store sees

| Who | Where | What |
|---|---|---|
| cashier | the till | nothing new on a normal sale: iVendNext writes the line when the till saves the sale. From POS build 2.1.0.748, the till also asks at Pay for a book's empty required details that a till sale detail fills. It never stops the sale for one. After an online sale, the receipt screen offers the book's purchaser's slip to a person who may read the book's lines. The till stops a sale that would take a book's balance below zero before the tender, and names who settles it |
| goods-in clerk, Desk staff | a receipt, a delivery, a stock entry | the same: one line in each book that the movement enters. Desk refuses a person's submit when a required column is empty or a balance would go below zero |
| the book's count role (the pharmacist in charge, the licensee) | the book's form and list in Desk | the opening count, later counts, *Print book*, *Verify book*, the period's *Sign off* |
| an inspector | the printed book | the book in the market's layout, with the law it cites, each entry's number, and whether the chain of entries is whole |

## Steps

1. **Declare the book in your manifest** (`register_books`). Each book names its items (`classes` read from an item field or a dated table on Item, or `item_groups`), up to three routing conditions on the line's columns, its numbering (`book_store` or `book_store_item`), whether it keeps a `balance`, its `correction` mode, `retention_years` (it cannot be shortened once the book has lines), its `count_role`, and the columns it prints with the source of each. Also:
   - `medium`: what the book is kept on. One of:
     - `printed_book` (the default: the signed printed pages are the book);
     - `system_of_record`;
     - `official_book` (the authority's numbered book: each line prints at its page and line);
     - `regulator_system` (the authority's electronic record is the record of law, and the retailer's lines are their working register).

     Set it in the first version you ship. An update may add a detail slot to a book, and may change nothing else in it.
   - `details`: up to six columns read from a sale detail, a Desk field or a record. A record lookup matched `customer_link` reads the one record whose `customer` field names the sale's Customer (a patient record), so that field must be unique; a slot of `type` `Age` prints whole years at the movement's date from a date of birth.
   - a column may carry a `group` (the band printed over it, such as a received or an issued half) and may print `balance_before`, the balance before the line.
   - your print format on *Retail Register Period* for the market's layout, with `default_print_language` set to the language it prints in (`ar` prints right to left). It may call `ivn_register_print(doc)` for the door's pages: the official book's sheets, the balance before a line, the medium line and the period's close.
2. **Check it on your laptop:** `python3 tools/manifest/validate.py manifest.json`. The site checks every name the book reads when it is saved, so a field, sale detail, record type or role that does not exist on the site is refused at install, never at the first sale.
3. **Install it** on a sandbox with `ivn try`. Each book installs on or off as it declares, and the count role is made if the site lacks it.
4. **Map the register stores** before the first sale. On each book's Desk form the retailer maps the warehouses of one premises to one register store. A manifest cannot carry this; a warehouse that already has lines keeps its register store.
5. **Count the opening** (a book that keeps a `balance`; a book without one is never counted). The count role makes a *Retail Register Count* of kind **Opening** per register store: each item's balance, entered once, before its first line. From then on, iVendNext flags a line that takes the balance below zero, Desk refuses the submit, and the till stops the sale before the tender. Nothing is flagged or refused before the opening count, so a retailer loads their stock first, then counts it.
6. **A correction is a cancel.** A line is written once. Canceling the document writes a correction line for each line it wrote, in the same book, naming the line it corrects; the print shows it the way the book's `correction` mode says (a reversing line, a dated note, a signed strike-through or a signed amendment).
7. **Print the book cold.** *Print book* on the book's list or form prints any book for any register store and dates, in the door's plain layout or your print format, in the language the dialog names. Today's dates are the store's daily print for an outage: print them at each day's close and keep them at the store.
8. **Close each period** (a book with `period_months`): after the period's last day the count role presses *Sign off*. The sign-off records who, when and each sequence's last entry and hash; *Verify book* then finds a line changed or removed before it.

## Limits to tell the customer

- **A book changes little in an update:** a new version may add a detail slot and nothing else, not even a column label (the retailer changes those on the book in Desk). A book under a new id is a new book, numbered from 1, and the old id reads as dropped: keep the id.
- **A book with lines is never deleted,** not even at uninstall: it is switched off and kept, with its print formats and count role.
- **The till is never refused at its save:** a line it cannot complete is written flagged (incomplete, below zero), an open task for the count role. A Desk submit, an import of a stock-take of more than 100 rows, or a document posted through the REST API is refused instead.
- **Stock Reconciliation follows the book.** Take an item in a book that keeps a balance, at a store whose opening is counted. A Stock Reconciliation for that item passes only at the quantity that an approved count of that book found.
- **The law's signatures and seal** are written on the printed close; the door prints spaces for them and captures none.
- **The partner certifies every layout.** S41's books print *a starting point, not certified for the country* until a partner checks them against the market's law.
- **On release 26.12.0 the register's balances have no page in Desk.** From release 27.1.0 whoever may read *Retail Register State* opens it from a menu row or a number card, and iVendNext alone writes it. Before that it is marked read only, so the menu row of a report on it, or a press on its number card, opens on *Not permitted*. While your customers run 26.12.0, name only `Administrator` on such a report, so your people are not shown the row (the site's own Administrator still is), and open it from your app's page (people find the page in Desk's search) with a shortcut of type `URL`: `/desk/List/Retail Register State/Report/` and the report's name (S41 does).
- **What the door leaves out:** the register books page, *Stated limits of this version*.
