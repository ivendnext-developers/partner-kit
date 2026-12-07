# Approvals by workflow

A customer wants a person's yes before a document goes out. iVendNext's own workflow does it, and an app can install one on the customer's own record type. [S11](../samples/s11_approvals/README.md) is the worked example: a Purchase Order over 50,000 waits for a Purchase Manager, and approving it submits it.

**First, does the customer need an app at all?** If all they want is that an order over an amount needs a particular person or role, no: it is one record in iVendNext Desk. Open **Authorization Rule**, set **Transaction** to *Purchase Order*, **Based On** to *Grand Total*, **Authorized Value** to the amount, and **Approving Role** or **Approving User** to who may submit above it. Anyone else who tries to submit an order over that value is refused. An app earns its place when the customer wants named steps, a *Reject*, mail, or the same thing installed on many sites.

## Draw it, then capture it

The fastest way to a workflow is to draw it, on a sandbox, signed in as your own user (capture takes only what a person made, not Administrator). Search Desk for **Workflow Builder**, pick **Create New**, the record type and a name, and press **Create** (on v16 also the record type's list → **⋯** → **Settings** → **Workflow** → **+ New**, then **Workflow Builder** on the new workflow). Add the states, join them with the steps, and set each step's role. Two things the Builder does not do for you: tick **Is Active** in the details panel (a workflow that is off is not captured), and untick **Allow Self Approval** on every step that must stay two-person (each new step starts with it ticked). Save, then, in your app's folder:

```bash
ivn capture --site <your sandbox>
```

Capture writes the workflow into `manifest.json` with its picture: `workflow_data`, the Builder's list of boxes, and each state's and step's `workflow_builder_id`, the box it is drawn as. The customer's administrator then opens it laid out, not as one row of boxes, on v15 and v16 alike. Capture does not bring a step's tasks (v16): name them on the step by hand ([A step that acts](#a-step-that-acts)); a later capture keeps them.

![A workflow laid out in the Workflow Builder](../samples/s14_approvals_stores/screenshots/01_the_flow_in_the_builder.png)

Written by hand, a workflow is the JSON below. Every sample with a workflow (S11, S14, S40, S42, S53, S57, S58, S61, S62) ships its picture: copy one when you start.

## The workflow

In `manifest.json`, under `workflows`:

```json
{
  "name": "ACME PO APPROVAL Purchase Order Approval",
  "document_type": "Purchase Order",
  "send_email_alert": 1,
  "states": [
    {"state": "Draft", "doc_status": 0, "allow_edit": "Purchase User"},
    {"state": "Approved", "doc_status": 1, "allow_edit": "Purchase Manager"},
    {"state": "Rejected", "doc_status": 0, "allow_edit": "Purchase User"},
    {"state": "Cancelled", "doc_status": 2, "allow_edit": "Purchase Manager"}
  ],
  "transitions": [
    {"state": "Draft", "action": "Approve", "next_state": "Approved", "allowed": "Purchase Manager", "allow_self_approval": 0, "condition": "doc.base_grand_total > 50000"},
    {"state": "Draft", "action": "Reject", "next_state": "Rejected", "allowed": "Purchase Manager", "condition": "doc.base_grand_total > 50000"},
    {"state": "Draft", "action": "Submit", "next_state": "Approved", "allowed": "Purchase User", "allow_self_approval": 1, "condition": "doc.base_grand_total <= 50000"},
    {"state": "Rejected", "action": "Review", "next_state": "Draft", "allowed": "Purchase User", "allow_self_approval": 1},
    {"state": "Approved", "action": "Cancel", "next_state": "Cancelled", "allowed": "Purchase Manager", "allow_self_approval": 1}
  ]
}
```

- **`doc_status`:** 0 keeps the document a draft, 1 submits it, 2 cancels it. Moving into a state with 1 submits the document, so the person who presses needs the right to submit it.
- **`allowed`:** the role that may press the action. **`allow_edit`:** the role that may edit the document in that state.
- **`allow_self_approval`:** 0 stops the person who raised the document taking this step, so nobody approves their own order; 1 lets them, and a step the buyer takes needs it. A step that says nothing lets its raiser take it (Desk's own setting, 1), so name `0` on every step that must stay two-person.
- **`condition`:** when the action is offered, written with the document's fields (`doc.base_grand_total`, the total in the company's currency, or `doc.company`). Keep every state reachable: above, *Submit* takes what *Approve* does not.
- **`send_email_alert`:** 1 mails whoever may act next.
- **`workflow_data` and `workflow_builder_id`:** the picture, as captured. Leave them out and the Builder draws the flow in one row.
- **v16's three switches:** `enable_action_confirmation: 1` asks for a confirmation before a step; a state's `send_email: 0` mails nobody when a document reaches it (1 is the default); a step's `send_email_to_creator: 1` also mails the person who raised the document when they may take that step themselves. A site without one ignores it.

A role the site does not have is made at install, empty, for the customer to give to staff.

## A step that acts

On a v16 site a step can do something when it is taken, named under its `tasks`:

- **`{"task": "Apply the approved price"}`**, iVendNext's own task. It reads the record's `item`, `price_list` and `new_rate` and sets the item's selling price on the row a sale is priced by today, or makes the first one, inside the step: a price the price list refuses refuses the step. Give `new_rate` `"options": "currency"` and a `currency` field fetched from `price_list.currency`, so the price is read in the price list's currency. [S14](../samples/s14_approvals_stores/README.md) is the worked example.
- **`{"webhook": "<one of your app's webhooks>"}`**: your service hears of that step alone. The webhook's `event` is `workflow_transition` and its `doctype` the workflow's record type, with no `condition` (filter in your service, or put a condition on the step). It is sent after the step is saved, so a service that is down never stops an approval.

```json
{"state": "Requested", "action": "Approve", "next_state": "Approved", "allowed": "Price Approver",
 "allow_self_approval": 0, "tasks": [{"task": "Apply the approved price"}, {"webhook": "ACME PRICES Told"}]}
```

The step's roles decide who approves, never the task. Two steps that leave one state by one action (one for each approving role) carry the same tasks. **On a v15 site the workflow installs without its tasks, and a `workflow_transition` webhook is not made;** the install screen says so. `ivn check` names any other rule a step's tasks break, in the shop's own words.

## When the customer's administrator changes it

The workflow is the customer's to change. Their administrator opens it in the Workflow Builder (search Desk for **Workflow Builder** and pick it; on v16 also the record type's list → **⋯** → **Settings** → **Workflow**, then the workflow's **⋯** → **Edit**) and can add a state, add an approver, change a step's role or condition, or add a task to a step (the step's *Transition Tasks*). **Your next version keeps her changes:** an update leaves a workflow she changed, or deleted, as she has it, and its screen says what your new version changes in it, which she can add in the Builder herself. A workflow nobody changed takes your new version, and keeps her picture when your version ships none. Moving boxes is not a change. For the customer: [Add an approver yourself](../needs/documents/add-an-approver-yourself.md).

## More you can add in the same manifest

- **A required field,** for example a budget code the order must carry: under `custom_fields`, `{"dt": "Purchase Order", "fieldname": "acme_po_approval_budget_code", "fieldtype": "Data", "label": "Budget code", "reqd": 1, "insert_after": "supplier"}`. A field you add to the customer's record type starts with your app's prefix.
- **A mail when the order is submitted, with its print:** under `notifications`, `{"name": "ACME PO APPROVAL submitted", "document_type": "Purchase Order", "event": "Submit", "channel": "Email", "subject": "Purchase Order {{ doc.name }} is submitted", "message": "{{ doc.supplier }}: {{ doc.grand_total }}", "recipients": [{"receiver_by_document_field": "owner"}], "attach_print": 1}`.
- **Its own numbering:** under `naming_rules`, `{"document_type": "Material Request", "prefix": "MR-BLR-", "prefix_digits": 5}`.
- **More steps,** such as head office above a higher amount: another state and another transition, each with its own condition.
- **A reason asked on rejecting:** [A reason asked before a document is rejected](desk_action.md#a-reason-asked-before-a-document-is-rejected).
- **Each store's manager approves their own store's:** [Approvals across stores](approvals_stores.md).

## What it may not do

A workflow may run on any record type except the till's own (POS Invoice, the day's opening and closing, Customer, and what the till books), because a sale must never wait for an approval nobody at the counter gives. A state may write only your app's own field. The full list: [What an app may not do](../contracts/pages/what_an_app_may_not_do.md).

## Try it

```bash
ivn new acme_po_approval --from s11
cd apps/acme_po_approval
ivn check
ivn try
```

Then, on your sandbox: as the buyer, raise a Purchase Order over the amount; as the approver, open it and press **Approve**. It reads *Approved* and it is submitted. To remove it, uninstall it from **Retail Extension Package**: the workflow goes, and documents keep the state they were in.

## What to tell the customer

Orders over the amount wait for a Purchase Manager, and the buyer submits the rest. Whoever may act next gets a mail. Your administrator can change who approves, or add an approver, in the Workflow Builder; the app's next version keeps the change and lists what it would have changed, for her to add.
