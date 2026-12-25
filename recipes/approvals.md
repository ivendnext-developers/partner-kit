# Approvals by workflow

A workflow is a set of states and steps that a document moves through, with a role that may take each step. A customer may want a person's yes before a document goes out. iVendNext's workflow does that, and an app can install a workflow on the customer's record type. [S11](../samples/s11_approvals/README.md) is the worked example: a Purchase Order over 50,000 waits for a Purchase Manager, and approving it submits it.

**An app may not be needed.** If the customer wants only that an order over an amount needs a particular person or role, they need no app: it is one record in iVendNext Desk. Open **Authorization Rule**, set **Transaction** to *Purchase Order*, **Based On** to *Grand Total*, **Authorized Value** to the amount, and **Approving Role** or **Approving User** to who may submit above it. iVendNext refuses anyone else who tries to submit an order over that value. An app is worth building when the customer wants named steps, a *Reject*, mail, or the same workflow installed on many sites.

**Who needs a licence** for *Purchase Order approval*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Draw it, then capture it

The fastest way to a workflow is to draw it on a sandbox, signed in as your user. Capture takes only what a person made, not what Administrator made. Search Desk for **Workflow Builder**, pick **Create New**, the record type and a name, and press **Create** (on v16 also the record type's list → **⋯** → **Settings** → **Workflow** → **+ New**, then **Workflow Builder** on the new workflow). Add the states, join them with the steps, and set each step's role. Two things the Builder does not do for you: tick **Is Active** in the details panel (a workflow that is off is not captured), and untick **Allow Self Approval** on every step that must stay two-person (each new step starts with it ticked). That tick compares the person with whoever **made** the record. A record your service makes for a person belongs to your app's user, so there the tick stops nobody: say in your guide that two people hold the two roles. Save, then, in your app's folder:

```bash
ivn capture --site <your sandbox>
```

Capture writes the workflow into `manifest.json` with its picture: `workflow_data`, the Builder's list of boxes, and each state's and step's `workflow_builder_id`, the box it is drawn as. From release 27.1.0 the customer's administrator then opens it laid out, not as one row of boxes, on v15 and v16 alike; on 26.12.0 it opens as one row. Capture does not bring a step's tasks (v16): name them on the step manually ([A step that acts](#a-step-that-acts)). A later capture keeps them. A workflow drawn on your own record type's status brings the name of that field with it.

![A workflow laid out in the Workflow Builder](../samples/s14_approvals_stores/screenshots/01_the_flow_in_the_builder.png)

Written manually, a workflow is the JSON below. Every sample with a workflow (S11, S14, S40, S42, S53, S57, S58, S61, S62) ships its picture: copy one when you start.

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
    {"state": "Draft", "action": "Approve", "next_state": "Approved", "allowed": "Purchase Manager", "allow_self_approval": 0, "condition": "doc.base_grand_total > 50000", "condition_words": "the order total, in the company's currency, is over 50,000"},
    {"state": "Draft", "action": "Reject", "next_state": "Rejected", "allowed": "Purchase Manager", "condition": "doc.base_grand_total > 50000", "condition_words": "the order total, in the company's currency, is over 50,000"},
    {"state": "Draft", "action": "Submit", "next_state": "Approved", "allowed": "Purchase User", "allow_self_approval": 1, "condition": "doc.base_grand_total <= 50000", "condition_words": "the order total, in the company's currency, is 50,000 or less"},
    {"state": "Rejected", "action": "Review", "next_state": "Draft", "allowed": "Purchase User", "allow_self_approval": 1},
    {"state": "Approved", "action": "Cancel", "next_state": "Cancelled", "allowed": "Purchase Manager", "allow_self_approval": 1}
  ]
}
```

- **`doc_status`:** 0 keeps the document a draft, 1 submits it, 2 cancels it. Moving into a state with 1 submits the document, so the person who presses needs the right to submit it.
- **`allowed`:** the role that may press the action. **`allow_edit`:** the role that may edit the document in that state.
- **`allow_self_approval`:** 0 stops the person who raised the document from taking this step, so nobody approves an order they raised. 1 lets them take it, and a step that the buyer takes needs 1. A step that says nothing lets the person who raised the document take it (Desk's setting, 1), so name `0` on every step that must stay two-person.
- **`condition`:** when the action is offered, written with the document's fields (`doc.base_grand_total`, the total in the company's currency, or `doc.company`). Keep every state reachable: above, *Submit* takes what *Approve* does not.
- **`condition_words`:** the condition in your words, for the administrator who reads the package before installing: the install screen reads *Approve is offered only when the order total, in the company's currency, is over 50,000* (the step's action name, then your words) instead of *its condition is met*, and the code stays under *Show details*. Optional; plain text of 1 to 140 characters, with no `<`, `>`, `"` or `&` (`ivn check` and the shop's *Check* refuse any other). From release 27.1.0; on release 26.12.0, or older, the site installs the step and does not show the words.
- **`send_email_alert`:** 1 mails whoever may act next.
- `workflow_data` and `workflow_builder_id`: the picture, as captured. Leave them out and the Builder draws the flow in one row.
- **Three switches from release 27.1.0:** `enable_action_confirmation: 1` asks for a confirmation before a step; a state's `send_email: 0` mails nobody when a document reaches it (1 is the default); a step's `send_email_to_creator: 1` also mails the person who raised the document when they may take that step themselves. A site without one ignores it.

