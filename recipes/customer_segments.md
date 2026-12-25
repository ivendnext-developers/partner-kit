# Customer segments

Keep lists of a retailer's customers by when they last came in, how often they come, what they spend, their loyalty level and the points they are about to lose, sized before they are used and kept up to date by themselves. Sample: [S79](../samples/s79_customer_segments/README.md).

A customer group in iVendNext is a static list, and it carries prices, tax and credit: never write a segment into one. This app keeps its own records instead: one activity row per named customer, worked out each night from the till's sales, and segments that are rules over those rows.

**Who needs a licence** for *Customer segments*: the app itself needs none. Its people: a Desk user for each person who uses it. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Make a record type of your own for **customer activity**: the customer (fetch their name), the customer group, the home store, the last visit, and visits and net spend for each period you count (S79: 90 and 365 days). Make every field read only: your service writes them.
2. Make a record type for the **segment**: a tick and figures for each condition, a table of stores and one of customer groups, and the fields your service writes back (how many members, how many still to come, a note).
3. Make a record type for the **member**: the segment, the customer, and the customer's name, phone and e-mail fetched by the site (`fetch_from`), so your service never asks for them (the site's answer to a member written brings the whole record back: drop it, and say so). Show the members under the segment with a `links` entry (list the member type before the segment in the manifest).
4. Put a workflow on the segment (*Draft*, *Active*, *Paused*), held by the people who build lists.
5. A hosted function on an hourly schedule, and a Desk action **Count** on the segment. A second one, **What they buy**, has a service of its own: a button added to a listed service clears its consent at the update.

## Customer activity

Read the till's sales with the record API's own sums, one grouped read per period: `count(name)`, `sum(base_net_total)` and `max(posting_date)` grouped by `customer, pos_profile`, never a store's walk-in customer ([below](#a-stores-walk-in-customer)), only *Sale* and *Order* modes (as the engine counts a sale), submitted sales only. Returns are a second read (`is_return` 1) whose negative totals come off the spend and are no visit. The till books a changed order as a new one that names the order it replaces (`custom_pos_recall_reference`), and both stay submitted, so one purchase would be two visits. Read those names from submitted *Order* invoices that are not returns (a delivery names its order in the same field, and an order made from a quotation names the quotation), then read the named orders and take each off (S79's `taken_off`). The till books an order's cancel as a return in the mode *Order* whose `return_against` names the order, and the order stays submitted: take off an order whose cancels give back all of its value, its cancels with it, and look up the customer's last visit again (S79's `cancelled` and `seen_again`). The home store is the warehouse of the POS Profile the customer visited most in the year. Page long reads (`limit_start`, ordered by the grouped fields), cut a list of names in a filter by its length (a site refuses a request line over 4,094 bytes; S79's `parts`), and write only the rows that changed.

## A store's walk-in customer

The till rings a sale with no customer on it on the *Cash Customer* (`custom_cash_customer`) of the store's Warehouse. The POS Profile's *Customer* may name another, which stands for nobody either: the till itself never lists it as a person to serve again. A list of people to contact leaves out both; a price or a tier goes by the Warehouse alone ([why](customer_owned_loyalty.md)). Give your app's role *Read* on Warehouse and ask for that one field by name. The answer is HTTP 403 where the right is missing (an older install of your app): go on with the POS Profile's alone. Any other failure must stop the night, or the walk-in customer comes back on every list.

## The night

The year of sales is read once a night, from a fixed hour on the site's own clock (System Settings *Time Zone*), never every hour. Keep the night's mark on a settings record of your own and set it only when nothing is left to write: a night that runs out of time carries on at the next pass. A customer disabled by the till's erase loses their activity row and every membership that night; a merge of two customers leaves two rows for one customer, so keep one.

