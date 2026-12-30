# A rule checked before a document is submitted (document check)

The **document check** is an extension point that asks your HTTPS service before a back-office document becomes final. Some documents must wait for an outside system to approve them: a purchase order to a supplier whose record is in the ERP, a goods receipt against the supplier's terms, a stock transfer against stock kept elsewhere. iVendNext asks your service whenever such a document is submitted, from every door (the Desk form or list, a data import, the API). The submit waits for one answer from a closed list. This recipe is for an iVendNext Partner, or the CitiXsys Consulting Team, who builds one.

**Reference implementation:** `samples/s34_po_check/` (*Purchase orders checked by your ERP*). It refuses a supplier on hold, sends an order over the company's monthly budget to a purchase manager to approve, and fills a clear order with the ERP's order number.

**When to use it.** Use it when the check reads data that your system has, and the person who submits can wait a few seconds. **Back office only:** never a till sale, and never a record that the till's booking writes. Those records are a layaway's order, a delivery's invoice, the backing records of the till's quote edit and quote cancel, and an offline sale that reaches the server. iVendNext logs them as *not asked*.

For the till's sale, use a check before payment ([recipe](rule_guard.md)). For a format or a limit on the fields of one record, use a save rule ([recipe](save_rules.md)). A POS app from before the train of 2026-10-16 has no document check. There, a workflow step that only your service can take does the same work ([recipe](check_by_workflow.md)).

**The four rules, here.** Your service's code never runs inside the retailer's site: our code asks your service and applies your answer from a closed list. **No answer writes money,** and `fill` writes only the fields the subscription names, each one the retailer added.

## Steps

1. **Declare the check in your manifest,** with the field your answer may fill, if any:

   ```json
   "custom_fields": [
     {"dt": "Purchase Order", "fieldname": "acme_erp_number", "fieldtype": "Data", "label": "ERP order number", "insert_after": "supplier"}],
   "extension_subscriptions": [
     {"key": "po_check", "point": "doccheck", "label": "ERP purchase order check", "endpoint_url": "https://your.server/poc/check",
      "timeout_seconds": 3,
      "settings": {"record_type": "Purchase Order", "send_fields": "name, supplier, grand_total, items(item_code, qty)",
                   "on_validate": false, "fill_fields": ["acme_erp_number"]}}]
   ```

   - `record_type`: one record type that is submitted. A record of the till (POS Invoice, the POS day's opening and close) is refused.
   - `send_fields`: the Desk action's grammar (40 fields, 5 tables, 500 rows a table). Send only what your check reads; the retailer consents to that list.
   - `fill_fields`: at most 10, each a field **the retailer added**: a field your manifest adds counts. Text, a number, a date, a choice or a link; never money, never read-only. A standard field is refused when the subscription is saved: *"A service cannot fill schedule_date: on Purchase Order it may fill only a field the retailer added, never a money field or one a total is computed from."*
   - `on_validate: true` asks you at a draft's save too. Not on Sales Order, Sales Invoice, Delivery Note, Payment Entry or Journal Entry, which the till's booking also writes.
   - `down_answer`: `allow_and_flag` (the submit goes on, flagged), `refuse` (nothing is submitted unchecked) or `ask` (the user decides).
2. **Answer.** Verify the signature (base64 HMAC-SHA256 of `<timestamp>.<raw body>` with the subscription's secret), read `context.fields` (money as minor units with its currency, quantities in thousandths), and answer within your time:

   | Answer | The user sees |
   |---|---|
   | `{"verdict": "allow"}` | the submit goes on |
   | `{"verdict": "refuse", "reason": "The ERP holds this supplier: invoice 4471 is unpaid."}` | the reason; the document stays a draft |
   | `{"verdict": "ask", "question": "The ERP shows 40 on order already. Go on?"}` | the question in Desk; *Yes* submits |
   | `{"verdict": "approve", "role": "Purchase Manager", "reason": "Over the monthly budget."}` | *needs approval by* the role; a user who has it submits and approves |
   | `{"verdict": "fill", "fields": {"acme_erp_number": "ERP-PO-9912"}}` | the document is submitted carrying the value |

   Every sentence is plain text of 1 to 140 characters. Check each answer against the contract before you ship (`tools/contracts/check.py`, `errors("doccheck", "answer", value)`).
3. **Test it** on the laptop (S34's tests: every answer against the contract, a canary that answers wrong), then on your sandbox: install, submit a document with your service down and read the declared down answer in Desk and on the *Retail Extension Log*.

## What is refused, and why

- **A till's sale as the record type,** and any record the till's booking writes: the cashier has no screen for your question, and the customer is waiting. The till's door is the check before payment.
- **A fill field that is standard or money:** your answer arrives after the record's checks ran, so a ledger account or a total written then would never be checked.
- **`ask` or `approve` in the background:** on a submit that runs in the background (an import, a large bulk submit), nobody can answer, so iVendNext refuses it with a message that says so. For such records answer `allow` or `refuse`.

## When your service is down, and when the till is offline

- **Down or slow:** the answer you declared applies (`refuse` reads *"… did not answer, so this document can't be submitted yet. Try again."*). The document waits for you, its record locked: at most your time to answer, and at most 10 seconds for all of one submit's checks.
- **The site refuses your app's key:** answer 403, never a `refuse` of your own: nothing was judged, so the customer's *When the service is down* decides. Give the test call (`X-iVendNext-Test: 1`) one short read of each record type your check needs, and answer 403 when the site refuses the app's key or has not handed one over: **Test connection** then no longer passes ([rule guard](rule_guard.md), step 4; `readable` in `samples/s40_expiry_recall/service/app.py`). From release 27.1.0 the person then reads *⟨your label⟩ is not connected. Ask your administrator to connect it again.* where your down answer is `refuse`, and the same with *Continue anyway?* where it is `ask`.
- **Offline:** none. Back-office documents are submitted on the server; a sale the till made offline never reaches you.

## Technical notes

### Limits

- **Asked once:** the same document, fields, user and moment within 5 minutes gets your earlier answer, so a resubmit after a refusal does not reach you again.
- **Save rules run first.** A submit that a save rule of the retailer refuses never reaches you. After a `fill`, iVendNext's save rules run once more over the filled record (a flag rule can write a second row).
- **The log row comes later.** For a refused submit, the product queues the log row outside the refused transaction. A scheduled background task writes it (every 15 minutes on our sandbox), so the row's time is the task's time, not the submit's. The product calls this best effort: a cache clear or a restart before the task runs loses the row. The refusal itself is not affected.
- **Consent:** the consent text is built from the record type, the moment, the fields sent and the fields an answer may fill; a change to any of them clears the consent and stops the calls until the retailer ticks it again.

### What was proven where

- **Laptop:** S34's 32 tests and 13 canaries; the product's accepted samples pass the kit's contract check, and an answer with no fill fields or an unknown verdict is refused by it.
- **The sandbox `demo-1`** (2026-10-21, POS app 2.0.0.656): S34's manifest installed, its field taken by the site as one a service may fill; with the service unreachable and `refuse` declared, a purchase order's submit was refused in the words above and stayed a draft. The next 15-minute background task wrote the *Retail Extension Log* row (`outcome` *unreachable*, `check_answer` *refuse*, flagged). A subscription naming a standard field (`schedule_date`) or a money field (`grand_total`) was refused at its save. **Not run on the sandbox:** a service's refuse, approve and fill answers on a submitted document (no service of ours is reachable from the sandbox); the laptop tests prove those answers against the product's contract.