A role the site does not have is made at install, empty, for the customer to give to staff.

## A step that acts

From iVendNext release 27.1.0 a step can do something when it is taken, named under its `tasks`:

- `{"task": "Apply the approved price"}`, a task that iVendNext provides. It reads the record's `item`, `price_list` and `new_rate`. Inside the step, it sets the item's selling price on the row that prices a sale today, or makes the first row. If the price list refuses the price, the step fails. Give `new_rate` `"options": "currency"` and a `currency` field fetched from `price_list.currency`, so the price is read in the price list's currency. [S14](../samples/s14_approvals_stores/README.md) is the worked example.
- `{"webhook": "<one of your app's webhooks>"}`: iVendNext tells your service about that step alone. The webhook's `event` is `workflow_transition` and its `doctype` the workflow's record type, with no `condition` (filter in your service, or put a condition on the step). iVendNext sends it after it saves the step, so a service that is down never stops an approval.

```json
{"state": "Requested", "action": "Approve", "next_state": "Approved", "allowed": "Price Approver",
 "allow_self_approval": 0, "tasks": [{"task": "Apply the approved price"}, {"webhook": "ACME PRICES Told"}]}
```

The step's roles decide who approves, never the task. Two steps that leave one state by one action (one for each approving role) carry the same tasks. On release 26.12.0, or on v15, the workflow **installs without its tasks**, with no message: the install still makes the `workflow_transition` webhook, but nothing sends it, so *Approve* sets no price and your service is not told. `ivn check` names any other rule that a step's tasks break, in the words of the retailer's site.

## A workflow on a status your record already has

Your record type may have a status of its own that your service or your people already move. From release 27.1.0 a workflow can move that status, so the record does not carry two. On the workflow, name the field:

```json
{"name": "ACME CLM Claim Review", "document_type": "ACME CLM Claim", "workflow_state_field": "status",
 "states": [{"state": "Ready", "allow_edit": "Accounts User"},
            {"state": "Submitted", "allow_edit": "Accounts User"},
            {"state": "Accepted", "allow_edit": "Accounts Manager"}], "transitions": […]}
```

- The field is a `Select` of **your own** record type. Its options are exactly the workflow's states, and its default (with none, its first option) is the first state, where a new record starts. `ivn check` refuses anything else.
- **From then on every change of that status is one of the workflow's steps.** iVendNext refuses a save that moves it any other way, your service's saves too. Give each move your service makes a step, with your app's role (`<PREFIX> Integration`) in `allowed`, and give that role *Read* and *Write* on the record type (in its `permissions`): `ivn check` does not say when they are missing. Your service takes the step by saving the new status: `PUT /api/resource/<record type>/<name>`.
- **Before you add this in an update,** make sure that every existing record's status is one of the workflow's states.

The whole manifest: the POS app's own sample [`25_a_workflow_on_the_apps_own_status.json`](../contracts/extension_contracts/samples/package_manifest/accepted/25_a_workflow_on_the_apps_own_status.json).

## A step only your app takes

