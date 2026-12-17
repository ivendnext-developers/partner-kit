# S11: Purchase Order approval

This sample is an approval workflow on Purchase Order. A workflow is a set of states and steps that a document moves through in iVendNext Desk. A Purchase Order over 50,000 waits for a Purchase Manager, and approving it submits it. The buyer submits a smaller order. iVendNext mails whoever acts next. The app is one workflow on a record type that the customer already has, and it adds no service, no key and no record type. It is the first app to build in [Build your first app](../../site/pages/first_app.md).

![The approver opens an order over the amount and, under Actions, presses Approve](screenshots/01_approver_approve.png)

**What is in it:** an approval workflow on Purchase Order.

**Industries:** every industry

**When to use it:** a customer wants a person's yes before an order goes out, or wants to move it through steps that they choose. If the amount and the approver are all they want, they need no app: *Authorization Rule* in iVendNext Desk does that with no workflow, and [the card](../../needs/documents/approval-by-amount.md) says how.

**Who needs a licence:** a Desk user for each person who uses it.

## Start from it

```bash
ivn new acme_po_approval --from s11
```

## What to change

What a partner usually changes:

- **The amount:** `doc.base_grand_total > 50000` on *Approve* and *Reject*, and `doc.base_grand_total <= 50000` on *Submit*, in `manifest.json`.
- **Who may approve:** `allowed` on each transition. On a step that says `"allow_self_approval": 0`, the person who raised the document cannot take the step. *Approve* says `0`, so an order over 50,000 waits for another person's yes. On a step that says `1`, that person can take it, as on *Submit*. A step that says nothing is `0` on today's POS, and from the POS's next update it takes Desk's setting, `1`. So write `0` on every step that must need two people. The sample uses two roles that every site has, *Purchase User* and *Purchase Manager*. If a role is not on the site, the install creates it with no users, and the customer gives it to staff.
- **The record type:** `document_type`. Material Request or Stock Entry work the same way, with their total or one of their fields in the condition. The till's records, such as POS Invoice, are on [the list of what an app may not do](../../contracts/pages/what_an_app_may_not_do.md).
- **The mail:** `send_email_alert`: 1 mails whoever may act next, 0 sends none.

More steps, more states, a required budget code or a mail with the order's print attached: the [recipe](../../recipes/approvals.md).

## Run it

```bash
ivn check
ivn try
```

As the buyer, raise a Purchase Order over the amount. As the approver, open it and press *Approve*: the order shows *Approved*, and Desk submits it.

## Versions

### 1.0.2

- The workflow opens already laid out in the Workflow Builder. The manifest carries the workflow's picture (`workflow_data`) and the box for each state and step (`workflow_builder_id`). Nothing else changed.

### 1.0.1

- *Approve* says `"allow_self_approval": 0`, so the person who raised an order still cannot approve it when a step that says nothing takes Desk's setting.

### 1.0.0

- An approval on the customer's Purchase Order: approving submits it, the amount decides who may act, and mail is on. The app has no service, no key and no record type.
