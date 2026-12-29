# Store checklists on a phone

A chain's stores run the same checks every day: pre-opening, section readiness, close-down, promotion readiness, the night hand-over. This recipe builds them as checklists on a page that opens under **Apps** on iVendNext Handheld, as the person signed in there, and in iVendNext Desk on any phone or PC. Staff answer each item with one tap and add photos. A supervisor signs off the checklist. Every item out of order becomes a finding, with an owner and a due date. **Reference implementation:** `samples/s66_store_tasks/`.

**Doors it uses:**
- two Desk pages and one Handheld page (the partner page extension point, placed *Desk page* and *Handheld page*, sent the signed-in user; the Handheld page also the store chosen there);
- a hosted service with a schedule;
- the record API;
- a manifest with three record types that the app adds, and the tables inside them, a field on Warehouse, one notification, two reports and default records.

It changes no iVendNext Handheld screen: *Checklists* is the app's own page, framed under **Apps**.

**Who uses it:** the store's colleagues answer on the Handheld, and its Desk users (supervisors, section heads, managers) in Desk, every day, in every store; a supervisor certifies; the store's manager fixes what was found; head office keeps the templates and reads the scores.

**Who needs a licence** for *Store checklists*: the app itself needs none. Its people: a Desk user for store colleagues; from release 27.1.0 their handheld works too, no seat of their own. A Limited user cannot open it. A Desk user for supervisors and managers. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record types, the role *Checklist supervisor*, a separate user for the app, the two Desk pages, *Checklists* and *Certify checklists*, and *Checklists* on the Handheld, and hands the service their secrets.
2. **Give *Checklist supervisor*** (`PP TSK Supervisor`) to the people who certify and the store managers who fix findings. Anyone who answers needs a Desk login, or from release 27.1.0 a Handheld login, and nothing more (*Checklists* is for every Handheld user and every Desk user). To keep it from someone, name roles under *Who may open the page*. Each handheld signed in uses one handheld licence.
3. **On each store's warehouse**, set *Checklist findings go to*: the person who fixes that store's findings, usually its manager. If the warehouse shows *Page warehouse not found*, the person lacks the role that may change warehouses on that site, often *Item Manager*: *System Manager* alone does not open one.
4. **Write the templates** (below), tick *Opens every day*, and name the stores.
5. **On each handheld**, nothing (iVendNext release 27.1.0 or later): **Apps** on the Handheld's home lists *Checklists*, and a tap opens it at the store the person chose there. In Desk, a person types *Checklists* in the search from release 27.1.0; on 26.12.0 they type *Partner page*, open it, then *Checklists* (a store colleague's Desk has no other link to it), and *Answer this checklist* on a run opens the page at that run.
6. **Supervisors search Desk for *Checklist run*:** the side menu beside it, headed *Store checklists*, lists the templates, runs, findings and reports.