Some steps are your service's alone: it checked a payment, or an answer came back. A role does not keep people out of such a step, because the Administrator holds every role. From release 27.1.0 write `by_the_app` in the step's `condition`, alone or with a test of your own, and your app's role in `allowed`:

```json
{"state": "Sent", "action": "Answer", "next_state": "Answered", "allowed": "ACME CLM Integration",
 "condition": "by_the_app and doc.amount > 0", "condition_words": "the app's own service answers a claim with an amount"}
```

- The step is offered to your app's own user, never to a person or the Administrator. Your app has that user when its manifest has an event feed, `app_user_rights` or an automation flow.
- **Two writes when the condition reads a figure.** A condition reads the record as it was before the save. In the example, your service saves the amount first, then changes the status in a second write.
- Never write *not* `by_the_app` on a person's step. The site tests a condition as whoever saved the record last, so after your service's save the approver would get no to-do. A person's step is kept by its role.

The whole manifest: [`26_a_step_only_the_app_takes.json`](../contracts/extension_contracts/samples/package_manifest/accepted/26_a_step_only_the_app_takes.json).

**Wait for release 27.1.0 with both.** A site on release 26.12.0 installs the manifest with no warning, and then each goes wrong there. It leaves `workflow_state_field` out and moves a second field, *Workflow State*, while your status stands still. And it does not know the word `by_the_app`, so a save that brings a record to the state that the step leaves is refused, whoever saves it. A site that installed either early keeps the fault after it moves to 27.1.0, until your next version changes the workflow. With `by_the_app` it keeps the fault even after that: the site takes the workflow for one the customer changed, and leaves it. There the customer's administrator takes `by_the_app` out of that step's condition, and keeps any test of your own beside it. So publish the version that uses them once your customers' sites run 27.1.0. Until then, [Refill reminders](repeat_reminders.md) shows a condition that works on both releases.

## When the customer's administrator changes it

