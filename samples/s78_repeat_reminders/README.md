# S78: Refill reminders (`pp_rpt`)

This app reminds customers when an item they buy on a cycle is due again, and gives each store its list of who is due. A monthly medicine, a box of daily contact lenses: on each such item the retailer sets **Lasts (days per unit)**, a field the app adds on Item. The cashier sells as always; nothing changes at the till.

Every hour the app's service reads the till's sales of those items (never a store's walk-in customer, nor one whose record is disabled) and keeps one *Refill due* per customer and item, due on the sale's date plus the units bought times the days one unit lasts, to the nearest day (a half day counts as a day): three boxes last three times as long. A figure put right on the item reaches every record that waits, and every one that is due and on no reminder yet. The records move by a workflow the retailer can change ([the recipe](../../recipes/repeat_reminders.md#when-the-retailer-changes-the-steps)):

| State | When |
|---|---|
| **Waiting** | the customer bought it and it is not due yet |
| **Due** | within 3 days of its date: on the store's list, and in a reminder if the customer agreed |
| **Done** | the store has put stock aside or spoken to the customer: the staff's own step, from the record's **Actions** |
| **Closed** | 30 days past its date with no new sale (*Lapsed*), every unit of the last sale returned (*Returned*), its order changed at the till to one without the item (*Order changed*), or its customer a store's walk-in customer (*Walk-in customer*) |

*Done* is the staff's one step. The app's service takes the others (*Due soon*, *Bought again* and *Close*), and no person is offered them, the Administrator included: each needs a mark the service writes (*Checked move*, hidden) and the record last saved by an installed app's own user.

When **Lasts** is changed on the item, the next pass dates again every *Waiting* record of it, and every *Due* one on no reminder yet: from the purchase day and the units left. One that is no longer due soon goes back to *Waiting*. A record already on a reminder, *Done* or *Closed* never changes.

A newer sale of the item to the customer, at any store, moves the record back to *Waiting* with its new date. Between 09:00 and 18:00 on the site's clock the service makes one *Refill reminder* a day for each customer with an item due who agreed to **Repeat purchase reminders** in the Consent app ([S69](../s69_consent/README.md)), on SMS, WhatsApp or Email, with the customer's phone or e-mail and the store. **The reminder carries no item**, so no medicine shows on a phone's locked screen; the retailer's own Notification on it sends the message.

Staff also call from the list, so a due record says what its customer **Said no to**: the channels, *Phone call* first, on which they withdrew *Repeat purchase reminders* in Consent. The service looks each hour. Blank is not a yes: the customer may never have been asked. For a customer who says *do not call me*, record a consent for *Repeat purchase reminders* on the channel *Phone call*, at *Withdrawn*, whether or not they had one (on a new one, clear *Given on* after the first save, which fills it).

**Industries:** Pharmacy, Optical

**When to use it:** a pharmacy, an optical store or any retailer whose customers buy the same item again on a cycle wants each store to see who is due and to remind the customers who agreed, before they buy it somewhere else.

## Start from it

```bash
ivn new acme_refills --from s78
```

## What to change

What a partner usually changes:

- **The rules:** `rpt.py`: how many days before the date a record turns *Due* (`REMIND_BEFORE`), when it lapses (`LAPSE_AFTER`), how far back an item's first read goes (`FIRST_DAYS`), the hours reminders are made (`REMIND_FROM`, `REMIND_UNTIL`), the purpose (`PURPOSE`) and the channels (`CHANNELS`).
- **The steps:** the workflow in `manifest.json`; a partner adds a *Called* state or a second reminder.
- **The names:** the record types in `manifest.json`; `RPT_PREFIX` names them for the service, and `RPT_CONSENT_PREFIX` names the retailer's Consent app (`IVENDNEXT CNS`, the App library's, by default).

More: the [recipe](../../recipes/repeat_reminders.md).

**Who needs a licence:** a Desk user for each person who uses it. Customers: none.

![The list on a 26.12.0 demo site: seven customers Due, with the phone, the item's name and the date; Said no to reads Phone call, SMS for one and Phone call for another](screenshots/01_list.png)

![A record Due: two units at 1.5 days each, due three days after the sale, on a reminder, with Actions open on Done](screenshots/02_record.png)

**The customer sets, in this order:**

1. On each item bought on a cycle, **Lasts (days per unit)**: how many days one unit of its stock unit lasts (30 for a monthly pack, 90 for a three-month box, 0.5 for a tablet taken twice a day). On a template, it covers the variants that leave it blank. For many items at once, use Data Import on Item. Do it as a user who may change items (on most sites the **Item Manager** role): a System Manager alone gets *Page item not found*.

   ![An item with Lasts (days per unit) set to 1.5](screenshots/04_lasts.png)

2. In the Consent app, add a purpose named exactly **Repeat purchase reminders** (*Needs no consent* off; Consent does not ship it), and record each customer's consent to it by channel (SMS, WhatsApp, Email, and Phone call where your staff ring customers), as a user who may see customers (a **Sales User**): a System Manager alone cannot pick the customer.
3. In **Role Permissions Manager**, give the app's role **PP RPT Integration** (*Refill reminders service*) **Read** on **Consent** and on **Consent purpose**: pick the record type, press **Add A New Rule**, pick the role by the name the list shows, *Refill reminders service*, and **Add** (the rule comes with **Read** ticked). The app's own user keeps the one role its install gave it, so the grant goes on the role. Without it, or without the purpose, no reminder is made: the stores' lists still work.
4. The role **PP RPT Staff** (*Refill reminders staff*) for the people who read the list and take *Done*. A user permission on their own store's warehouse shows them only their store's records; head office gets the role with none.
5. A Notification on **Refill reminder** for each channel you send, on *New*, each with its channel's condition: an SMS to *Mobile* with `"SMS" in (doc.channels or "")`, an e-mail to *E-mail* with `"Email" in (doc.channels or "")`, or a WhatsApp Notification with an approved template and `"WhatsApp" in (doc.channels or "")`. Write the `or ""`: the site tries a condition on an empty reminder when you save, and refuses `"SMS" in doc.channels` as invalid. Without the condition, a customer who agreed to WhatsApp alone would also get an SMS. Write words that name no item, for example *"It may be time to restock your regular items at {{ doc.store_name }}."* (*Store name* is the store's own name; *Store* is its warehouse ID.) An e-mail Notification also needs a **Subject** that names no item. An e-mail goes out through the site's outgoing e-mail account (with none, it waits in the Email Queue); an SMS needs the site's gateway in **SMS Settings** (with none, nothing is sent and nothing says so).

   ![A reminder: the customer, the date, the store and its name, the channel SMS and the mobile, and no item](screenshots/03_reminder.png)
6. Test with your own customer record and number: set **Lasts (days per unit)** to 1 on a test item and sell it to yourself at the till, with your consent *Given* and your mobile or e-mail on your customer; the next day, between 09:00 and 18:00, your reminder is made.

The first pass reads 180 days of sales of the marked items: a customer whose item is already overdue is on the list as *Due* with no reminder; reminders go only to customers whose date is still ahead (within 3 days) or today. The list sorts by date, so filter it by *Due* once: Desk remembers the filter.

**No reminder?** Check, in order: the purpose's exact name; the role's Read on Consent and Consent purpose; the customer's consent *Given* on that channel; a mobile (the till's phone, else the contact's) or an e-mail on the customer; the hours, 09:00 to 18:00 on the site's clock; the due date still ahead or today; the customer not disabled.

What the app's role may do, and no more:

- on the record types the app adds, read, write and create its records (`permissions` in `manifest.json`), and move the due records through the workflow's service steps (each step's condition needs the service's mark and its own save, so a person holding every role is offered none of them);
- from `role_rights`, read POS Invoice (the till's sales and returns), POS Profile (each till's own customer), Warehouse (the store's *Cash Customer*, one field asked for by name), Customer (the phone and e-mail, and whether the customer is disabled), Item (the repeat items) and System Settings (the site's time zone);
- read the Consent app's purposes and consents, once the retailer gives the role Read on them (setup step 3).

It changes no sale, no customer, no stock and no money, and never messages a customer itself. *PP RPT Staff* reads the due records and reminders, takes *Done*, and may pick a store, an item or a customer in the list's filters.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s78_repeat_reminders/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s78_repeat_reminders/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Set **Lasts (days per unit)** to 1 on an item. Sell it at the till to a customer with a phone; within the hour a *Refill due* reads *Waiting*, due tomorrow.
- In Consent, give the customer's consent to *Repeat purchase reminders* on SMS.
- The next day the record reads *Due*, and between 09:00 and 18:00 a *Refill reminder* is made: your Notification sends it.
- Put a mistyped **Lasts** right on the item: within the hour the records nobody was reminded of yet carry the new figure and date.
- Open the record and press **Actions** → **Done**.
- Sell the item to the customer again: the next pass moves the record back to *Waiting*, with the new date.

## What it does not do

- It never messages the customer itself, and a reminder names no item: the item stays on the store's list, which only the store's own users read.
- Sales made in iVendNext Desk or on a web store are not read: only the till's (*Sale* and *Order* modes).
- A customer who buys a second pack the same day at another till has the later sale's units only.
- A customer already reminded on a mistyped date is not reminded again on the right one: the record keeps its date.
- An item whose **Lasts** is emptied is followed no more: no reminder is made for it, and the records already made stay on the list until they lapse.
- When a corrected **Lasts** gives a date already past, the record is on the store's list and gets no reminder.
- When an order is changed to one without the item, the record closes; it does not go back to the purchase before that order. The customer's next purchase of the item starts it again.
- A record at a step the retailer added closes for a changed order at the night's pass, from 02:00, where that step has the app's own *Close* row.
- A return of an earlier sale than the last one does not move the date.
- A sale cancelled after the pass read it keeps its record until the next sale or the lapse.
- A customer's *stop* reply on WhatsApp withdraws nothing by itself: the care team withdraws the consent in Consent.
- To erase a customer, press the till's *Erase personal data* first: the customer is disabled from then on, so no pass makes a record again. A System Manager then deletes their *Refill due* and *Refill reminder* records, and their rows in **Deleted Document** (each deleted record leaves a full copy there, item included).
- A record already *Due* when its customer is disabled stays on the list until it lapses; one still *Waiting* stays *Waiting*.

## A store's walk-in customer

A sale with no customer on it goes to the *Cash Customer* on the store's Warehouse; where a store has none, the till refuses the sale. A till's POS Profile may name a customer too, often the same one, and often another at a new store. The service follows neither. A record already open for one closes at the next pass, with *Walk-in customer* in **Closed because** (at a step the retailer added, at the night's pass); one already on a reminder stays as it is and lapses.

## Make it your own

The app's prefix is a setting (`RPT_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. The service makes each record from the sales again, so a copy moves no records: its first pass reads 180 days of sales of the marked items.

## Versions

### 0.5.0

- **The due list says who said no.** Staff ring customers from it, and nothing on it showed that one had withdrawn. *Said no to* names the channels, *Phone call* first (`rpt.said_no`, `Service.say_no`), on each record that is due or at a step the retailer added. When Consent cannot be read, it is left as it stands. The column stands beside *Phone*. *Store* is no longer a column, only a filter above the list: with both, the last column was cut off on a 1440-pixel screen. On an updated 26.12.0 site the column comes last and is seen whole. An update asks for nothing new.
- **A disabled customer gets no record, so an erased one does not come back.** Each pass reads the sales again from a week before the newest, so a record deleted for an erased customer was made again within the hour, with the customer and the item. A record they still have is not started again by a late sale, and one still *Waiting* does not turn *Due*. This needs the service alone: a site not updated has it too.

### 0.4.0

- **A store's own walk-in customer gets no record and no reminder.** Up to 0.3.0 only the customer named on a till's POS Profile was left out, and the till rings a sale with no customer on it on the *Cash Customer* of the store's Warehouse. Where the two differ, the store's list held a record for nobody, and a reminder was made if that customer had consent and a number. The first pass after the update closes the open ones.
- **An order changed at the till to another item closes the first item's record** (*Order changed*). The till books a change as a new order and both stay submitted, so the record of the item that was taken off stayed on the store's list, and staff rang a customer about something they had not bought. An order changed before the pass reads it makes no record for that item, on a site not yet updated too. The first night after the update looks back 180 days.
- **The app's role reads Warehouse,** and *Closed because* has two reasons more. The right is new, so the retailer agrees to it once, at the update. On a site not updated, no record closes for the new reasons.
- The workflow did not change, so an update keeps the steps the retailer added. In a copy, take `rpt.py` and `service/app.py` again and add the right and the two reasons to your manifest.

### 0.3.0

- A corrected **Lasts (days per unit)** now reaches the records already made. Up to 0.2.0 each kept the figure of the day it was sold: *3* typed for *30* reminded the customer the day after buying and never on the right day, and *300* never in time, though the item was put right an hour later. Each pass dates again the *Waiting* records, and the *Due* ones on no reminder yet; a record already on a reminder, *Done* or *Closed* never changes.
- A record at a step the retailer added lapses and moves on like any other, where that step has the app's own *Close* and *Bought again* rows; up to 0.2.0 it stayed open for good. One the retailer moves on after *Closed* stays finished.
- An item whose **Lasts** is emptied, because it was typed on the wrong item, gets no more reminders.
- A list of names in a read is cut by its length: a chain with some 100 walk-in customers, long item codes or customers' names in another script made an address longer than a site takes, and the pass failed.
- The app is called *Refill reminders* (it was *Repeat purchase and refill reminders*), its screens *Refill due* and *Refill reminder*, its roles *Refill reminders staff* and *Refill reminders service*, and Desk's side menu shows the name, not the app's code. The record types, the app's id and the Consent purpose *Repeat purchase reminders* stay as they are.
- The workflow did not change, so an update keeps the steps the retailer added. No new right. The service also works on a site still on 0.1.0 or 0.2.0. In a copy, take `rpt.py` and `service/app.py` again.

### 0.2.0

- *Due soon*, *Bought again* and *Close* are the service's alone. The Administrator holds every role, so 0.1.0 offered them under **Actions**: a hand *Due soon* on a record due a month later put it on the store's list and the next pass sent the customer a reminder that day, and a hand *Close* left *Closed because* blank. Each step now needs the service's mark and its own save; the service moves a record in two writes (the mark, then the step), and any other write it makes clears a mark a lost answer left behind.
- The due date rounds a half day up: 5 tablets taken twice a day (2.5 days) are due in 3 days (0.1.0 rounded half to even, so 2). Records already made keep their date until the next sale or return.
- The list shows the item's name, not its code, and leaves out the customer's ID (the name is the first column), so the name column has their room.
- Deploy the 0.2.0 service before a site takes the new manifest: the new conditions refuse the 0.1.0 service's one-write move (a record waits where it is until the new service's pass). The 0.2.0 service moves records on a site still on 0.1.0 in one write, as before.
- An update brings the conditions with the workflow. On release 26.12.0 it writes the workflow again, so a change made in the Workflow Builder is replaced; from 27.1.0 a workflow you changed is left as it is and **What changes** names the steps: give each service step its condition: `doc.checked_move == "Due soon" and (doc.modified_by or "").lower().endswith(("@integration.example", "@integration.invalid"))` for *Due soon*, the same with *Bought again* or *Close* for theirs. An update adds the new field last and keeps the form's order; the list's columns and the field's words reach existing sites too.

### 0.1.0

- First version in the kit: one *Repeat item due* per customer and repeat item, kept by an hourly pass from the till's sales; *Waiting*, *Due*, *Done* (the staff's step) and *Closed*, in a workflow; one *Repeat reminder* a customer a day, with no item, on the channels the customer agreed to in Consent.
