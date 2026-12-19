# Automation flows: your app keeps its own records in step, with no service

A customer wants your app's own count, status or follow-up record to change when one of their records changes: an order submitted, a request approved, a record cancelled. Until now that took a service of yours, hosted somewhere, reading the event feed and writing back with a key. On a version 16 site at release 27.1.0 or later your manifest can carry the rule instead, as an **automation flow**: the site runs it a moment after the save, as your app's own user, and nothing of yours is hosted.

The worked example is the POS app's own sample [`22_a_flow_that_keeps_the_apps_own_count.json`](../contracts/extension_contracts/samples/package_manifest/accepted/22_a_flow_that_keeps_the_apps_own_count.json): when a Purchase Order is submitted, add one to the app's *Orders placed* on the order's supplier, make one of the app's follow-up records, and tell the order's owner.

## Is a flow the right tool?

A flow adds what no other kind does: when a record is made, changed, submitted or cancelled, it **sets** one of your fields or **adds** to one of your numbers, on that record or on one it links to, or **makes** one of your records. For anything else, a kind you already know does it, on version 15 too:

| The customer wants | Use |
|---|---|
| The next approver mailed | `workflows` with `send_email_alert` ([Approvals by workflow](approvals.md), S11) |
| A mail or a bell note when a record is saved, submitted or reaches a date | `notifications` |
| Your server told that something happened | `webhooks`, or the event feed ([the event feed recipe](event_feed.md)) |
| Your field or record kept in step when the customer's record changes | **`automation_flows`** (this page) |

A flow may also send a bell note or a mail to the record's owner or the people it is assigned to, as one of its steps.

## The flow

In `manifest.json` (`"manifest_version": 2`), under `automation_flows`:

```json
{
  "name": "ACME FLW Count an order on its supplier",
  "document_type": "Purchase Order",
  "trigger_type": "Doc Submitted",
  "actions": [
    {"action_type": "Increment Field Value", "target": "supplier", "target_doctype": "Supplier",
     "field": "acme_flw_orders", "amount": 1},
    {"action_type": "Create Document", "doctype": "ACME FLW Follow Up",
     "values": {"purchase_order": "{{ doc.name }}", "supplier": "{{ doc.supplier }}",
                "note": "Check the delivery date with the supplier"}},
    {"action_type": "Send Notification", "channel": "System", "recipients": ["@owner"],
     "subject": "A follow-up was made for order {{ doc.name }} ({{ doc.supplier }})",
     "message": "Order {{ doc.name }} was counted for {{ doc.supplier }} and a follow-up was made for it."}
  ]
}
```

The same manifest adds the field `acme_flw_orders` (an *Int*, read only) to Supplier under `custom_fields`, and the record type `ACME FLW Follow Up` under `doctypes`. The sample has the whole manifest.

- **`trigger_type`:** *Doc Created*, *Doc Updated*, *Field Value Changed*, *Doc Submitted* or *Doc Cancelled*. For *Field Value Changed*, name the field in `trigger_field`, and if you want, the change in `from_value` and `to_value` (plain values).
- **`filters`:** run only for some records, as rows of a field, an operator and a plain value, joined by `and` or `or`: for example only one company's orders, `"filters": [["company", "=", "ACME Retail"]]`.
- **The four steps:**
  - *Set Field Value* (`field` and `value`, or several in `values`) and *Increment Field Value* (`field`, `amount`, on a number field): on fields your package added.
  - *Create Document* (`doctype`, `values`): one of your own record types.
  - *Send Notification* (`channel` *Email* or *System*, the bell; `recipients` `@owner` and `@assignees`, the people the record is assigned to when the flow starts; `subject`, `message`).
- **`target` and `target_doctype`:** a writing step works on the triggering record, or on a record it links to: `target` names the link field, `target_doctype` its record type. Above, the count goes on the order's Supplier.
- **Text** in a value, a subject or a message is plain words and whole references, `{{ doc.field }}` (the record the step works on: the linked record when the step has a `target`) or `{{ trigger.field }}` (the record that started the flow), nothing else.

Two things to add:

- **Give your record a link from its parent** (the `links` kind), so the Supplier shows its follow-ups under *Connections*. Without it the customer's administrator finds them only by searching:

  ```json
  "links": [{"doctype": "Supplier", "link_doctype": "ACME FLW Follow Up", "link_fieldname": "supplier", "group": "Follow-ups"}]
  ```
- **Say what the count counts.** It starts at the install, and it counts submissions: a cancelled order stays counted. To take it back off, add a second flow on *Doc Cancelled* whose step adds `-1`, and try it on your sandbox first.

`ivn check` warns of two shapes that run but go wrong: a *Doc Updated* flow whose step saves the same record starts itself again (it runs three times, then stops with an error), and a step that saves a submitted or cancelled record.

## The same app as a hosted service, beside it

| | A hosted service | A flow in the manifest |
|---|---|---|
| What you ship | the manifest with a feed (`registered_applications`), rights for your role, and a service you host | the manifest alone |
| What runs | your service reads the feed, then writes the count and the record over the API | the site, a moment after the save, in the background |
| What the administrator agrees to | the feed, the rights, and that your service holds your app's user's key | the flow: what starts it, what it does, as whom, with which rights |
| When your server is down | the events wait in the feed until you read them | nothing to be down |
| Version 15 | works | refused (below) |

