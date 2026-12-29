# Tools rented out and brought back

A store rents out floor sanders, tile saws and ladders, and needs to know which are out, with whom, and which are late. This recipe gives the retailer a list of **rental tools** and a **rental** for each time one goes out, in iVendNext Desk, from the counter to the return, with an agreement to sign and a list of the rentals not yet closed. It is for an iVendNext Partner, or the CitiXsys Consulting Team, who wants to move a store's rental cards from paper to iVendNext, with no code inside the retailer's iVendNext.

**Reference implementation:** `samples/s85_tool_rental/`.

**When to use it.** The store rents out things it owns and expects back. A unit brought in by a customer for work is a repair: [Repairs kept by serial number](repairs_by_serial.md).

**The four rules, here.** No code runs inside the retailer's iVendNext. The app calls no outside address: it is a manifest of two record types, a workflow, three save rules, a report, a bell in Desk and a print format. It reads and writes no money and no stock. It sends nothing to a customer.

**Who needs a licence** for *Tool rental*: the app itself needs none. Its people: a Desk user for each person who uses it. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the store sees

1. **A tool goes out.** The till rings the rental charge and takes the deposit. In Desk, staff add a **Rental** and scan the tool's tag: **What it is**, its **Store** and what to **Ring at the till** fill in. They pick the **Customer**, set **Due back**, and type the condition, what went with it and the deposit. Saved, the rental is **Out**. They print the agreement with the rentals Letter Head and the customer signs.
2. **It comes back.** Staff open the rental from **Tools out**, press **Now** in **Came back**, type the condition and save: **Days late** shows. **Take back** closes the rental: **Returned**. The till rings any extra days or damage and gives the deposit back.
3. **The customer keeps it longer.** Staff change **Due back**, and ring the extra days then.
4. **It never comes back.** A manager chooses **Close as not returned**, and ticks *No longer rented out* on the tool; the till rings the lost-tool item. If it turns up later, the manager chooses **Reopen**, staff fill in **Came back**, save and take it back, and the manager unticks the tool.
5. **It is late.** The day after **Due back**, if **Came back** is still empty, the person who made the rental gets one bell in Desk.

![A rental that is out](../samples/s85_tool_rental/screenshots/01_rental.png)

![A rental that came back one day late: Came back, Days late and the condition can no longer change; the sales and the notes can](../samples/s85_tool_rental/screenshots/03_returned.png)

![The rental agreement under the retailer's letter head, with the retailer's own terms above the signature](../samples/s85_tool_rental/screenshots/04_agreement.png)

## The tools

The record type `PP RNT Tool`, named by its tag code (`autoname` `field:tool_code`), so a scan of the tag finds it: **What it is**, **Store**, the **Rental charge item** the till sells, *No longer rented out* and notes. The tick's field is called `disabled`. Desk's search leaves out a record whose `disabled` is ticked, so there is nothing more to build. An administrator brings in a long list with **Data Import** (`allow_import` 1).

**Why the tools are not stock.** A tool that is out is not in the store. As a serial number in stock it would be missing at the next stock count, and the count would write it off. So the tools are a list of the app's own, and the till sells the rental as an item with *Maintain Stock* off. A retailer whose rental tools are in stock today takes them out first (a **Material Issue**; their accountant says which account takes the cost).

## The rental

The record type `PP RNT Rental`, one for each tool and each time it goes out, so that each comes back on its own. Staff rent several tools to one customer with **Duplicate**, which brings the customer alone (every other field is `no_copy`): they scan the next tool and set the day. So the first tool never goes out twice by a slip, and a duplicate of an old rental brings no past day and no old deposit.

