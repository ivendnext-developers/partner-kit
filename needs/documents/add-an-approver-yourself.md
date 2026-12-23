---
id: add-an-approver-yourself
title: Add an approver yourself
area: documents
topic: approvals
asks: Our administrator adds a second approver, or changes who approves, without going back to the partner
status: ready-with-limits
door: configure
blocked-by: -
recipe: recipes/approvals.md
sample: samples/s14_approvals_stores
request: -
app: none
verified: 2026-12-23 · a v16 bench: S65's three workflows changed as the administrator, a state before and a state after the app's last one, and every figure the same; 2026-12-07 · a v16 sandbox: seven apps' workflows installed with their pictures
---
## What you build
Nothing. Every administrator can change a workflow: search Desk for **Workflow** and open it. There she adds a state and a step for the second approver, changes a step's role or its condition, or adds a task to a step. **Workflow Builder** on the same page draws it. An app's workflow installs laid out, so she sees the flow as a picture. Ship your workflow with its picture (`workflow_data`, from `ivn capture`), and every step that must stay two-person with `allow_self_approval: 0`.

The new state goes **before** the state that your app acts on. She adds a row under **Document States**, and two under **Transitions**: the step to the new state, and one back to the first state for corrections. *Approve* and *Reject* are ready to use as actions. Then she changes the **State** of every row that led to the state your app acts on, so that it starts from the new one; its role and condition stay. (The Builder cannot move an arrow to another state.) She copies that row's **Condition** onto the step to her new state, less anything that is typed after the check, so nobody approves a record that is not ready. **Only Allow Edit For** on the new state is the one role that can change the record's form there: the person who still has something to type, who may not be the approver. A new step has **Allow Self Approval** ticked, and a new role also needs *Read* and *Write* on the record. She never renames or deletes a state or an action of your app.

## Limits
- A step added after the state your app acts on comes too late: the price is written, or the order sent, before the second person looks.
- Your app must know a finished record from one that waits in a state it has never seen: *Your app must still work after the change* in this card's recipe.
- On release 26.12.0 an update that changes the workflow writes over her changes, so she makes them again. From release 27.1.0 your app's next version keeps them: an update leaves a workflow she changed as she has it, and its screen says what the new version changes in it, for her to add. A step that acts (a task on the step) also needs release 27.1.0.
- A workflow cannot run on the till's own records, such as POS Invoice.

## Tell the customer
Your administrator can change who approves, and add an approver, in the workflow's form; put the new step before the one that does the work. From release 27.1.0 the app's updates keep the change and list what they would have changed, for her to add; on release 26.12.0 an update that changes the steps writes them again.
