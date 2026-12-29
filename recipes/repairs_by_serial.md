# Repairs kept by serial number

A store repairs and services the units it sells, and each unit has a serial number (or an IMEI). This recipe gives the retailer a **repair** record in iVendNext Desk, kept against the unit's serial. The repair records the fault, the condition at intake, the tests and their results, the work and the parts fitted, from the counter to the hand-over, and where a unit went that you sent on to its maker or a repair centre. It prints a slip for the customer. Every repair shows under its serial number, so the unit's **service history** is one list. The recipe also shows how a store runs a **recall by serial** with what iVendNext already has, with no app. It is for an iVendNext Partner, or the CitiXsys Consulting Team, who wants to move a store's repair records from paper to iVendNext, with no code inside the retailer's iVendNext.

**Reference implementation:** `samples/s58_repairs_by_serial/`.

**When to use it.** The store takes units in for repair or service, tracks them by serial number, and keeps no record of what was done to each, or keeps it on paper. The serial numbers, their warranty dates, the stock and the sales are already the engine's: the parts leave stock with a Stock Entry of type **Material Issue**, and the till charges the repair as a service item.

**The four rules, here.** No code runs inside the retailer's iVendNext. The app calls no outside address: it is a manifest of records, a workflow, a lock, a print format, a report, a bell in Desk and one field on Stock Entry. It reads and writes no money and no stock. Its only message to a customer is a Notification that the retailer sets up, which sends through the retailer's SMS or mail settings.

**Who needs a licence** for *Repairs*: the app itself needs none. Its people: a Desk user for each person who uses it. Customers: none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## What the store sees