The workflow is the customer's to change. Their administrator opens it in the Workflow Builder (search Desk for **Workflow Builder** and pick it; on v16 also the record type's list → **⋯** → **Settings** → **Workflow**, then the workflow's **⋯** → **Edit**) and can add a state, add an approver, change a step's role or condition, or add a task to a step (the step's *Transition Tasks*). **From release 27.1.0 your next version keeps their changes.** An update leaves a workflow that the administrator changed, or deleted, as they have it. The update screen says what your new version would change in it, and the administrator can add that in the Builder. A workflow that nobody changed takes your new version, and keeps the administrator's picture when your version ships none. Moving boxes is not a change. On release 26.12.0 an update that changes the workflow writes over their changes, and the Builder opens the states in one row. For the customer: [Add an approver yourself](../needs/documents/add-an-approver-yourself.md).

### Your app must still work after the change

The commonest change is a state of the customer's own before your last one, *Area manager checked* for example. If your service asks for its open states by name, the record waiting there drops out of its sight: in one app the next day was worked out over a day that was still waiting. [S65](../samples/s65_cash_office/README.md) is the worked example.

1. **Ask for what has not finished, never for a list of the open states.** A record in a state you do not know is still open: it keeps its place, and nothing is made twice.
2. **Know a finished record by a mark, not only by your last state,** because the customer may add a state after it. Let the workflow write the mark: a hidden, read-only Data field of your own with `no_copy`, named in `update_field` on your last state (`"update_field": "finished_as", "update_value": "Closed"`) and, with no `update_value`, on your first state, so a step back clears it. Finished is then *your last state, or the mark*. The mark must say which ending, for every ending. A field that your service writes as it finishes the record falls short of that: [S61](../samples/s61_consignment_payouts/README.md) reads the lines it counted as it paid, so it knows a payout moved on after *Paid*, but not one moved on after *Cancelled*, and its recipe tells the customer to add no state there.
3. **A record that finished before you added the mark has none.** It counts as finished only while it stands in your last state. Tell the customer to give a state they add after it the same *Update Field* and *Update Value*.
4. **Read the mark only where the site has it.** A site not yet updated answers a list read that names the field with HTTP 417. Never judge that by the mark: a record read on its own leaves its empty fields out. Look for a number field that the same version adds, which is always sent.
5. **No button goes round their step.** If your service has a move of its own from the first state ([S61](../samples/s61_consignment_payouts/README.md) moves a draft straight to *Paid*), tell the customer to change that row's **State** too: your service has no right to read the workflow, and the site allows a row that is there. Once the row is moved, the site refuses the move (HTTP 417, `WorkflowPermissionError`), and your answer says that another step comes first. Work figures out in the first state only. Keep the button on the record until it has finished, and answer in words elsewhere: which state it is in, and that it must be sent back first.
6. **The same for your save rules, buttons and reports:** a condition or a filter says *not finished*, never *in one of these states*. A `locked_in_state` rule names its states: the customer adds their own state after your last one to the rule, and again after an update that changes that rule. **Never fetch the mark into another record** (`fetch_from`) in the version that adds it: that update stops on the customer's site, which reads the field before it is there. Let your service check the other record instead.
7. **Test it.** For each workflow: another role on a person's step; a state before your last one, with every step that went to your last state starting there; a state after it. With a record waiting there, press every button, correct a figure, and make the next record. Every figure equals the unchanged workflow's. S65's `tests/test_retailer_steps.py` does it on a stand-in, whose record read leaves empty fields out as a site's does. Do it once on a sandbox too, as the administrator.

**Tell the customer:**

- **Where to put the step:** before the state your app acts on. After it, your app has already acted: a price is written, a day is closed.
- **How to make a step start somewhere else:** in the workflow's own form, not in the Builder. In the **Transitions** table they change the row's **State**, and its role, condition and tasks stay. The Builder does not move an arrow to another state: they would delete the step and type its condition again. Its picture may go on drawing the changed step from the old state; the table is what counts, and a save in the Builder keeps it.
- **Who fills the form there.** Only the role under **Only Allow Edit For** on their state's row can change the record's form in it. If someone still has to type something before your last step, it is that person's role, not the checker's.
- **What their step should wait for:** your own last step's **Condition**, copied onto the step to their state, less anything that is typed after the check. Without it, the checker can approve a record that is not ready, and nobody else can finish it.
- **To add a step back** from their state, for corrections. Every step back goes to your first state, which clears the mark, never to a state of their own in between.

## More you can add in the same manifest

- **A required field,** for example a budget code the order must carry: under `custom_fields`, `{"dt": "Purchase Order", "fieldname": "acme_po_approval_budget_code", "fieldtype": "Data", "label": "Budget code", "reqd": 1, "insert_after": "supplier"}`. A field you add to the customer's record type starts with your app's prefix.
- **A mail on submit**, with the order's print: under `notifications`, `{"name": "ACME PO APPROVAL submitted", "document_type": "Purchase Order", "event": "Submit", "channel": "Email", "subject": "Purchase Order {{ doc.name }} is submitted", "message": "{{ doc.supplier }}: {{ doc.grand_total }}", "recipients": [{"receiver_by_document_field": "owner"}], "attach_print": 1}`.
- **Numbering:** under `naming_rules`, `{"document_type": "Material Request", "prefix": "MR-BLR-", "prefix_digits": 5}`.
- **More steps,** such as head office above a higher amount: another state and another transition, each with a condition.
- **A reason asked on rejecting:** [A reason asked before a document is rejected](desk_action.md#a-reason-asked-before-a-document-is-rejected).
- **Approvals by store**, where each store manager approves for their store: [Approvals across stores](approvals_stores.md).

## What it may not do

A workflow may run on any record type except the till's record types (POS Invoice, the day's opening and closing, Customer, and what the till books). A sale must never wait for an approval that nobody at the counter can give. A state may write only a field that your app adds. The full list: [What an app may not do](../contracts/pages/what_an_app_may_not_do.md).

## Try it

```bash
ivn new acme_po_approval --from s11
cd apps/acme_po_approval
ivn check
ivn try
```

Then, on your sandbox: as the buyer, raise a Purchase Order over the amount; as the approver, open it and press **Approve**. The order reads *Approved*, and iVendNext submits it. To remove the app, uninstall it from **Retail Extension Package**. The workflow goes, and documents keep the state they were in.

## What to tell the customer

Orders over the amount wait for a Purchase Manager, and the buyer submits the rest. Whoever may act next gets a mail. Your administrator can change who approves, or add an approver, in the Workflow Builder; the app's next version keeps the change and lists what it would have changed, for the administrator to add.
