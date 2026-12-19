# Approvals across stores

![The workflow in the Workflow Builder: Requested, then Approve by the store manager or head office, or Reject](../samples/s14_approvals_stores/screenshots/01_the_flow_in_the_builder.png)

This recipe extends [Approvals by workflow](approvals.md) (S11) for a chain. Each store manager approves a small change, and head office approves any change:

- a price change names its **store**;
- **the store manager of that store** approves a small change;
- **head office** approves any change;
- each store sees only its requests;
- **approving sets the price**, through iVendNext's task *Apply the approved price* on the approve step.

**Reference implementation:** `samples/s14_approvals_stores/` (a manifest and its tests, no service).

**When to use it.** Use it when the person who may approve depends on the store and on the size of the change, and the retailer has more than one store.

**Release 27.1.0 sets the price; 26.12.0 does not.** The task is the iVendNext POS app's, from release 27.1.0. On release 26.12.0, or on v15, the workflow installs without it, with no message (approving shows no new price): approving moves the request to *Approved* and sets no price, so someone allowed to change prices (the customer's pricing role) sets it on the price list.

**Who needs a licence** for *Price-change approvals across stores*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Three roles.** The install makes each role the manifest names that iVendNext does not have, empty, for the customer to give to staff: *PP APS Requester*, *PP APS Store Manager* and *PP APS Head Office* in the sample (Desk shows them as *Store price requester*, *Store price approver* and *Head office price approver*). In a real roll-out, use the chain's roles, which the install leaves as they are.

2. **Install the app** (`samples/s14_approvals_stores/manifest.json`). It has one record type and one workflow:
   - the **price change request**: item, price list, **store** (fixed once raised), **price now**, new price, reason, change tracking on;
   - a workflow of three states, *Requested → Approved*, or *Rejected*. Two steps approve, one for each approving role, and both run the task:

   ```json
   {"state": "PP APS Requested", "action": "PP APS Approve", "next_state": "PP APS Approved",
    "allowed": "PP APS Store Manager", "allow_self_approval": 0,
    "condition": "doc.price_now > 0 and doc.new_rate >= doc.price_now * 0.9 - 0.000001 and doc.new_rate <= doc.price_now * 1.1 + 0.000001",
    "condition_words": "the price now is set and the new price is within 10% of it",
    "tasks": [{"task": "Apply the approved price"}]},
   {"state": "PP APS Requested", "action": "PP APS Approve", "next_state": "PP APS Approved",
    "allowed": "PP APS Head Office", "allow_self_approval": 0,
    "tasks": [{"task": "Apply the approved price"}]}
   ```

   - **The limit is the condition.** The store manager's *Approve* is offered only for a change of up to 10% from the request's *Price now* (the 0.000001 keeps an exact 10%, such as 13.00 to 11.70, inside the limit). Above it, or for a first price (*Price now* 0), the store manager sees only *Reject*, and the request waits for head office. Change the two numbers for another limit. The customer's administrator can change them in the Workflow Builder, and your next version keeps that change ([what an update does](approvals.md#when-the-customers-administrator-changes-it)).
   - **Nobody approves a request they raised:** `allow_self_approval: 0` on both approve steps. A step that says nothing lets the person who raised the request take it.
   - **A decided request is closed.** The `allow_edit` of the approved and rejected states is a role with no write on the request, so nobody edits a request whose price is already set. *Price list* offers selling lists only (`link_filters`).
   - **iVendNext tells the approvers** that a request waits: `send_email_alert: 1`.

3. Limit each person to their store, in the retailer's iVendNext. Give every requester and store manager one *User Permission* on *POS Profile* (their store). iVendNext then shows them only their store's requests, and lets them approve only those. A requester cannot raise a request for another store. Head office has no store limit and sees all stores. So does a requester or store manager who has the role and no User Permission. The install gives the requester select on *POS Profile* (`role_rights`), so the *Store* box lists the stores their User Permission allows, and head office the same, for the list's *Store* filter.

4. **What approving does.** The task sets the item's price on the request's price list and the approver reads *⟨item⟩ in ⟨price list⟩ is now ⟨price⟩*; if the price list refuses the price, the step fails, and the request stays *Requested*. The task's rules: [A step that acts](approvals.md#a-step-that-acts).

   ![The store manager approves; the new price is set and said](../samples/s14_approvals_stores/screenshots/02_approved_price_set.png)

## Know these limits

- **The price now is the requester's.** The requester types it when they raise the request, and it may be out of date by the time the store manager approves. The store manager checks it before they approve. Any requester of the store can change a waiting request, not only the person who raised it, and the timeline says who changed it. If nobody may approve a number they typed, give no one both a raising and an approving role. An administrator who wants the condition to read the price from the price list writes that condition in the Workflow Builder, on the site.
- **The limit applies to each request.** It does not add up: requests approved one after another can each move the price by up to the limit.
- **Several stores may share one price list.** Then one store manager's approval changes the price in every one of those stores. The store limit decides who approves, not whose price changes.
- **A price list is not tied to a store.** A request names any price list that the requester may pick. A retailer with one price list per store gives each requester a User Permission on their price list too.
- **The day's list:** head office exports it from the request list's Report view, and each request's timeline says who approved it.