![The Customer activity list (release 26.12.0): each named customer's home store, last visit, visits and net spend in the year](../samples/s79_customer_segments/screenshots/01_activity.png)

## A segment

Turn each ticked condition into a list filter on the activity rows, so the site does the filtering: the last visit between two dates worked out from today, a period's visits and spend at least and at most, the home store and customer group `in` a list. Count is one filtered `count(name)` read, answered within the press's 10 seconds. Offer no personal attribute (a birth date, a gender) as a condition.

## Loyalty conditions

A member's level and points live in the loyalty app, so the night copies what a condition needs onto the activity row: the tick, the level and one date, the next day the member has fewer points than now. One date answers any number of days a person types.

- **Which day.** Add up the *Loyalty Journal* rows still in date by expiry day, oldest first; the first day the sum is above zero is the day. Points spent are rows below zero with an expiry day of their own, so a day whose earned points are all spent takes nothing (`seg.py` `next_to_expire`). Add the program's days of grace where it allows them: the till does.
- **How to ask.** The journal has no index on the customer. On a million rows, one read grouped by customer took 10 seconds a page on our test bench; the same question for 1,000 named members took half a second. Name them in the request's body, never in the address, each list as JSON text (release 26.12.0 answers a bare list with HTTP 500).
- **A renamed level** stays under its old name on the customer, and a loyalty plan that names the level then gives that customer nothing. Keep the level on your row as a Link: the site renames it there.
- **A member who never bought** has points too. Give them a row, and leave them out of every segment without a loyalty condition (`last_visit` *is set*), or lists made before your update grow.
- **Is this site updated?** A tick box on your settings answers 0 on an updated site and is absent before: ask nothing new until it is there.

## What they buy

One press adds up the sales' lines of the segment's customers by item group: `items.item_group` with `sum` over `base_net_amount`, grouped, with the customers named in the request's body, 1,000 a read. Use the rules your visits use, so the two agree: a *Sale* and an *Order* count, the *Delivery* that hands an order over does not, an order replaced or cancelled whole is left out with its cancels, and a return comes off.

**Who may see it.** The press gives your service the person's login, not what they may see. Let the site decide: ask for a store in the dialog (the site takes only one the person may read), and write the answer on a record with that store as a Link. Name the segment as text, not as a Link, or the answer stops the segment's deletion.

Stop adding up in time to answer. S79 starts no read 4.5 seconds after the press; past that it writes the record as *Working* and the hourly pass finishes it.

## The members

Every pass, for each *Active* segment, read the customers who fit and its members, and add and delete the difference. Where the segment names a Consent purpose, read Consent as its own sender does ([S69's `ask.py`](../samples/s69_consent/ask.py)): the newest consent per customer on the segment's channel decides, *Given* is yes. Make the channel required once a purpose is named: a list exported for e-mail must not hold a customer who gave consent by SMS only. Your app's own user keeps the one role its install gave it, so the retailer gives that role Read on Consent's two record types; a read Consent refuses leaves the members as they were and says so on the segment. A *Paused* segment keeps its members, with a few exceptions: each night, an erased customer, a store's walk-in customer and a customer without the consent it asks for leave it, or a list paused before a campaign would still name people who said no. A site that was slow is asked again at the next pass. One back in *Draft* loses its members, so it can be deleted. Each night, save again a member whose customer changed after it: the site fetches the new phone. Fetch the contact's mobile and e-mail too, for customers the till kept none for, and show them as columns in the members' list.

![A member (release 26.12.0): the customer's name, and the mobile from their contact where the till kept no phone](../samples/s79_customer_segments/screenshots/02_member.png)

## When the retailer changes the steps

The retailer's administrator can add a step to the workflow, for example *Head office checked* between *Draft* and *Active*. The service acts on two states only: it keeps the members of *Active* and empties *Draft*. It treats every other state, one the retailer added included, as *Paused*: it makes no member there and keeps the ones it finds, but for a consent withdrawn. So a segment that waits for a yes has no members until it is *Active*, and a list that moves on after *Paused* is still kept. The service takes no step itself, so no button goes round one.

To add the check: search Desk for **Workflow** and open the one for *Customer segment*. Under **Document States** add *Head office checked*, with the role that checks under **Only Allow Edit For**. Under **Transitions** add two rows with that role under **Allowed**: from *Draft*, **Approve** to *Head office checked*, and from *Head office checked*, **Reject** to *Draft*. Then change the **State** of the row that led from *Draft* to *Active* to *Head office checked*, and nothing else in it. Give a role that is new to segments *Read* and *Write* on *Customer segment* in **Role Permissions Manager**. The check covers **Activate**: **Resume** still takes a paused segment back to *Active* without it, so give *Active* and *Paused* to the same role under **Only Allow Edit For** if it must see every change of a rule. Never rename or delete the app's own states and actions.

## Limits

- Only the till's sales are read (*Sale* and *Order* modes): a customer who never bought at a till is in no segment, unless they are a loyalty member and a loyalty condition is ticked.
- Count is before consent; an Active segment's members are only those who gave it.
- The activity changes once a night; a member's phone follows the customer within a day, and a paused list follows a consent withdrawn within a day.

## Make it your own

The prefix is a setting (`SEG_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually adds a condition (an item group bought) as an activity field the night writes, an approval before *Activate*, or a sender that reads the members.
