# Supplier returns followed to the credit

Follow each return to a supplier until its credit arrives: who collected the goods, what the supplier said, any dispute, and the credit note. Sample: [S81](../samples/s81_supplier_returns/README.md). Nothing is hosted: a manifest with an [automation flow](automation_flows.md) and a [workflow](approvals.md) does it all, on a version 16 site.

A return to a supplier is a Purchase Receipt marked as a return (*Is Return*), made on iVendNext Handheld against the goods receipt or in Desk with **Create › Purchase Return** on the receipt. It posts the stock as before. The app adds one record of its own beside it and books nothing.

**Who needs a licence** for *Supplier returns followed to the credit*: the app itself needs none. Its people: a Desk user for each person who uses it; store staff who only return goods on the handheld need none of their own. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Make a record type of your own for the **follow-up**, with its own numbering. Its *Return* is a Link to Purchase Receipt, required, set once and unique, so one return has one follow-up, with `link_filters` to submitted returns (`is_return` 1, `docstatus` 1) for a follow-up added by hand. Fetch the rest from the return (`fetch_from`, read only): the receipt it came from (`return_against`), the supplier, the date, the value and the remarks. Fetch the **store** from the receipt the goods came on (`against_receipt.set_warehouse`), not from the return: a return made with **Purchase Return** in Desk names no store of its own (the engine empties it), and the field order matters (the receipt's link first, then the store). A receipt that names its store on its lines only has none in its header either, and a flow reads no line: make the store `fetch_if_empty` and not read only, so the buyer picks it once and the next save keeps it (S81 says so in the field's help).
2. Add the fields people type: who collected the goods and the collection note (store staff), the supplier's reference, the dispute, the credit note's number, date and amount, a Link to the debit note your accounts made from the return, and why a return closes without credit.
3. An **automation flow** on Purchase Receipt, *Doc Submitted*, `filters` `[["is_return", "=", 1]]`, with one *Create Document* step that sets the follow-up's *Return* to `{{ doc.name }}` and nothing else: the site fetches the rest as it saves. Never pass a Link the record may hold empty, such as the return's own `{{ doc.set_warehouse }}`: a return made over the API with no header store failed the flow's run on our bench, and the site switches a flow off after ten failed runs in a row.
4. A **workflow** on the follow-up, each step with a `condition` on the field it needs, and its `condition_words`.
5. A `links` entry on Purchase Receipt and one on Supplier, a report of those still open, a number card, and a notification *Days After* the return's date (once, on the 14th day).

## The follow-up

Make it from the return alone. A naming field (`autoname` `field:…`) would name the follow-up after its return, but Desk hides that field once the record is saved, so the store's person would lose the link back to the return: number the follow-up itself and keep *Return* unique. Store the value as the return has it, negative. A note typed on iVendNext Handheld is a comment on the return, not its remarks: the follow-up shows the remarks typed in Desk, and says where the handheld's note is.

## The workflow

| State | When | Who takes it | Its condition |
|---|---|---|---|
| Raised | the flow makes it | the app's own user | |
| Collected | the goods left with the supplier's driver | *Desk User* (whoever may change the follow-up) from *Raised*; the buyer from *Disputed* | `doc.collected_by` |
| Disputed | the supplier disputes it | the buyer | `doc.dispute_note` |
| Credited | the credit arrived | the buyer | `doc.credit_note_no or doc.debit_note` |
| Closed | no credit will come | the buyer | `doc.closing_note` |

![A follow-up on a demo site (release 26.12.0) collected by the supplier's driver: Collected by and the collection note typed and saved, then Actions › Collected](../samples/s81_supplier_returns/screenshots/01_collected.png)

A step's condition reads only the follow-up's own fields, so the person types the field and saves, and **Actions** then offers the step: say so in the field's help. Let *Desk User* edit the open states (each state has one editing role), and only the buyer the closed ones. Nothing leaves *Credited* or *Closed*; the retailer's administrator adds a way back in the Workflow Builder if they want one.

## Who sees what

The store's people get a user permission on their store's warehouse, so they see only their store's follow-ups: the fetched *Store* is a Link to Warehouse. Head office's buyers get none, and see every store's. Give the store role and the buyer Read on Purchase Receipt, so they open the return from the follow-up, and the buyer Select on Supplier, Warehouse and Purchase Invoice for the filters and the debit note.

## Limits

- The flow follows returns submitted after the install: a return made before it, or while the flow is switched off, gets its follow-up by hand (**+ Add**, pick the return).
- A return cancelled later keeps its follow-up: close it without credit, with why.
- The debit note does not move the follow-up by itself: the buyer picks it and takes *Credited*. (The debit note names the return on its lines, and a flow reads only a record's own fields.)
- A *Days After* notification fires once, on that day: a follow-up added by hand later gets no bell.
- Version 16 only: a version 15 site refuses the whole package for its flow. An app's own flows start with release 27.1.0 (on 26.12.0 the administrator can add a flow in Desk, but a package cannot bring one): there the install only warns (*'automation_flows' is not a kind this product installs*) and installs the rest (and, with no flow, makes no app user), so say in your card and guide that the buyer adds each follow-up by hand there. Read your target release's installer for every door you use, not only the bench's heads.

## Make it your own

`ivn new acme_supplier_returns --from s81`, then `tools/manifest/rename.py` with your prefix. A partner adds an *Accepted* state, a reason code from the retailer's own list, or a second approval before *Close without credit*. To carry open follow-ups to a copy, use `tools/deploy/copy_records.py`.