| Field | What |
|---|---|
| `tool` | **Tool**, a Link to the tool; required |
| `what` | read only, `fetch_from` the tool, read again at each save |
| `store`, `charge_item` | read only, `fetch_from` the tool **once** (`fetch_if_empty`): a tool that moves to another store leaves its old rentals where they were. The form fills both again when staff change the tool; a change of tool over the record API alone does not, so send both with it |
| `customer`, `customer_name`, `customer_phone`, `customer_mobile` | the customer, required, and read-only copies of `customer_name`, `custom_phone_no` (what the till writes) and `mobile_no` (a customer made in Desk) |
| `out_at`, `due_back` | **Out** (now by default) and **Due back**, date and time; both required |
| `condition_out`, `id_seen`, `deposit_note` | **Condition, and what went with it**; **ID seen**, a tick: no ID number is kept; **Deposit**, words only |
| `returned_at`, `condition_back` | **Came back** and **Condition when it came back** |
| `pp_rnt_days_late` | **Days late**, worked out: [the save rules](#the-save-rules) |
| `paid_by`, `settled_by` | the till sale that paid for the rental and the one at the end, both optional |
| `notes` | for the store only: never printed |
| `finished_as` | hidden: the workflow writes the ending here ([why](#when-the-retailer-changes-the-steps)) |

**The deposit is words.** The store takes the deposit the way it takes deposits today, and the rental keeps a note of it. If the store rings a deposit as an item and returns it, its accountant sets that item's account and tax first, or it is booked as a sale until it is returned. An app that held or gave back money itself would need a service, and a review of every figure it books.

**The number.** `autoname` is `RNT-.#####`, a count of its own. Written `format:RNT-{#####}`, the rental would share one count with every other record type on the site that is numbered that way, and the numbers would have gaps.

**Rights.** *Retail Cashier* reads tools, and reads, writes, makes and prints rentals. *Retail Manager* also keeps the tools. Nobody below *System Manager* deletes or exports a rental: an export would hand out names and phones. The engine already lets a *Retail Cashier* read what a rental links to: customers, stores, items and till sales. *Retail Manager* alone reads neither stores nor customers, so whoever keeps the tools holds both roles, as the starter *Store Manager* profile does. A cashier who works only at the till has no Desk: tick *Is Desk User* on their user.

## The workflow

| From | Action | To | Who |
|---|---|---|---|
| Out | **Take back** | Returned | Retail Cashier |
| Out | **Close as not returned** | Not returned | Retail Manager |
| Out | **Cancel** | Cancelled | Retail Manager |
| Returned, Not returned, Cancelled | **Reopen** | Out | Retail Manager |

**Reopen** is for two ordinary days: the wrong one of a customer's three rentals was taken back, or a tool turns up weeks after it was closed. It clears the ending, not the return: the manager empties **Came back** and **Condition when it came back**, and saves. The help under **Came back** says so. If the old time stays there, the bell is silent and the real return closes with it.

The counter may change the form in all four states (*Only Allow Edit For* is *Retail Cashier*), so whoever gives the deposit back names that sale on a rental a manager closed. The lock keeps the rest.

## The save rules

They hold on every path: Desk's form, an import and the record API.

1. **Days late** (`derived`, formula `days_between`, from `due_back` to `returned_at`). It counts dates, not hours: 0 on the day it was due, below 0 when it came back early. This rule writes only a field that is *added* to a record type, even your own. So declare the field under `custom_fields`, with `dt` your own record type and a name that starts with your app's field prefix (`pp_rnt_days_late`). Give it `depends_on` `returned_at`, or Desk shows 0 while the tool is out.
2. **The return comes before the close** (`required_when` on `returned_at`, when `finished_as` is *Returned*): *Fill in Came back, save, then press Take back.*
3. **A closed rental is locked** (`locked_in_state`): the tool, the customer, the store, the dates, both conditions, *ID seen* and the deposit. Three kinds of field stay open. The two sales and the notes are filled in after the close. The copies of the customer are read again at each save, so a lock on one would refuse every later save once the customer changes; a copy taken once can be locked: [the donation's lock](donation_intake.md#the-workflow-and-the-lock). And `charge_item` is empty when the tool had none: the next save would fill it, and the lock would refuse that save.

## Tools out and the late notice

*Tools out* is a Report Builder report: `finished_as` *is not set*, ordered by `due_back asc`. Desk puts the state first; then come the rental, the tool, what it is and the day it is due, so a narrow screen still shows them. *Came back* is a column, so a return that somebody typed and never closed can be seen.

The late notice is a notification of event *Days After*, 1, on `due_back`, channel *System Notification*, to the document's `owner`, with the condition `not doc.finished_as and not doc.returned_at`. Nobody phones a customer whose tool is back. Its words name the tool and the day, never the customer. It rings once for each **Due back**; *Tools out* is the list to work from.

## The agreement

A Jinja print format, the rental's default. It places the letter head itself, then the tool, the dates, the customer, the condition, the deposit and *ID seen* (each only when there is something to say), then `{{ footer }}`, the **letter head's footer**, then a line to sign. The retailer writes their rental terms in that footer, so the app ships none. They make a letter head for rentals only and choose it when they print, or the terms would stand on every document.

## When the retailer changes the steps

The steps are the retailer's to change ([your app must still work after the change](approvals.md#your-app-must-still-work-after-the-change)). The administrator does it in the workflow's own form, not in the Workflow Builder. Two examples, both tried on our test bench:

- **A check before *Returned*** (*Workshop check*): a state; *Approve* to it from *Out*, with the condition `doc.returned_at`; *Reject* back to *Out*; and the **State** of the *Take back* row changed to it. A rental waiting there is on *Tools out* and rings no bell.
- **A step after *Returned*** (*Deposit given back*): a state with **Update Field** *finished_as* and **Update Value** *Returned*; a step to it from *Returned*; a *Reopen* row from it back to *Out*. The rental stays finished and its form stays closed. The lock names its states, so add the new one to it: open the rule in **Retail Save Rule** and write the state's whole name on a new line under its states. Until then an import or the API can still change the rental.

The report, the bell, the second rule and the agreement go by `finished_as`, never by a list of states.

## Steps

1. **Add the two record types** (`doctypes`), the tool with `allow_rename` and `allow_import`, and the *Days late* field (`custom_fields`).
2. **Add the workflow** (`workflows`), with `update_field` `finished_as` on every state: the ending's name on the three last ones, no value on *Out*, so a step back clears it.
3. **Add the three rules** (`save_rules`), the report, the notification, the print format and the connections (`links`: the rentals under the tool, the customer and the till sale).
4. **Plain names in Desk:** the `translations` block, language `en`, gives each record type, state, action and report its plain name, and your prefix the app's title, which heads the app's menu.
5. **Check it before it reaches a retailer:** `python3 tools/check/check.py samples/s85_tool_rental`.

## What the retailer does

1. **Make the items** the till rings: one for each rental rate, and one for damage or a lost tool, with *Maintain Stock* unticked.
2. **List the tools.**
3. **Tick *Is Desk User*** for each person at the rental counter.
4. **Make a Letter Head for rentals** with the terms in its footer. If the site has no letter head yet, make the usual one first: Desk makes the first one the default for every document.

## Limits

- **A tool that is already out can be put on a second rental.** Nothing refuses it; the tool's own page lists its rentals.
- **A rental starts when the tool goes out.** A tool promised for a later day is not kept here.
- **Desk only.** Staff write the rental in Desk. A till key that makes it at the till is a version you can build, with a service.
- **The bell counts days.** A tool rented for half a day and not back by noon rings the next day; *Tools out* shows it at once.
- **Each store sees its own** tools and rentals where the retailer has given its staff a user permission on their store. A tool brought back to another store is taken back by the store that rented it out: phone them.
- **When you erase a customer:** close their rentals first. After the erase, open each from the customer's page, add a note and save: the name then reads *Erased* and both phones clear. Two things stay: the customer's ID, which is their name on a site that names customers by name, and the rental's own activity (`track_changes`), which keeps the old values of that save.
- **To sell a tool you no longer rent out,** receive it into stock first, or sell it as an item you do not keep in stock.
- **The customer's details are personal data** that the retailer keeps under their policy. Uninstalling removes the tools and the rentals; the install's export keeps a copy.
