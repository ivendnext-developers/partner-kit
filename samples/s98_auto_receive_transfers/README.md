# S98: Auto-receive transfers (`pp_atr`)

A store that forgets to receive a shipment has the goods on its shelf and not in its stock: the till sells them into a shortage, and head office sees stock on a lorry that arrived days ago. With this app, a shipment sent against a store's stock request, which nobody there has received or begun to receive, is received automatically once the hours that store has set have passed. The people named for the store are told, and a manager answers whether everything came.

**The receipt is iVendNext's own.** The service asks the site for the entry Desk's **End Transit** button builds, and posts that: the same items, quantities, batches and serial numbers that were sent, out of the transit warehouse and into the store. It works out no quantity itself.

![The record of a shipment that was received automatically: the goods sent, and what the store's manager chooses under Actions](screenshots/auto-receive-transfers-to-check.png)

**It takes a shipment only when it can carry it exactly, and once.** It checks the entry line by line before it posts it and reads back what was booked. It cancels its own receipt if that is not what was sent, if somebody received the shipment in the same moment, or if a count dated before the receipt is entered within a day after it. What it can't carry it leaves to the store's people, and says why.

| Where | What happens |
|---|---|
| a store, *Warehouse* in iVendNext Desk | three settings: the hours, the first day, and who is told. A store with no hours is never received for |
| every 15 minutes | the service takes the shipments whose time is up, oldest first |
| e-mail and the Desk bell | the store's people read what was received, or why it was not and what to do |
| **Auto-received transfer**, in iVendNext Desk | one record a shipment, with the goods sent. A manager chooses **All arrived** or **Something is missing or wrong** under **Actions**; a stock controller chooses **Stock corrected**. Everyone with the role *Stock Manager* is told of what is missing, and of what was left to people |

![A shipment that was left to the store's people: the record says why, and what to do](screenshots/auto-receive-transfers-left.png)

**Industries:** Grocery, Pharmacy

**When to use it:** a store has its own receiving step and sometimes forgets it. A chain that wants no receiving step at all, and whose senders hold both stores, needs no app: *Move* on iVendNext Handheld puts the goods straight into the other store.

**It needs release 27.1.0,** the first with the call `transfer_to_receipt`. A site on an earlier release refuses the whole install and keeps nothing of it.

## Start from it

```bash
ivn new acme_receive --from s98
```

## What to change

What a partner usually changes:

- **Which shipments:** `store_for`, `due` and `stores_of` in `atr.py`. A longer wait for goods from the main warehouse is a line in `due`.
- **What stops one:** `Pass.take` in `service/app.py`. A shipment that carries a seal number, or one over a value, can be left to people there.
- **How many a pass takes:** `MOST` in `service/app.py`, fifty.
- **The words:** the reasons a shipment is left stand together at the top of `atr.py`; the notices are in `manifest.json`.
- **The names:** the record types and the store's fields in `manifest.json`; `ATR_PREFIX` names them for the service.

More: the [recipe](../../recipes/auto_receive_transfers.md).

**Who needs a licence:** a Desk user for each person who sets it up or is named on a store. Staff who receive on the Handheld need nothing more.

**The customer sets, on each receiving store (Warehouse):**

![The three settings on a store: the hours, the first day, and the people to tell](screenshots/auto-receive-transfers-store.png)

1. *Receive automatically this many hours after sending*. Count from the sending, not from the arrival: allow for the journey and for the time the store needs to receive.
2. *Starting with transfers sent on*. A shipment sent before that day is never received by the app, so that the day a store is switched on does not receive every old shipment that never came.
3. *Tell these people*. Name the store's manager (*Retail Manager*), who answers.

Where the customer's stock entries go through an approval workflow, the app's receipt is submitted past its steps. Where a save rule or a permission says who may submit a stock entry, let the role *Auto-receive transfers service* through.

Changing a Warehouse takes the role *Item Manager*. The site asks for the last two as soon as the first is filled.

What the app's role may do, and no more:

- on the app's own record, read, make and write (`permissions` in `manifest.json`);
- from `role_rights`: read, make, write, submit and cancel *Stock Entry* and *Serial and Batch Bundle*; read *Warehouse*, *Material Request*, *Stock Reconciliation* and *System Settings*.

It cancels only a receipt it made itself, for the shipment its own record names. A cancel takes *Write* on *Stock Entry*, and for batch and serial goods *Cancel* on *Serial and Batch Bundle*.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s98_auto_receive_transfers/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s98_auto_receive_transfers/tests/canaries.py` (each rule that can fail, taken out one at a time). One pass by hand: `python3 service/app.py --pass service/.env.local`.

## Try it on a sandbox

- Set a store to 1 hour, starting today, and name yourself.
- Make a **Material Request** for that store (*Material Transfer*), submit it, and choose **Create**, then **Material Transfer (In Transit)**. Pick a transit warehouse and submit the entry.
- After an hour and at most 15 minutes the store has the goods, and your bell says so. Open the record and choose **All arrived**.
- Send another, and cancel its receipt in Desk once it is received. The next pass moves the record to *Receipt canceled*, and the shipment is in transit again. Receive it by hand, and the pass after moves it to *Received by hand*.

## What it does not do

- It can't know whether the goods arrived. It books what was sent, tells the store's people at once, and keeps the record open until somebody answers.
- It leaves alone a shipment with no stock request, for more than one store, or that somebody has begun to receive: what is left of it stays in transit.
- It leaves to people, with a record that says why, a shipment whose goods were counted at the store or in the transit warehouse since it was sent, or that another stock entry took out of transit.
- It does not receive a purchase from a supplier.
- It tries each shipment once.

## Make it your own

Copy it with `ivn new`, give it your prefix, change what the section *What to change* names, and host it: [Copy one of our apps and adapt it](../../recipes/make_it_your_own.md). `ATR_PREFIX` carries the prefix to the service. The service keeps nothing between passes, so a move to your copy moves the stores' three settings and the records alone.

## Versions

### 0.1.0

- First version in the kit: the store's settings, the pass that receives, the record and its workflow, and the notices.
