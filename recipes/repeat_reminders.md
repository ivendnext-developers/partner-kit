# Refill reminders

Remind customers when an item they buy on a cycle is due again, and give each store its list of who is due. Sample: [S78](../samples/s78_repeat_reminders/README.md).

Nothing in the till or in iVendNext knows that an item is bought again: a sale is a sale. This app adds one number on Item, how many days one unit lasts, and follows the till's sales from outside, keeping one record of its own per customer and item and a reminder per customer a day.

**Who needs a licence** for *Refill reminders*: the app itself needs none. Its people: a Desk user for each person who uses it. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Add a field on Item, *Lasts (days per unit)* (a number: 0.5 for a tablet taken twice a day). On a template it covers the variants that leave it blank: read the marked templates' variants (`variant_of`) once a pass.
2. Make a record type of your own, one record per customer and item: the customer, the item, the store of the last sale, the last sale, when, the units bought and returned, the days per unit and the date it is due. Fetch the customer's name and phones onto it (`fetch_from`), so a store can call, and give it a read-only text field for the channels the customer said no to (S78's `said_no`), shown in the list. Keep the list to four columns beside the name and the state: a fifth is cut off on a laptop's screen, with nothing to show that the list goes on. Add a hidden, read-only text field for the mark your service writes before each step (S78's `checked_move`).
3. Put a workflow on it, with a step for each move your service makes (held by your app's own role) and one for the staff (*Done*). Give each service step a condition only your service's save meets. S78's *Due soon* reads `doc.checked_move == "Due soon" and (doc.modified_by or "").lower().endswith(("@integration.example", "@integration.invalid"))`: the mark, and the record last saved by an installed app's own user. *Bought again* and *Close* read the same with their own name. Once your customers' sites run release 27.1.0, `by_the_app and doc.checked_move == "Due soon"` says the same ([a step only your app takes](approvals.md#a-step-only-your-app-takes)); keep the mark. A condition is read on the record as it was before the save, so the service writes the mark first, then takes the step in a second write that clears it; any other write the service makes to a record clears a mark a lost answer left behind.
4. Make a second record type for the reminder: the customer, the store, the date, the mobile and e-mail, and the channels allowed. **Give it no item field**: the retailer's message is written from its fields, so it can never name a medicine.
5. A hosted function on an hourly schedule: read the marked items, the stores' walk-in customers (the *Cash Customer* of each Warehouse and each POS Profile's *Customer*: [why both](customer_segments.md#a-stores-walk-in-customer)) and the site's clock (System Settings *Time Zone*); read the till's sales and returns of those items (one read with the child table's fields, filtered on the line's item); move the records; make the day's reminders in the store's hours.

## The list

The due record type's list, in Desk, is the list: one row per customer and item, its state shown by the workflow, sorted by the date. Staff open a record and take **Actions** → **Done** once they have put stock aside or spoken to the customer. A user permission on a store's warehouse shows a store only its records.

A list with a phone number is a call list. Each pass, write on every open record the channels its customer withdrew in Consent, *Phone call* among them: read the withdrawn consents of your purpose (few), then all the consents of those customers who are on the list, newest first. Write only what changed, and leave it as it stands when Consent cannot be read.

Make no record for a customer whose record is *Disabled*. *Erase personal data* disables the customer and keeps the sales, and your pass reads a week of them again: without the check, a record that was deleted for them comes back within the hour, with their ID and the medicine.

![A record Due, Actions open on Done](../samples/s78_repeat_reminders/screenshots/02_record.png)

A user who holds every role, such as the retailer's administrator, holds your app's own role too, so a service step with no condition is offered to them under **Actions**. Taken by hand, *Due soon* puts a record on the list and on the next reminder however far ahead its date, and *Close* takes it off the list with no reason. The condition in step 3 keeps those steps your service's alone (see [approvals](approvals.md) for conditions).

## The dates

- A record is due on its last sale's date plus the units bought (in the stock unit, less any returned) times the days one unit lasts, to the nearest day: say how a half day counts (S78 counts it as a day, so 5 tablets taken twice a day are due in 3 days, never in 2).
- Read sales from a week before the newest sale you follow (a till offline for days sends its sales with their own dates), and an item you follow for nobody yet from further back (S78: 180 days), so a newly marked item finds its customers.
- The number on the item is typed by hand, so it will be put right one day: 3 for 30 reminds a customer the day after buying. Each pass, compare the days each open record holds with the item's now (one grouped read), and date again the ones nobody was reminded of yet, from the sale and the units left. Never touch one already on a reminder.
- The newest sale wins: compare the sale's date and time, never its name. A sale read twice moves nothing.
- A return against the record's last sale takes its units off: read all the returns of that sale afresh each time, so a return read twice is counted once.
- The till books a changed order as a new one that names the order it replaces (`custom_pos_recall_reference`), and both stay submitted. Leave the replaced ones out of the sales you follow, and close a record that still names one, unless a newer sale of the item is read and not written to the record yet: the new order does not hold its item. Give each reason to close its own word in *Closed because*, so the store can tell why.
- Turn a record *Due* a few days before its date (never on the day it was bought), and close it a while after with no new sale.

## When the retailer changes the steps

The retailer's administrator can add a step to the workflow, for example *Called* between *Due* and *Done*. Your service must not list the open states: ask for the records *not* in a state you know, whose *Closed because* is empty, and let them lapse like the others. One the retailer moves on after *Closed* keeps why it closed, so it stays finished. S78 does this in `pass_site` and `plan_dates`. Where the site refuses the move, the record stays where it is.

To add the step: search Desk for **Workflow** and open the one for *Refill due*. Under **Document States** add *Called*, with *Refill reminders staff* under **Only Allow Edit For**. Under **Transitions** add a row from *Due*, **Review** to *Called*, for the staff, and change the **State** of the staff's *Done* row from *Due* to *Called*. Then give *Called* the app's own two steps: **Close** to *Closed* and **Bought again** to *Waiting*, both with *Refill reminders service* under **Allowed** and the **Condition** copied from the row of the same name that starts at *Done*. Without those two rows a record at *Called* stays there: it never lapses, and a new purchase does not move it. Never rename or delete the app's own states and actions.

## The message

Consent decides who hears. Read the retailer's Consent app as its own sender does ([S69's `ask.py`](../samples/s69_consent/ask.py); S78 copies its rule, so a copy of the sample runs on its own). Your app's own user keeps the one role its install gave it, so the retailer gives that role Read on Consent's two record types in Role Permissions Manager: a grant in your manifest would be refused on a site without Consent. Read the purpose first (one marked *Needs no consent* reaches everyone), then the customers' consents for it by channel, newest first: *Given* is yes, *Withdrawn* or no record is no. A read Consent refuses is no answer: make no reminder. Put on the reminder only the channels that say yes and have an address: the till's phone (`custom_phone_no`) else the contact's mobile (`mobile_no`) for SMS and WhatsApp, the till's e-mail (`custom_email`) else the contact's (`email_id`).

A manifest's notification goes by e-mail or the in-app bell only, never by SMS or WhatsApp, so the retailer makes its own Notification on the reminder, on *New*, one per channel, each with its channel's condition (`"SMS" in (doc.channels or "")`: the site tries a condition on an empty record when the Notification is saved, and refuses one that fails on a blank field): the reminder carries the mobile for SMS and WhatsApp alike. Make reminders only in the store's hours on the site's clock, one per customer a day.

## Limits

- Only the till's sales are read (*Sale* and *Order* modes): a sale made in Desk or on a web store is not.
- Two sales of the item to one customer on one day count the later one's units.
- A return of an earlier sale than the last does not move the date.
- The reminder carries no item; the store's list does, and only the store's own users read it.

## Make it your own

The prefix is a setting (`RPT_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually changes the days (`rpt.py`), adds a *Called* state or a second reminder, or reads a pharmacy's prescriptions instead of the item's days.
