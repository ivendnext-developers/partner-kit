# S79: Customer segments (`pp_seg`)

This app keeps lists of the retailer's customers by when they last came in, how often they come and what they spend, sizes a list before it is used, and keeps it up to date by itself. Nothing changes at the till: the cashier sells as always.

Each night the app's service reads the till's sales of the last 90 and 365 days, added up by customer and till (never a store's walk-in customer), and keeps one *Customer activity* per named customer who bought at a till: the last visit, visits (each sale is one visit; an order changed at the till is one, at its last value; one cancelled whole is none) and net spend (sales less returns, before tax) in the last 90 and 365 days, the home store (the store whose tills the customer visited most in the year) and the customer group.

A *Customer segment* is a rule from a short list of conditions; a customer fits when every ticked condition holds:

| Condition | Example |
|---|---|
| **Last visit** between two numbers of days ago | 60 to 180 days ago |
| **Visits** in the last 90 or 365 days, at least and at most | at least 6 in the year |
| **Net spend** in the last 90 or 365 days, at least and at most | at least 500 in 90 days |
| **Home store** is one of a list | the two city stores |
| **Customer group** is one of a list | Gold |
| **Loyalty member** | every member, one who never bought at a till too |
| **Points about to expire** in the next days | members with points that expire in the next 30 days |
| **Level** is one of a list | Gold and Platinum |
| **Gave consent** for a purpose, on the channel the list is sent on, in the Consent app ([S69](../s69_consent/README.md)) | *Offers and news* by SMS |

No birth date, gender or other personal attribute can be chosen. **Count** on the segment shows how many customers fit now. **What they buy** shows what they spend on, by item group: the last 365 days, beside this month or the next one as it was last year. The person picks a store or a group of stores, and a person kept to one store by a user permission can pick only that one. The segment moves by a workflow the retailer can change ([the recipe](../../recipes/customer_segments.md#when-the-retailer-changes-the-steps)):

| State | What the app does |
|---|---|
| **Draft** | nothing: write the rule, press **Count** |
| **Active** | every hour, keeps one *Segment member* per customer who fits: customers join and leave by themselves |
| **Paused** | keeps the members as they are: a list that no longer changes. The exceptions, at the night's work: a customer erased at the till, a store's walk-in customer, a customer whose one order was cancelled whole and, on a segment with a consent condition, a customer without that consent (one who withdrew it, or, when the condition was added or its channel changed while the list was paused, one who never gave it) |

**Back to draft** takes the members away at the next pass, within the hour; then the segment can be deleted. A member carries the customer's name, phone and e-mail, and the mobile and e-mail of the customer's contact, fetched by the retailer's own site, and the day their next points expire, put right each night. One segment ships ready-made, in Draft: **Lapsing regulars** (at least 6 visits in the last year, the last one 60 to 180 days ago). Where the tills began selling only a few months ago, no one may fit it yet: change its figures.

**Industries:** Grocery, Thrift and resale, Electronics and phones, Fashion and footwear

**When to use it:** a marketing or loyalty team wants lists of its own customers (regulars who stopped coming, big spenders at one store, a group's members who gave consent), sized before a campaign and up to date when it is sent, without a marketing platform. A retailer that has a marketing platform builds its segments there instead.

## Start from it

```bash
ivn new acme_segments --from s79
```

## What to change

What a partner usually changes:

- **The conditions:** `seg.py` `filters_of` and the segment's fields in `manifest.json`; a partner adds a condition (an item group bought) as a field the night's work writes on *Customer activity* and a filter on it.
- **The periods:** `seg.py` `WINDOWS` (90 and 365 days) with the activity's fields, and the night's hour (`WORK_HOUR`).
- **The steps:** the workflow in `manifest.json`; a partner adds an approval before **Activate**.
- **The names:** the record types in `manifest.json`; `SEG_PREFIX` names them for the service, and `SEG_CONSENT_PREFIX` names the retailer's Consent app (`IVENDNEXT CNS`, the App library's, by default).

More: the [recipe](../../recipes/customer_segments.md).

**Who needs a licence:** a Desk user for each person who uses it.

**The customer sets, in this order:**

1. The role **PP SEG Manager** (*Segments manager*) for the people who build lists. Give them no store permission, so they see every customer.
2. For a consent condition only: install the Consent app, and in **Role Permissions Manager** give the app's role **PP SEG Integration** (*Customer segments service*) **Read** on **Consent** and on **Consent purpose**. The app's own user keeps the one role its install gave it, so the grant goes on the role. Without it, a segment that names a purpose keeps its members as they were, a paused one too, and its *Note* says why.
3. Open **Lapsing regulars**, change its figures, **Save**, press **Count**, then **Actions** → **Activate**. Make your own segments the same way.
4. *Points about to expire* needs an expiry on the loyalty program (**Point Expiry Setup**): without one, points never expire and nobody fits.

The first pass works out every named customer's activity at once; after that the night's work runs from 02:00 on the site's clock. *Customer segments settings* says when it last ran and how many rows it had no time for (the next pass writes them).

What the app's role may do, and no more:

- on the record types the app adds, read, write and create its records and delete its activity rows, members and *What they buy* answers (`permissions` in `manifest.json`);
- from `role_rights`, read POS Invoice (the till's sales and returns, added up by customer, each order changed or cancelled, and the days of the sales of a customer whose last visit was an order cancelled whole), POS Profile (each till's store and its own customer), Warehouse (the store's *Cash Customer*, one field asked for by name; for *What they buy*, the stores' names and their places in the store tree), Customer (the group, the disabled tick and when it changed) and System Settings (the site's time zone);
- from `role_rights`, read the loyalty records: Loyalty Journal (each member's points by expiry day), Loyalty Level (the levels' names and where they begin) and Loyalty Setup (the days of grace). *PP SEG Manager* may pick a level (*Select* on Loyalty Level);
- read the Consent app's purposes and consents, once the retailer gives the role Read on them (setup step 2).

It reads customers by their ID (on a site that names customers by their name, the ID is the name). It never asks for a phone or an e-mail; when it writes a member, the site's answer brings back the whole record, the phone and e-mail the site filled in too, and the service drops it. For *What they buy* it adds up their sales' lines by item group, and never reads an item or a line by itself. It keeps nothing of a member's points or purchases after the pass or the press, and it changes no sale, no customer, no price and no customer group. *PP SEG Manager* writes segments, and reads and exports the activity, the members and the answers, which only the app writes.

## Run it

```bash
ivn check
ivn try
```

The tests: `python3 -m unittest discover -s samples/s79_customer_segments/tests -p 'test_*.py'` (laptop tests, against a stand-in site) and `python3 samples/s79_customer_segments/tests/canaries.py` (each check that can fail, removed one at a time).

## Try it

- Install the app on a site whose tills have sold to named customers: within the hour the first pass works out every customer's *Customer activity* (visits, spend, home store). After that a new sale shows after the night's work, from 02:00 on the site's clock.
- Make a segment with **By last visit**, at least 0 and at most 30 days ago, save it and press **Count**: the customers seen in the last 30 days are counted.
- **Actions** → **Activate** (a new segment shows **Count** and **Actions** once saved): within the hour **Segment member** under the segment's **Members** lists them. Where the till kept no phone, the number is in the list's **Mobile** column, and the e-mail in **Contact e-mail**.
- Once **Still to come** reads 0, **Actions** → **Pause**, then change its figures: the list stays as it was. **Resume**: it follows the new figures.
- On a paused segment with a consent condition, set one member's consent to *Withdrawn* in Consent: after the night's work that member is gone and every other is still there.
- On the members' list, tick any member, **Actions** → **Export**, **Export Type** *Filtered Records*, **Select All** fields (only *ID* is ticked at first).

- Make a segment with **By points about to expire**, 30 days, and press **Count**. **Next points expire on** on each member, and in the export, says the day.
- Press **What they buy** on any segment, pick a store or a group of stores: the answer opens, with a line for each item group. Its total for 365 days is the net spend of the segment's customers on *Customer activity* as of last night, with today's sales. Goods bought before the 365 days and brought back in them come off here too.

## What it does not do

- It sends nothing: a sender (a marketing platform, a partner's app) reads *Segment member* with its own key and asks Consent before each send.
- It never writes a customer group or a price: an offer for a segment is a partner's version.
- Only customers who bought at a till fit a segment, and loyalty members where a condition under *Loyalty* is ticked: a customer imported or buying only on a web store, who is no member, is in no segment.
- Levels and points are last night's: a member who spends their points today leaves the list tonight.
- *What they buy* counts till sales only, as visits and spend do: no invoice made in Desk and no web store. An order counts on the day it was made or last changed, at its last value, and not again when it is handed over. A return comes off on its own day.
- *What they buy* on a list of many thousands can take longer than a press: it reads *Working* and the hourly pass finishes it. A press that runs out of time leaves an answer worked out the same day as it was.
- A loyalty level that *Customer activity* names cannot be deleted until its members have moved to another one. Take care with a rename: a loyalty plan that names the level gives nothing to members whose own record still has the old name.
- Sales made in iVendNext Desk or on a web store are not read: only the till's (*Sale* and *Order* modes).
- An order cancelled in part is still a visit, at what is left of it. A sale brought back stays a visit, and its value comes off the spend.
- A retailer who names a real customer as a store's *Cash Customer* takes that customer off every list.
- A customer who withdraws consent leaves an Active list within the hour and a paused one at the night's work: a list exported before that still names them, so export it again on the day it is sent.
- Count is the number before consent: once a segment is Active, its members are only those who gave it.
- A customer changed during the day keeps their old figures on the activity until the night's work; a member's phone follows the customer within a day.
- To erase a customer, use the till's *Erase personal data* (version 16 sites): the next night deletes their activity and every membership, a paused segment's too. Each deleted record leaves a copy in **Deleted Document**, the member's phone included: a System Manager deletes those rows, as Consent's guide says.

## A store's walk-in customer

A sale with no customer on it goes to the *Cash Customer* on the store's Warehouse; where a store has none, the till refuses the sale. A till's POS Profile may name a customer too, often the same one, and often another at a new store. The night's work leaves out both. One that was already counted loses its activity and leaves every list that night, a paused one too.

## Make it your own

The app's prefix is a setting (`SEG_PREFIX`); `tools/manifest/rename.py` makes your copy in one step. The activity and the members are worked out from the sales again, so a copy moves only its segments: copy them with `tools/deploy/copy_records.py`.

## Versions

### 0.4.3

- **What the tool is for.** *Planning* says in one sentence what each tool is for, and a sentence and the line beside it are also there in Spanish, French and Arabic (from release 27.1.0; a release before it takes the package and shows neither). *Customer segment* had its form's longer text there, cut off after three lines; the form keeps it. The manifest alone.

### 0.4.1

**Manifest 0.4.2** (27 December; the service stays at 0.4.1):

- *Customer segment* is on Desk's *Planning* page (from release 27.1.0), and *Customer segments settings* stands under its *Set-up*. A site on release 26.12.0 has no such page: the install's window there lists `'planning_screens' is not a kind this product installs`, and nobody has anything to do. An update that opens no window shows nothing. The manifest only: the service, the rights and every step are as they were.

**0.4.1:**

- Loyalty records are read on release 26.12.0 too, which answered HTTP 500. In a copy of 0.4.0, take `service/app.py`.
- An updated site shows *Loyalty* in its place on the form, not last (`field_order`).

### 0.4.0

- **Three loyalty conditions:** *Loyalty member*, *Level is one of* and *Points expire in the next (days)*. The night's work reads each member's level and points and writes them on *Customer activity*, with the last day the till takes the next points to expire, the program's days of grace included; the day is on each *Segment member* too, for the letter. A member who never bought at a till has an activity too, and fits only where a loyalty condition is ticked: no list made before changes.
- **What they buy:** a second button on a segment. It adds up what the segment's customers bought by item group, for the last 365 days and for this month or the next one last year, at the stores picked. A Draft answers for the customers who fit now. The answer is a record that carries its store, so the site's own user permissions decide who reads it.
- **New rights:** the app's role reads Loyalty Journal, Loyalty Level and Loyalty Setup, and *Segments manager* may pick a level. The retailer agrees to them once, at the update. **What they buy** has a service of its own, so **Count** keeps its consent.
- The workflow did not change, so an update keeps the steps the retailer added. In a copy, take `seg.py`, `service/app.py` and the manifest's new record types, rights, service and button; a service for one retailer also takes `IVN_BUYS_SECRET`.

### 0.3.0

- **A store's own walk-in customer is on no list.** Up to 0.2.0 only the customer named on a till's POS Profile was left out, and the till rings a sale with no customer on it on the *Cash Customer* of the store's Warehouse. The first night after the update takes that customer's activity and memberships away.
- **An order cancelled whole at the till is no visit.** It counted as a visit of 0.00 and as the customer's last visit. The order and its cancel are now both left out, and the last visit is the one before; a customer with nothing else has no activity and leaves every list, a paused one too. A list by last visit can gain a customer that night: the cancelled order had made them look recent. This reaches a site not yet updated too, at the first night after the new service.
- **The app's role reads Warehouse.** That is a new right, so the retailer agrees to it once, at the update. On a site not updated, the tills' own customers alone are left out, as before.
- The workflow did not change, so an update keeps the steps the retailer added. In a copy, take `seg.py` and `service/app.py` again and add the right to your manifest.

### 0.2.0

- An order changed at the till is one visit, at its last value. The till books a change as a new order and both stay submitted, so 0.1.0 counted each: one order of 100.00 changed to 130.00 was two visits and 230.00 of net spend. The first night after the new service puts the figures right, on a site still on 0.1.0 too, and an Active segment's members follow.
- A paused segment with a consent condition drops, at the night's work, a customer whose consent is not given for the purpose and channel it names. 0.1.0 never read a paused segment's consent again. Its other conditions still move nothing, and an erased customer leaves every list, as before. Where Consent cannot be read, the list stays as it was: the segment's *Note* says why, or, when the site was only slow, the next pass asks again.
- The members' list shows **Mobile** and **Contact e-mail**, the contact's, where the till kept none; it leaves out the customer's ID (the name is the first column). Desk's side menu is headed *Customer segments*, not the app's code.
- The workflow did not change, so an update keeps the steps the retailer added. No new right. In a copy, take `seg.py` and `service/app.py` again.

### 0.1.0

- First version in the kit: one *Customer activity* per named customer, worked out each night from the till's sales; *Customer segment* rules from a closed list of conditions, sized by **Count**; *Draft*, *Active* and *Paused* in a workflow; an Active segment's members kept every hour; a consent condition names its channel.
