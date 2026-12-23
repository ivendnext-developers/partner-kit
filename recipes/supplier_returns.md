# Supplier returns

Follow each return to a supplier until its credit arrives: who collected the goods, what the supplier said, any dispute, and the credit note. Sample: [S81](../samples/s81_supplier_returns/README.md). Nothing is hosted: a manifest with an [automation flow](automation_flows.md) and a [workflow](approvals.md) does it all, on a version 16 site.

A return to a supplier is a Purchase Receipt marked as a return (*Is Return*), made on iVendNext Handheld against the goods receipt or in Desk with **Create › Purchase Return** on the receipt. It posts the stock as before. The app adds one record of its own beside it and books nothing.

**Who needs a licence** for *Supplier returns*: the app itself needs none. Its people: a Desk user for each person who uses it; store staff who only return goods on the handheld need none of their own. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Make a record type of your own for the **follow-up**, with its own numbering. Its *Return* is a Link to Purchase Receipt, required, set once and unique, so one return has one follow-up, with `link_filters` to submitted returns (`is_return` 1, `status` *not in* *Draft* and *Cancelled*) for a follow-up added by hand. Desk reads the filters out under the list, so filter by a field with a plain name: with `docstatus` the buyer read *Docstatus equals 1*. Fetch the rest from the return (`fetch_from`, read only): the receipt it came from (`return_against`), the supplier, the date, the value and the remarks. Fetch the **store** from the receipt the goods came on (`against_receipt.set_warehouse`), not from the return: a return made with **Purchase Return** in Desk names no store of its own (the engine empties it), and the field order matters (the receipt's link first, then the store). A receipt that names its store on its lines only has none in its header either, and a flow reads no line: make the store `fetch_if_empty` and not read only, so the buyer picks it once and the next save keeps it (S81 says so in the field's help).
2. Add the fields people type: who collected the goods and the collection note (store staff), the supplier's reference, the dispute, the credit note's number, date and amount, a Link to the debit note your accounts made from the return, and why a return closes without credit.
3. An **automation flow** on Purchase Receipt, *Doc Submitted*, `filters` `[["is_return", "=", 1]]`, with one *Create Document* step that sets the follow-up's *Return* to `{{ doc.name }}` and nothing else: the site fetches the rest as it saves. Never pass a Link the record may hold empty, such as the return's own `{{ doc.set_warehouse }}`: a return made over the API with no header store failed the flow's run on our bench, and the site switches a flow off after ten failed runs in a row.
4. A **workflow** on the follow-up, each step with a `condition` on the field it needs, and its `condition_words`. Add the mark: a hidden, read-only Data field with `no_copy`, named in `update_field` on every state, with an `update_value` that says which ending on *Credited* and *Closed*, and with none on the others, so a step back clears it ([why](approvals.md#your-app-must-still-work-after-the-change)).
5. A `links` entry on Purchase Receipt and one on Supplier, a report, a number card, and a notification *Days After* the return's date (once, on the 14th day). All three take what has not finished: `workflow_state` is neither of your two last states, and `finished_as` *is* *not set*. An update refuses a number card whose filters changed: to change a count, ship it under a new name and put that one on the page.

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

A step's condition reads only the follow-up's own fields, so the person types the field and saves, and **Actions** then offers the step: say so in the field's help. Let *Desk User* edit the open states (each state has one editing role), and only the buyer the closed ones. Nothing leaves *Credited* or *Closed*; the retailer's administrator adds a way back in the workflow if they want one, to *Raised*, *Collected* or *Disputed*, and the return then waits for its credit again.

## When the retailer changes the steps

The commonest change is a check before the credit counts. The administrator (a System Manager) makes it in the workflow's own form, not in the Workflow Builder: search Desk for **Workflow** and open the one for return follow-ups. Other apps have states with the same short names, so type the whole name of one of yours (*PP SRT Raised*).

1. **The role:** a role that is new to follow-ups needs **Read** and **Write** on the return follow-up, in **Role Permissions Manager**.
2. **Document States**, **Add row**: type *Checked by finance* as the **State** and choose **Create a new Workflow State**. **Only Allow Edit For** is finance's role.
3. **Transitions**, **Add row** four times, all for that role: *Approve* to *Checked by finance* from *Raised*, from *Collected* and from *Disputed*, each with the **Condition** of the *Credited* rows (`doc.credit_note_no or doc.debit_note`), so that a return with no credit typed is not approved; and *Reject*, from *Checked by finance* back to *Raised*.
4. Change the **State** of the first *Credited* row to *Checked by finance*, and delete the other two *Credited* rows: left there, they go round the check. **Save.**

A return at the check is still on *Waiting for credit*, in the count, and its bell still rings.

**A state after *Credited*,** for example *Filed*: the return stays finished.

1. **Document States**, **Add row**: the new state, with **Only Allow Edit For** the buyer. Set **Update Field** *finished_as* and **Update Value** *Credited*, so that a return credited before this version (0.2.0) is marked as it moves on. After *Closed*, the value is *Closed*; for one state that both lead to, *Finished*. The report, the count and the bell only ask whether there is a mark.
2. **Transitions**, **Add row**: from *Credited* to the new state, with an **Action** (*Review*, for example) and the role that takes it. **Save.**

**An update from 0.1 changes the workflow.** A follow-up that is already past *Credited* or *Closed* has no mark, so after the update it would wait for credit. So before the update, on any release:

1. Bring each follow-up past *Credited* or *Closed* back to it (add a row for that step), and send each one that waits at an added step back to *Raised*.
2. Update. Release 26.12.0 writes the workflow as the app ships it: add your steps again, your last state with its **Update Field** and **Update Value**. Release 27.1.0 keeps your workflow: set **Update Field** *finished_as* on *Raised*, *Collected* and *Disputed* with no value, on *Credited* with the value *Credited*, on *Closed* with the value *Closed*, and on your last state as above.
3. Move the follow-ups on again. The update also writes the bell again, because its condition changed: a retailer who changed the 14 days changes them again.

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
