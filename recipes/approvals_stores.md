# Approvals across stores — a store manager's limit, head office above it — the recipe

![The workflow in the Workflow Builder: Requested, then Approve by the store manager or head office, or Reject](../samples/s14_approvals_stores/screenshots/01_the_flow_in_the_builder.png)

This recipe is [Approvals by workflow](approvals.md) (S11) grown for a chain. A price change names its **store**; **the store manager of that store** approves a small change, **head office** approves any change; each store sees only its own requests; and **approving sets the price**, through iVendNext's own task *Apply the approved price* on the approve step. **Reference implementation:** `samples/s14_approvals_stores/` (a manifest and its tests, no service).

**When to use it.** When the person who may approve depends on the store and on the size of the change, and the retailer has more than one store.

**v16 sets the price; v15 does not.** The task runs on a v16 site. A v15 site installs the workflow without it: approving moves the request to *Approved* and sets no price, so someone allowed to change prices (the customer's pricing role) sets it on the price list.

## Steps

1. **Three roles.** The install makes each role the manifest names that iVendNext does not have, empty, for the customer to give to staff: *PP APS Requester*, *PP APS Store Manager* and *PP APS Head Office* in the sample (Desk shows them as *Store price requester*, *Store price approver* and *Head office price approver*). In a real roll-out use the chain's own roles, which the install leaves as they are.

2. **Install the app** (`samples/s14_approvals_stores/manifest.json`). It holds one record type and one workflow:
   - the **price change request**: item, price list, **store** (fixed once raised), **price now**, new price, reason, change tracking on;
   - a workflow of three states, *Requested → Approved*, or *Rejected*. Two steps approve, one for each approving role, and both run the task:

   ```json
   {"state": "PP APS Requested", "action": "PP APS Approve", "next_state": "PP APS Approved",
    "allowed": "PP APS Store Manager", "allow_self_approval": 0,
    "condition": "doc.price_now > 0 and doc.new_rate >= doc.price_now * 0.9 - 0.000001 and doc.new_rate <= doc.price_now * 1.1 + 0.000001",
    "tasks": [{"task": "Apply the approved price"}]},
   {"state": "PP APS Requested", "action": "PP APS Approve", "next_state": "PP APS Approved",
    "allowed": "PP APS Head Office", "allow_self_approval": 0,
    "tasks": [{"task": "Apply the approved price"}]}
   ```

   - **The limit is the condition.** The store manager's *Approve* is offered only for a change of up to 10% from the request's *Price now* (the 0.000001 keeps an exact 10%, such as 13.00 to 11.70, inside the limit). Above it, or for a first price (*Price now* 0), she sees only *Reject*, and the request waits for head office. Change the two numbers for another limit; the customer's administrator can change them in the Workflow Builder, and your next version keeps her change ([what an update does](approvals.md#when-the-customers-administrator-changes-it)).
   - **Nobody approves their own request:** `allow_self_approval: 0` on both approve steps. A step that says nothing lets its raiser take it.
   - **An approved or rejected request is closed:** those states' `allow_edit` is a role with no write on the request, so nobody edits a request whose price is already set. *Price list* offers selling lists only (`link_filters`).
   - **The approvers are told a request waits:** `send_email_alert: 1`.

3. **Fence each person to their store — in the retailer's iVendNext.** For every requester and store manager, one *User Permission* on *POS Profile* (their store). iVendNext then shows them, and lets them approve, their own store's requests only; a requester cannot raise a request for another store. Head office has no store fence: it sees all stores; so does a requester or store manager given the role and no User Permission. The install gives the requester select on *POS Profile* (`role_rights`), so the *Store* box lists the stores their User Permission allows, and head office the same, for the list's *Store* filter.

4. **What approving does.** The task sets the item's price on the request's price list and the approver reads *⟨item⟩ in ⟨price list⟩ is now ⟨price⟩*; a price the price list refuses refuses the step, and the request stays *Requested*. The task's rules: [A step that acts](approvals.md#a-step-that-acts).

   ![The store manager approves; the new price is set and said](../samples/s14_approvals_stores/screenshots/02_approved_price_set.png)

## Know these limits

- **The price now is the requester's.** It is typed when the request is raised, and may be out of date by the time the store manager approves; she checks it before she approves. Any requester of the store can change a waiting request, not only its raiser, and the timeline says who: where nobody may approve their own number, give no one both a raising and an approving role. An administrator who wants the condition to read the price list's own price writes that condition in the Workflow Builder, on the site.
- **The limit is per request, not cumulative.** Requests approved one after another each move the price by up to the limit.
- **Where several stores share one price list, one store manager's approval changes every store's price.** The store fence decides who approves, not whose price moves.
- **The workflow does not tie a price list to a store.** A request names any price list the requester may pick. A retailer with one price list per store gives each requester a User Permission on their price list too.
- **The day's list:** head office exports it from the request list's Report view, and each request's timeline says who approved it.