![Checklists in iVendNext Desk on a phone: the store opened by itself and today's checklist, 3 of 7 done with 1 not in order](../samples/s66_store_tasks/screenshots/01_checklists.png)

*Checklists, framed by Desk on a phone-sized screen.*

### Templates

A template (*Checklist template*) is a checklist: its questions in order. Each question has:

- **Answer:** one of four kinds:
  - *Yes or no*: write the question so that *Yes* is in order, and *No* is a finding;
  - *Number*: with *Lowest in order* and *Highest in order*, and a unit such as °C. A figure outside the range is a finding;
  - *Photo*: a photo is the answer;
  - *Text*.
- **Required:** on by default. A supervisor cannot certify a run while a required item has no answer.
- **Finding goes to** and **Days to fix:** who fixes the item when it is out of order, and how many days after the run's day it is due. If *Finding goes to* is blank, the finding goes to the store's *Checklist findings go to*, else to whoever last saved the template. If *Days to fix* is blank, it is 1 day.

**Opens every day** makes one run each day in each of the template's stores, once *Opens at* has passed. (A blank list of stores means every warehouse marked a retail store.) The run is due by *Due by*, the next day when that is earlier than *Opens at* (a night checklist). Both times are in the site's time zone, the same for every store. The service's pass runs every 15 minutes. For a template that does not open every day (a promotion), make a run in Desk: the checklist, the store, the day.

The install ships three examples, opened nowhere until you tick *Opens every day*: *Pre-opening*, *Close-down* and *Promotion readiness*.

### Runs

A run (*Checklist run*) is one store's checklist for one day. The service copies its questions from the template the first time someone opens it, so a later change to the template never changes what was asked. On the page:

- **Pick your store** once (the phone remembers it), then tap the checklist.
- **Answer each item:** *Yes* or *No*; a figure and *Save*; *Take photo*. Any item may carry a photo (*Add photo*). The page shows who answered and whether it is in order.
- **A finding** is raised at once, as described under *Findings*.
- **The score** is the share of the run's items in order: of its required items and the optional ones answered (an optional item left blank counts neither way).
- **Certify** (sample version 0.2.0: the run's own workflow step in Desk, for *Checklist supervisor*): offered only once every required item has an answer; its condition reads the run's rows, `doc.answers and not [a for a in doc.answers if a.required and not a.result]` (a run nobody has opened has no rows yet, and is never certified empty), the same rule *Certify checklists* names in words: *Not yet: 2 required items have no answer: Chiller temperature, Fresh counters stocked and labelled.* That page names the run; open **Checklist run** in Desk, pick it, type a note if you like, save, then **Actions**, **Certify**. The next pass fills *Certified by* and *Certified at* from the step. A step's webhook runs after the step is saved and could not refuse, so the rule is the step's condition, not a service. Open findings do not stop it. A certified run takes no more answers. For a hand-over, the person taking over certifies: that is the acknowledgement.

![A checklist run in Desk with Actions open on Certify, offered once every required item has an answer](../samples/s66_store_tasks/screenshots/03_certify.png)

*A run in Desk with every required item answered: **Actions**, **Certify**. While one is missing, the run has no **Actions**, and *Certify checklists* names what is left.*

### Findings

A finding (*Checklist finding*) has:

- the store, the checklist and its run;
- the question, and the answer with the range it was outside;
- the photo, and who answered and when;
- who fixes it (*Finding goes to*) and by when (*Fix by*);
- a to-do for the owner with that date, which Desk shows on the finding as its assignment.

Answering the item again, in order, does not withdraw the finding. Out of order again, the item opens its to-do again if the owner had closed it, or makes a new finding if the last one is closed. The owner fixes it, writes *What was done*, and uses **Actions**, **Resolve** (a supervisor may **Cancel** it), or closes its to-do: the next pass resolves the finding through the same step, as the app's own role. The next pass closes the to-do. If someone closes the to-do in Desk instead, the next pass resolves the finding, with *Closed from its to-do.* under *What was done* when the owner left it empty. The page then says who closed it: *Resolved by Mia Wanjiru.* When a finding is still open the day after its *Fix by* date, the service e-mails its owner. *Open checklist findings* lists the open ones by their date.

The owner needs *Checklist supervisor* to open a finding in Desk: give the role to the store managers who fix them. (The app does not use iVendNext's *Non Conformance* record: its module is kept out of Desk on a retail site.)

*Checklist runs* lists the runs by day and store with their score; group it by store for a score per store.

![A finding in Desk with Actions open on Resolve and Cancel: its owner, fix-by date, what was done, and what was found](../samples/s66_store_tasks/screenshots/04_finding.png)

*A finding in Desk: **Actions**, **Resolve** when it is fixed, or **Cancel**.*

## When the retailer changes the steps

Both workflows are the retailer's to change. A state of their own, *Area manager checked* for example, is one your service does not know, so S66 keeps to five rules (`service/app.py`):

- **A step the site refuses leaves the record where it is, and the pass goes on** (`moved`: iVendNext answers 417, for a step it does not have and for a state an update took away). A finding whose to-do was closed early waits for the retailer's check; the pass resolves it once the check is done.
- **Only a record still at the first state is put in step** (`into_steps`), never every record that is not where you expect it.
- **A name read from the last save is read only while the record is at your own state** (`sign_certified`): once it was moved on, the last save is somebody else's.
- **What the app closed and finds open again was sent back** (`close_findings`): the to-do opens again, and the finding is not resolved a second time. A to-do the owner closed looks the same before and after, so whoever sends that finding back opens its to-do too.
- **At a step of theirs a checklist takes no answers** (`at_step`), so nobody changes what was checked. The page names the step and says to have it sent back.

To add a check before *Certified*: search Desk for **Workflow** and open the one for *Checklist run*. Under **Document States** add a row, type *Area manager checked* as its **State** and pick **Create a new Workflow State**, with *Checklist supervisor* under **Only Allow Edit For** (the person who still types the note). Under **Transitions**:

1. Add a row from *Open*, **Approve** to *Area manager checked*, for the role that checks (a role of your own also needs *Read* and *Write* on *Checklist run* in **Role Permissions Manager**; or give those people *Checklist supervisor* too), with the **Condition** copied from the *Certify* row: without it a checklist that is not finished can be passed.
2. Add a row back: *Area manager checked*, **Reject**, *Open*, for the same role.
3. On **both** rows that lead to *Certified*, change the **State** from *Open* to *Area manager checked*. One is the app's own; left as it is, it is a way round the check.

For *Checklist finding*, the same with every row that leads to *Resolved* and *Cancelled*, and no condition. Until that check is done the finding is open, so its overdue e-mail still goes to the owner. For a state after *Certified*, *Resolved* or *Cancelled*, give it the same **Only Allow Edit For**, **Update Field** and **Update Value** as the state before it. On the row that leaves *Certified*, put the **Condition** `doc.certified_by`: the step is then offered once the pass has filled *Certified by*, which it does only while the run is at *Certified*. Never rename or delete the app's own states and actions.

## How the page knows who is answering

iVendNext opens a Desk page with a context in the address's fragment (`#ctx=<payload>.<signature>`), signed with that page's secret. Because the page asks for it (`page_send_user: 1`), the context includes the signed-in user. The page sends the context once to its server. The server checks the signature over the payload's bytes before it reads anything, and checks its expiry (fifteen minutes). The server then hands the page a session, signed with the same page's secret and valid for four hours, so a walk around the store never ends the session. Every answer is written under that user's name. Only a session that came from *Certify checklists* may certify: iVendNext opens that page only for the roles it names, so the server needs no read of the user's roles. See [the partner page recipe](partner_page.md).

## Photos

The page makes each photo at most 1,280 pixels on its longer side, as a JPEG. It makes the photo smaller again until it is under the hosting's limit of 1 MB a call. It then sends the photo to the service. The service attaches it to the run as a **private** file over the record API (`/api/resource/File` with its content), and links it on the item. The same photo sent twice is one file.

## Limits

- The page needs a connection. An answer that could not be sent stays on the phone, marked *Not sent yet*, and goes with *Send again*. So does a photo, while the page stays open: the phone's own store is too small for pictures.
- When two people answer one checklist at once, both answers are kept. A write that clashes with another is read and written again, up to four times.
- Kinds of answer are the four above. A choice from a list, a signature or a weighted score is a partner's version.
- It changes no iVendNext Handheld screen; on the Handheld it is a framed page under **Apps**.

## Technical notes

- **The pass** (`pass`, every 15 minutes, `app.json` `schedule`): for each template opened every day whose hour has come, one run per store per day, keyed by a unique field (`run_key`), so two passes at once make one; then the pass closes each open to-do that the app's user made on a finding that is no longer open, and resolves each open finding whose to-do its owner closed.
- **A finding is made once:** before it is made, the service looks for one naming the run and the item (`run`, `row`), and for a to-do on it, so a retry after a lost answer finds both.
- **What it sends outside:** nothing. The service reads and writes the site as the app's user: the templates, runs and answers, the stores, the site's time zone, the findings and to-dos it makes, and the photos it attaches.