A service still earns its place when the work needs logic: a figure worked out from other records, a call to another system, a decision a person makes. The [event feed recipe](event_feed.md) is the way to build it.

## What the customer's administrator sees

At install, the consent names each flow in words: what starts it, what each step does, that it runs as your app's own user (`<app>@integration.example`, with the role `<PREFIX> Integration` and the site's automatic *Desk User* role, never signing in), the rights that role is given to run it (read and write on the triggering record type, read and write on a linked record a step changes, and read, write and create on a record type it makes), and how to stop it. For the example it reads, in the customer's words: *when a Purchase Order is submitted*, it *adds 1 to Orders placed on its Supplier*, *makes a Follow Up record* and *tells the person who made the Purchase Order*; *Show details* lists each step exactly. `@owner` is the person who made the record. Because the follow-up and the note are made from the order itself, the app's user may also change Purchase Order: tell the customer why, before they ask.

- **No key** is made for a flow's user. If your app also has a feed or till rights, it has a key as before, and the consent says your service holds the flow's rights too.
- **A flow never submits.** A step that saves a submitted record works only on a field that may change after submit (`allow_on_submit`), and needs the submit right for your app's role in `role_rights`; the consent shows it.
- **To stop a flow:** search Desk for **Automation Flow**, open it and untick **Enabled**. Removing the app removes its flows and its user.
- **Your next version** rewrites a flow in place and keeps the administrator's *Enabled* as they left it. A flow you change or add is shown for consent again; a flow you drop is switched off. A flow the administrator deleted stays deleted.
- A flow belongs to the administrator who agreed to it, who gets a note if the site switches it off after ten failed runs in a row.

## Release 27.1.0 or later, version 16 only

A flow in a package runs on version 16 sites from release 27.1.0; release 26.12.0 installs the rest of the package without its flows, and warns *'automation_flows' is not a kind this product installs*. A version 15 site refuses the whole package with one line: *automation_flows needs iVendNext on version 16: this site's version has no automation flows*. `ivn check` reads a flow anywhere. If your app must also install on version 15, keep the service until those customers move.

## What it may not do

A flow in a package may not:

- run on, or aim a step at, the till's own records: the till's sales, its day's opening and close, and what a sale writes (Sales Order, Sales Invoice, Delivery Note, Payment Entry, Journal Entry, Customer, Contact, Address, the ledgers). The match runs inside the save, so a sale must never wait on it. To count on a customer, keep the count on a record of your own that links to the customer;
- run on a schedule or a date, or carry an *If*, a *Wait*, a branch or any code;
- call an address (use `webhooks`), assign a person or run a script;
- write a standard field or make one of the customer's own records (only your fields and your record types), or tell a named user or an address;
- start from or act on a user, a role, a permission or another flow, or another installed app's records (the till's open checks and layaway plans among them);
- say whom it runs as: always your app's own user.

The full list, each with its reason: [What an app may not do](../contracts/pages/what_an_app_may_not_do.md). `ivn check` names any rule a flow breaks.

## An admin's own flow, with no app

A customer's administrator, or your implementer, can build a flow in Desk on their own version 16 site, with no app: search Desk for **Automation Flow** and add a new one. The rules above bind packages only, so the administrator's own flow may sit on the day's close.

If all they want is a note when a store's day closes, that is a plain **Notification** (*Send Alert On*: *Submit*, on *POS Closing Entry*), on version 15 too. A flow earns its place when it does more: for example, on *POS Closing Entry*, *Doc Submitted*, one step *Assign to User*, with **Assign To** the area manager and **Description** *Review the day's close*. When a store closes its day, the close lands on the area manager's to-do list, with a bell note that it was assigned to them.

From release 27.1.0, on a site with the iVendNext POS app the administrator's step list also offers **Apply the approved price**: it sets an item's selling price from a record's `item`, `price_list` and `new_rate`, the same task an approval step runs ([A step that acts](approvals.md#a-step-that-acts)). A package's flow may not name it.

Keep an administrator's flow to the close or a goods receipt, never on every sale: a flow on the till's own records is matched inside the till's save. If the match meets an error, it is logged and the close still saves.

## Try it

Make an app, put the sample's `payload` in its `manifest.json` with your own name and prefix, add the `links` entry above, then:

```bash
ivn check
ivn try
```

On your version 16 sandbox at release 27.1.0 or later, read the flow in the install's consent, then submit a Purchase Order. Within a minute the supplier shows *Orders placed* 1, one follow-up record is made, and the order's owner has the bell note. Untick **Enabled** on the flow, submit another order: nothing more is counted.

## What to tell the customer

When an order is submitted, the app counts it on the supplier, makes a follow-up record and tells the person who placed the order, inside your iVendNext, with nothing hosted outside. It runs as the app's own user with only the rights the install shows; it may change purchase orders because it reads them to make the follow-up, and it changes nothing on them. Your administrator can switch it off on the flow's record, and the app's next version keeps that choice. It needs iVendNext's January 2027 release (27.1.0) or later.