1. **At the repair counter.** Store staff open **Repair** in Desk and press **+ Add**. They choose the **Serial number**: its **Item**, **Item name** and **Warranty until** show, read only. They choose the **Customer** (blank for a unit from the store's stock): its **Customer name** and **Customer's phone** show, read only (a customer made in Desk, with a Mobile No and no Phone Number, shows **Customer's mobile** instead). **Kind of job** (*Repair*, *Service*, *Test only*, *Recall work*), **Taken in at** (the store), **Received on** (today), **Ready by** (the date promised), the **Fault reported** and the unit's **Condition and accessories**. Saved, it is numbered `RPR-00001` and is **Received**; its slip prints for the customer, with a tag for the unit.
2. **The work.** **Start work**: **In repair**. A row per **Test** (its **Result** and a reading), the **Work done**, the **Technician** and a row per **Part fitted** (the part's item, what it is, the part's serial number, how many). The Material Issue that takes the parts out of stock names the repair in its **Repair** field.
3. **A unit sent on.** The counter fills **Sent to** (the maker or repair centre) and **Due back** (today or later), saves, and chooses **Send away** from **Actions**, from *Received* or *In repair*: **At the repair centre**. **Back from repair centre** brings it to **In repair**, where the work is written down as for any repair. If the unit is still away the day after **Due back**, the person who took it in gets one bell in Desk.
4. **Ready.** **Ready**: **Ready to collect**; the slip now shows the work, the tests and the parts. **Back to work** if the customer is not happy.
5. **The hand-over.** **Hand over**: **Collected**. From now on the repair's unit, customer, fault, condition, tests, work, parts, dates and trip to a repair centre cannot change.
6. **A repair that will not go ahead.** **Cancel**: store staff cancel while the repair is in the **Received** step, and a store manager cancels once it reaches the **In repair** step. A canceled repair keeps its number; the store never deletes one.
7. **The history and the queue.** The serial number's form lists its **Repairs**. The report **Open repairs** lists the repairs not yet collected, by the date promised, with where a unit was sent and when it is due back.

![A repair: the serial with its item and warranty date, the customer, the store, the dates and the fault; this one is at the repair centre](../samples/s58_repairs_by_serial/screenshots/02_repair.png)

![Where the unit was sent, when, the day it is due back and their reference](../samples/s58_repairs_by_serial/screenshots/05_sent_away.png)

![The repair slip under the store's letter head, with the unit tag](../samples/s58_repairs_by_serial/screenshots/03_slip.png)

![A serial number listing its repairs](../samples/s58_repairs_by_serial/screenshots/04_serial_history.png)

## Repairs

The record type `PP RPR Repair`, numbered `format:RPR-{#####}`, tracked (its history shows who changed it and when), its title the serial number:

| Field | What |
|---|---|
| `serial_no` | **Serial number**, a Link to Serial No; required |
| `item_code`, `item_name`, `warranty_until` | read only, `fetch_from` the serial's `item_code`, `item_name` and `warranty_expiry_date` |
| `kind` | **Kind of job**: Repair (the default), Service, Test only, Recall work |
| `customer` | the customer whose unit it is; optional |
| `customer_name`, `customer_phone`, `customer_mobile` | read only, `fetch_from` the customer's `customer_name`, `custom_phone_no` (the *Phone Number* the till's new-customer sheet and customer edit write) and `mobile_no` (the *Mobile No* of a customer made in Desk, which has no Phone Number; Desk hides an empty read-only field) |
| `store` | **Taken in at**, a Warehouse; required |
| `store_name` | **Store name**, read only: the store's name, filled when the repair is saved; the slip prints it |
| `received_on`, `ready_by` | **Received on** (today by default; required) and **Ready by** |
| `fault`, `condition` | **Fault reported** (required) and **Condition and accessories**, text |
| `tests` | child table `PP RPR Test`: `test`, `result` (blank, Passed, Failed, Not run), `reading` |
| `work_done`, `technician` | text |
| `parts` | child table `PP RPR Part`: `item` (a Link to Item), `part` (what it is), `part_serial` (the part's serial, typed), `quantity` (a whole number, 1 by default) |
| `sent_to`, `due_back`, `sent_on`, `their_reference` | **Sent to** (text: *Sales User* cannot open a supplier, and a repair centre is often not one), **Due back**, **Sent on** and **Their reference**; none required |
| `finished_as` | hidden, `no_copy`: the workflow writes *Collected* or *Cancelled* here ([why](#when-the-retailer-changes-the-steps)) |
| `sale` | **Paid by sale**, a Link to POS Invoice |
| `collected_by`, `notes` | text; the notes are never printed |

**Sales User** and **Sales Manager** read, write, create and print repairs; only **System Manager** deletes one; **Stock User** has *Read*, so the Stock Entry's **Repair** field can find one, and *Report*, so *Open repairs* opens: with *Read* alone Desk shows that person the plain list and says nothing. A repair shows under the Serial No, the Customer and the POS Invoice it names (manifest `links`).

**Reading the serial.** Sales User has no right on Serial No. So the retailer gives Sales User (and Sales Manager) **Read** on Serial No in the Role Permissions Manager (a new rule comes with *Read* ticked). *Select* alone is not enough. The search finds the serial, but when a person picks it, the form fetches the item and warranty date with that person's rights and says *You need Read permission to fetch values*. (The save fills them either way, with no right needed.) *Read* also lets the counter open the serial's form, with its repairs.

## The workflow and the lock

| State | Who edits |
|---|---|
| Received | Sales User |
| In repair | Sales User |
| At the repair centre | Sales User |
| Ready to collect | Sales User |
| Collected | Sales User |
| Cancelled | System Manager |

The actions: **Start work** (Received to In repair), **Ready** (In repair to Ready to collect), **Back to work** (Ready to collect to In repair), **Hand over** (Ready to collect to Collected), **Send away** (Received or In repair to At the repair centre, `condition` `doc.sent_to and doc.due_back and '%s' % doc.due_back >= ('%s' % doc.modified)[:10]`), **Back from repair centre** (At the repair centre to In repair), each by Sales User; **Cancel** (Received to Cancelled, Sales User; In repair to Cancelled, Sales Manager). Nothing leaves *Collected* or *Cancelled*.

A **save rule** of kind `locked_in_state` (`save_rules`) locks the closed repair. Once the repair was saved **Collected** or **Cancelled**, it refuses any change to `serial_no`, `kind`, `customer`, `store`, `received_on`, `ready_by`, `fault`, `condition`, the `tests` rows, `work_done`, `technician`, the `parts` rows and the four fields of a trip to a repair centre. (The save that moves the repair there may still change them.) It refuses at every save, from Desk's form, an import or the record API, with the message *"This repair is closed: its unit, customer, fault, tests, work and parts stay as they were. Take a new repair for the serial instead."* (A workflow's *who edits* and a read-only field are only the browser's rules; the lock is the save's.) The rule does not lock the fetched copies. iVendNext fetches each one again at each save, so a lock on one would refuse every later save after its source changes; a copy taken once can be locked: [the donation's lock](donation_intake.md#the-workflow-and-the-lock). The rule does not lock `sale` either. If someone later cancels the till sale, iVendNext refuses the link at every save, and nobody could clear a locked link.

## The unit that is late back

A notification on the repair, event *Days After*, `date_changed` `due_back`, `days_in_advance` 1, channel *System Notification*, to the document's `owner`: the person who took the unit in. Say what to do in the **subject**: the list under the bell shows no more than that. The site sends it once, in its daily pass on the day after **Due back**. A bell, not a mail: a site with no outgoing mail account would send nothing and say nothing. When the counter changes **Due back**, it rings again the day after the new date.

Its condition is the step alone: `doc.workflow_state == "PP RPR At the repair centre"`. A condition that says *not back* would also ring at a step the retailer adds once the unit is here (*Quality checked*, *Customer called*). A retailer who adds a step while the unit is away puts that step into the condition too.

Give the four fields `no_copy`, so that a duplicate of a repair starts without the old trip. A unit that goes away twice still has the first trip's day. So *Send away* asks for a day that is not over (on or after the day the repair was last saved), or the bell for the second trip would never ring. Compare dates in a step's condition as text, as this one does: the site also asks it during the record's own save, where a date-and-time is still text, and an error there stops the save.

## When the retailer changes the steps

The steps are the retailer's to change ([your app must still work after the change](approvals.md#your-app-must-still-work-after-the-change)). The administrator does it in the workflow's own form, not in the Workflow Builder.

- **A check before *Ready to collect*** (*Quality checked*): a state, *Approve* to it from *In repair* with the condition `doc.work_done`, *Reject* back to *In repair*, and the **State** of the *Ready* row changed to it. A repair waiting there is on *Open repairs* and not locked.
- **A step between *Ready to collect* and *Collected*** (*Customer called*): the slip keeps its work there. At a state it does not know, the slip prints the work and still says *Please bring this slip when you collect*.
- **A state after *Collected* or *Cancelled*** (*Filed*): the repair stays finished. Give the state **Update Field** *finished_as* and the **Update Value** of the state before it, so that a repair closed before 0.2.0 is marked as it moves on. For a state after each of the two, add two states. The form's fields close by the mark (`read_only_depends_on`), for everyone. The lock names states, so add the new one to it: open the rule in **Retail Save Rule** and write the state's whole name on a new line under its states. Until then an import or the API can still change the repair.
- **A way back** from *Collected*: to *Received*, *In repair* or *Ready to collect*, each of which clears the mark. The repair is open again.

**An update from 0.1 changes the workflow.** Before it, bring each repair past *Collected* or *Cancelled* back to that state (add a row under **Transitions**, from your state to it, and take that step), and send each one that waits at an added step back to *In repair*: a repair past *Collected* has no mark, and would come back on *Open repairs*. Then update:

- **Release 26.12.0** writes the workflow and the lock rule as the app ships them. Add your own states and steps again, and to the lock rule your state's name and any field you had added. If you ever changed who may use *Repair* in **Role Permissions Manager** (a role of your own, for example), this release keeps your rights as they were: tick **Report** for **Stock User** there, or *Open repairs* stays shut for them.
- **Release 27.1.0** keeps your workflow. Set **Update Field** *finished_as* on *Received*, *In repair* and *Ready to collect* with no value, on *Collected* with the value *Collected*, and on *Cancelled* with the value *Cancelled*; on your own state after either, as above. The update writes the lock rule here too, so add your state's name to it again. For repair centres, add the state *PP RPR At the repair centre* (**Update Field** *finished_as*, no value; **Only Allow Edit For** Sales User) and its three steps, with their condition, from [the actions above](#the-workflow-and-the-lock). (An update that keeps the workflow makes neither the state nor the two actions. Type each whole name in its box and choose **Create a new**; Desk then shows the short name.)

## The slip

The print format *PP RPR Repair slip* (Jinja) reads only the repair's fields and its rows, under the store's default **Letter Head**. A Jinja print must place the letter head itself, with `{% if letter_head and not no_letterhead %}<div class="letter-head">{{ letter_head }}</div>{% endif %}` at its top. Only Desk's standard layout adds it automatically.

The slip prints the kind and number (*Repair · RPR-00001*), the item, the serial and its warranty date, the customer, the store, the day and the date promised, the fault and the condition. It reads the repair's step (`workflow_state`), never a tick box. The API can set a read-only box, and Desk's Duplicate copies one, but neither changes the step (the workflow's field is `no_copy`).

- While the repair is not yet ready, at the repair centre included, the slip says *Please bring this slip when you collect*. It never says that the unit was sent on.
- Once it is **Ready to collect** or **Collected**, or moved on from *Collected*, the slip prints the work done, a row for each test that has a name, and a row for each part with an item or a description, with the part's serial. It skips a blank row.
- A canceled repair prints *Cancelled: this repair was not done.* at the top.
- At the foot, the slip prints a **unit tag**: the repair's number in large type, the serial and the customer. Staff cut it off and keep it with the unit.

The print tests the step, then the mark. It tests the step's end (`state.endswith(" Collected")`), so a renamed prefix still matches. A property setter makes the slip the repair's default print format (`default_print_format`), so *Print* opens the slip without each counter user choosing it.

## Steps

1. **Add the record types above** to your manifest (`doctypes`, the two tables with `"istable": 1`), with no money field: the till charges the repair. Never make a table `reqd`: Desk drops a row whose list fields are all blank, so *no tests yet* is a repair with no rows.
2. **Add the workflow** (`workflows`), its states and actions under your prefix, with one `update_field`, `finished_as`, on every state: the ending's name on your two last states, and no value on the others, so a step back clears it.
3. **Add the lock** (`save_rules`, kind `locked_in_state`, mode `refuse`), naming the closed states and every field the slip prints except the fetched copies. A lock needs an active workflow on its record type. It judges the state the record was saved in, so never lock a field the move into a closed state writes.
4. **Tell the customer the unit is ready.** The retailer sets up a Notification for this. A manifest's notification is mail or the in-app bell only, so the retailer adds the SMS. In Desk, open **Notification** and press **+ Add**:
   - Document Type *Repair*;
   - Send Alert On **Value Change**, Value Changed **Workflow State**;
   - Condition `doc.workflow_state == "PP RPR Ready to collect" and (doc.customer_phone or doc.customer_mobile)` (your prefix in the state's name);
   - the channel **SMS**, with two recipients: the document field **Customer's phone**, and the document field **Customer's mobile** with the recipient condition `not doc.customer_phone`. So a customer who has both numbers gets one text.

   For a unit you send on, two more, made the same way with these conditions:
   - when it is sent: `doc.workflow_state == "PP RPR At the repair centre" and (doc.customer_phone or doc.customer_mobile)`;
   - when it is back: `doc.workflow_state == "PP RPR In repair" and doc.get_doc_before_save().workflow_state == "PP RPR At the repair centre" and (doc.customer_phone or doc.customer_mobile)` (without its middle part it would also go out at *Start work* and *Back to work*).

   A refused send never fails the repair's save: it goes to the Error Log.
5. **Add the field on Stock Entry** (`custom_fields`): a Link to your repair, named with your reserved field prefix, `allow_on_submit` 1, `depends_on` the purpose *Material Issue*, never `reqd`. A Material Issue needs a **Stock Entry Type** of that purpose: a site set up without the setup wizard's records has none, and the retailer adds *Material Issue* once. Then the report (`reports`, Report Builder, filtered `workflow_state not in` your *Collected* and *Cancelled* and `finished_as` *is* *not set*, ordered by `ready_by asc`), and the Connections (`links`, the repair under Serial No, Customer and POS Invoice).
6. **Check it before it reaches a retailer:** `python3 tools/check/check.py samples/s58_repairs_by_serial`.
7. **Plain names in Desk:** the manifest's `translations` block, language `en`, gives each record type, workflow state and action, and report a plain name (*Repair*), so Desk never shows the app's code. Your prefix stays the record types' real names.

## What the retailer does

1. **Install the app.** Everything is on from the moment of install. It adds the repair, its workflow and lock, the slip, the report, the bell, the Stock Entry field and the Connections. No setting, no role, no outside address.
2. **Give *Read* on Serial No** to Sales User and Sales Manager, so the repair counter finds a serial and the form shows its item and warranty date.
3. **Give Sales User** to the people at the repair counter; a Sales Manager cancels a repair in work. Whoever takes parts out of stock needs Stock User. Add the Stock Entry Type *Material Issue* if the site has none.
4. **Fill the Letter Head** with the store's details, and **add the Notification** if the store tells customers by SMS (step 4 above).

## Recall by serial, with what iVendNext already has

A maker recalls a model, or the units between two serial numbers. The store needs three things, and the engine has each:

1. **Who bought them.** Desk › *Stock* › **Serial No Ledger**: the recalled **Item** (its one required filter), and the **Serial No** of one recalled unit. Each row is one movement of the unit. A movement out by a sale (voucher type *Sales Invoice*) names its **Party**, the customer who bought it. Look each unit up by its serial. If you list by the item alone, a sale line that carried several units names its voucher and buyer on the first unit's row only, and the rows beneath it name neither. (The till rings one serial per line, but an order line handed over later, a Desk sale or a delivery may carry several.) A till sale appears once iVendNext books its day's sales to stock: at once on some sites, at the day's close on others. A walk-in sale names the store's walk-in customer, so there is no one to contact. For a customer that the till created, the phone number is on the customer's record. **Stock User** opens the report: it is a report on the stock ledger, so *Sales User* alone cannot open it. It shows customers' names, so give it only to whoever runs the recall. For many serials, export the item's rows (**Menu › Export**), carry each sale's voucher and buyer down to the rows beneath it, and match the list.
2. **Stop the rest being sold.** Move the recalled units still in stock to a store no till sells from (a quarantine warehouse that is on no POS Profile) with a **Stock Entry** of type **Material Transfer** naming their serial numbers. A serial sells only from the till's store, so the till then refuses them. An offline till learns of the move only when it next syncs. iVendNext refuses a recalled unit that it sold in the meantime. That sale waits on the till until a manager settles it, so its buyer is in no report until then.
3. **The units brought back.** Take each in as a repair of kind **Recall work**; filter the repair list by **Kind of job** to see which have come back. Each serial's **Repairs** list shows the repairs for that unit.

This is configuration, not an app: nothing to install for it. A recall by lot (a batch of food or medicine) is the sample S40's work.

## Limits

- **Desk only.** Store staff write the repair in Desk, at the repair counter. A till key that takes the repair in at the till is a version you can build.
- **No charge, quote or deposit.** The app has none: the till charges the repair. A quote that the customer approves first is a version you can build.
- **Some fields stay editable.** *Collected by*, *Paid by sale* and the notes stay editable after the hand-over, and the slip prints none of them. (A canceled repair is read only in Desk for store staff.) The values read from the serial and the customer follow those records: a slip reprinted after the customer is renamed prints the new name. The serial and the customer on the repair cannot change.
- **Duplicate copies the Repair.** When someone duplicates a Material Issue, the copy keeps its Repair: clear it on the copy.
- **One direction only.** The stock entry names the repair, but the repair does not list its stock entries. Filter the Stock Entry list by **Repair**.
- **A part's serial is typed.** Staff type it; they do not choose it. Name a part tracked by serial in stock on the Material Issue as well.
- **Before removing the app,** delete the retailer's Notifications on the repair.
- **The customer's details are personal data** that the retailer keeps under their policy. Uninstalling removes the repairs and the Stock Entry field; the install's export keeps a copy.
