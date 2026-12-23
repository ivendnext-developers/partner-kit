# Cycle count planner

Give each store a short list of items to count every week, on iVendNext Handheld, once head office releases it. Sample: [S82](../samples/s82_cycle_count_planner/README.md).

iVendNext Handheld shows a counter the draft stock counts given to them, under *The back office asked for a count*. Nothing in iVendNext chooses what to ask for, and in Desk a person can't save such a request without inventing a quantity for every line. This app chooses the items, has a person release the list, and makes and clears the request.

**Who needs a licence** for *Cycle count planner*: the app itself needs none. Its people: a Desk user for each person who releases the lists; the counters are the store's iVendNext Handheld users. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Add two fields on Warehouse: who counts there (a *Table MultiSelect* of a child type of yours with one Link to User) and how many items a week. Read the people as `<field>.user` in the list read: a multi-select has no column of its own.
2. Make a *Count list* record type with a table of items, and a workflow of two states. Let the workflow write a hidden mark on the last one (`update_field` on both states, a value on *Released* only). Your service sends a list that has the mark and no *Sent on*, and never asks what state it is in; the nightly work changes a waiting list only while it is still in your first state.
3. Each night, make the week's list for each store that has none: the store's stock from *Bin*, the highest value first, a page at a time, with the item's flags read through the link (`item_code.has_batch_no as has_batch_no`).
4. Every 15 minutes, turn each released list into one request (below) with a to-do for each counter: the to-do is what puts it on their Handheld.
5. Delete the request after a week, and only a draft that you have just read with your own field filled.
6. Share one run's time between your retailers (`pass_all`): with a function that ends after 15 minutes, one big chain would leave the rest without their lists.
7. Each night, read the submitted counts of the list's items at the store, by the count's own date: a count held on a device posts late and keeps its date.

## The count list

A controller opens **Count list**, looks at the *Proposed* ones, adds or deletes items, ticks the lists and takes **Actions** → **Release**. For chosen items at any time: **Add Count list**, the store, the items, **Release**. Give every field but the store and the item `no_copy`: people use **Duplicate** to ask another store for the same items, and it copies read-only fields too, so a copied *Sent on* would make a list that is never sent.

![A store's count list the next morning, on our test bench: the item with negative stock first, then the items by stock value, and two that read Difference posted](../samples/s82_cycle_count_planner/screenshots/02_count_list_results.png)

## A request that can't be posted as stock

A request is a draft Stock Reconciliation, and somebody with stock rights will one day press **Submit** on it. Write every line so that iVendNext refuses:

- **A rate of 0, written out** (`"valuation_rate": 0`), and never *Allow Zero Valuation Rate*. Left out, the rate is filled in from the books and the request would post.
- **A quantity that differs from the balance** (1, or 2 where the balance is 1): a line equal to the books is dropped at the save. A small whole number tells nobody the balance.
- **Never an item tracked by serial number or batch, or provided by a customer:** iVendNext takes those at no rate.
- **Never save the request again** once it is made.

Submit then answers *Valuation Rate required for Item …*, for the administrator too, from the form and from the list. We ran it on releases 26.12.0's and 27.1.0's code, with 101 lines as well (iVendNext submits more than 100 in the background).

## When the customer's administrator changes it

The service knows a list to send by the workflow's mark and a list already sent by its *Sent on*, so a step of the retailer's own works before or after *Released*: a list waiting at an added step is left as it is, and its store gets no new one meanwhile. [More on changed workflows](approvals.md#when-the-customers-administrator-changes-it).

## Taking a list back, and removing the app

A request links to its list, so iVendNext refuses to delete the list while the request is open: someone with the role *Stock Manager* deletes the request first. Before the app is removed, delete the open requests (the drafts with your field filled), or they stay behind as drafts nobody can submit.

## Limits

- iVendNext Handheld posts a count at once: nothing here holds a count for approval.
- A count that matches leaves no record, so *No difference posted* means matched or not counted.
- An item with little stock value may never come up; a controller adds it by hand.

## Make it your own

The prefix is a setting (`CCP_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually changes which items come first (sales, shrinkage, a category's turn), or adds an approver before the release.
