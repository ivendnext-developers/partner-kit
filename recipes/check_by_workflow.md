# Check by workflow: a check that blocks a document

**Use the document check first.** Since the POS app's train of 2026-10-16, the document check asks your service when someone submits the document, and applies its answer ([recipe](document_check.md), sample S34). Use this workflow recipe on a site from before that release, or when the check must run after the save, from the event feed.

Some checks must **stop** a document until they pass. For example, a goods receipt must match what was ordered, or carry a code for every unit, before iVendNext books it. Inside the retailer's iVendNext, that check would be code that runs at submit, and partners do not ship such code. This recipe gets the same result with **configuration and your service**: the document's workflow books the document only at a *Verified* step that only your service can take. It is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** `samples/s22_customer_loyalty/`, in `apply_config.py` (`receipt_workflow`) and `service/receipts.py`. The service verifies a Purchase Receipt only when no row receives more than its purchase order still waits for. It ships switched off. To switch it on, add `receipt_workflow` to `config.json`, with the roles that keep submit and what your service's role needs for the *Verify* step: `"receipt_workflow": {"keep_submit": ["Stock Manager", "PP LYL Integration"], "integration_rights": [{"doctype": "Purchase Receipt", "rights": ["read", "write", "submit"], "why": "…"}, {"doctype": "Serial and Batch Bundle", "rights": ["read", "create", "write", "submit"], "why": "…"}]}`.

**When to use it.** Use it when the check reads data that your service has or reads over the API, and the people who submit can wait a few seconds. For a check on the till's sale before payment, use a check before payment ([recipe](rule_guard.md)). For a format or a limit on one record's fields, use a save rule (chapter 7).

## Steps

1. **The workflow** (in your manifest, or configuration over the API):

   | State | Books the document | Who may move it on |
   |---|---|---|
   | Draft | no | the clerk: *Send for Verification* |
   | Pending Verification | no | **your service's role only**: *Verify* · a manager: *Override* |
   | Overridden | **yes** | nobody |
   | Verified | **yes** | nobody |

   ⚠ List **Overridden before Verified.** A submit through the API that steps around the workflow goes to the first state that books. With *Overridden* listed first, iVendNext records that submit as *Overridden*, never as *Verified*.

   ⚠ **Self-approval:** write `"allow_self_approval": 1` on *Send for Verification* (the clerk sends on a document they made) and `"allow_self_approval": 0` on *Verify*, *Override* and canceling. A step that says nothing is `0` on today's POS, and takes Desk's setting, `1`, from its next update. If every step refuses self-approval, the clerk who made a document cannot even send it.

2. Take the submit right from **every other role** on that record type (the retailer's Role Permissions Manager, or `apply_config.py`). A workflow alone does not stop a submit through the API; without this step anyone with the submit right books the document unchecked. Keep it for your service's role (the *Verify* step books the document) and the manager's (the *Override* step). Record every row you change, and its reason.

3. Your service follows the record type on the **event feed**. Each save of a document in *Pending Verification* writes an event, a moment after the save. Read the document, run your check, then (the key that reads the document also needs read on the records it names, such as a receipt's supplier):
   - **passes:** take the *Verify* action through the API (`ivendnext_mpos.api.v1.apply_workflow`); the document books;
   - **fails:** leave it where it is and add a comment saying why, in words the clerk can act on.

4. **Act once.** Your service leaves a document that is already past *Pending Verification* as it is, so a replayed event changes nothing.

5. **Test it:** your check on the laptop (the sample's tests), then on a sandbox: *Verify* refused for the manager and taken by your service; a clerk's submit refused before *Verified*, in the form **and** through the API; *Override* refused for a role that does not have it.

## When your service is down, and when the till is offline

- **Down:** documents wait in *Pending Verification*. A manager can *Override*. iVendNext books nothing unchecked.
- **Offline:** nobody books a back-office document offline; the till is not involved.

## Technical notes

### Limits

- The clerk waits a few seconds for *Verified* (the feed).
- The site's Administrator has every role, so the Administrator can always submit.
- The manager who has *Override* can also submit through the API; the document goes to *Overridden*.
- Once your service's user has taken *Verify*, your remove step can switch that user and its role off but cannot delete them. iVendNext keeps a record of each step taken, naming who took it, and only the site's Administrator can see those records.

### What was proven where

- **Laptop:** the sample's tests (the check, verified once, the submit right left only to the manager and the service, *Overridden* listed first, the permission rows put back on remove), each with a canary.
- **Test bench** (2026-10-09, on a site in the sandbox's shape and on a second site with a unit-count check): *Verify* refused for the manager and the administrator, and taken by the service's user, which books the document; a clerk's submit refused through the form and through the record API (`docstatus: 1`, and `ivendnext_mpos.api.v1.submit`); *Override* refused for the clerk and taken by the manager, recorded as *Overridden*; a document the check refused stayed in *Pending Verification* with the service's comment.
