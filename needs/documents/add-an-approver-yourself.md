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
verified: 2026-12-07 · a v16 sandbox (POS 2.1.0.779): seven apps' workflows installed with their pictures; two opened laid out in the Workflow Builder
---
## What you build
Nothing. Every administrator has the Workflow Builder: search Desk for **Workflow Builder** and pick the workflow (on v16 also the record type's list → **⋯** → **Settings** → **Workflow**, then the workflow's **⋯** → **Edit**). There she adds a state and a step for the second approver, changes a step's role or its condition, or adds a task to a step. An app's workflow installs laid out, so she sees the flow as a picture. Ship your workflow with its picture (`workflow_data`, from `ivn capture`), and every step that must stay two-person with `allow_self_approval: 0`.

## Limits
- Your app's next version keeps her changes: an update leaves a workflow she changed as she has it, and its screen says what the new version changes in it, for her to add in the Builder. A step that acts (a task on the step) is v16's.
- A workflow cannot run on the till's own records, such as POS Invoice.

## Tell the customer
Your administrator can change who approves, and add an approver, in the Workflow Builder; the app's updates keep the change and list what they would have changed, for her to add.
