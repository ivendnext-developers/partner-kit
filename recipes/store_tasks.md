# Store tasks and audits: checklists on a phone, a sign-off, findings — the recipe

A chain's stores run the same checks every day: pre-opening, section readiness, close-down, promotion readiness, the night hand-over. This recipe builds them as a page in iVendNext Desk that opens on any phone, the handheld's browser included: one tap an item, photos, a supervisor's certification, and every item out of order raised as a finding with an owner and a due date. **Reference implementation:** `samples/s66_store_tasks/`.

**Doors it uses:** two Desk pages (the partner page extension point, placed *Desk page*, sent the signed-in user), a hosted service with a schedule, the record API, and a manifest with three record types of its own and the tables inside them, a field on Warehouse, one notification, two reports and default records. It adds no screen to iVendNext Handheld, which has no extension point.

**Who meets it:** the store's Desk users answer (supervisors, section heads, managers), every day, in every store; a supervisor certifies; the store's manager fixes what was found; head office keeps the templates and reads the scores.

## Steps

1. **Install the app** (`ivn try`, or from the App library). The install makes the record types, the role *PP TSK Supervisor*, the app's own user and the two Desk pages, *Checklists* and *Certify checklists*, and hands the service their secrets.
2. **Give *PP TSK Supervisor*** to the people who certify and the store managers who fix findings. Anyone who answers needs a Desk login and nothing more (*Checklists* is for every Desk user). A user with a till login only cannot open a Desk page.
3. **On each store's warehouse**, set *Checklist findings go to*: the person who fixes that store's findings, usually its manager.
4. **Write the templates** (below), tick *Opens every day*, and name the stores.
5. **On each handheld**, open *Partner pages* (`/app/partner-page`), tap *Checklists*, and add it to the home screen.

![Checklists in iVendNext Desk on a phone: the store opened by itself and today's checklist](../samples/s66_store_tasks/screenshots/01_checklists.png)

*Checklists, framed by Desk on a phone-sized screen.*

### Templates

A template (*PP TSK Template*) is a checklist: its questions in order. Each question has:

- **Answer:** *Yes or no* (write the question so that *Yes* is in order: *No* is a finding), *Number* (with *Lowest in order* and *Highest in order*, and a unit such as °C: a figure outside is a finding), *Photo* (a photo is the answer) or *Text*.
- **Required:** on by default. A run cannot be certified while a required item has no answer.
- **Finding goes to** and **Days to fix:** who fixes it when it is out of order, and the due date's distance from the run's day (blank: the store's *Checklist findings go to*, else whoever last saved the template; and 1 day).

**Opens every day** makes one run a day in each of the template's stores (blank: every warehouse marked a retail store) once *Opens at* has passed, due by *Due by*, both in the site's time zone, the same for every store. The service's pass runs every 15 minutes. A template that does not open every day (a promotion) is run by making a run in Desk: the checklist, the store, the day.

The install ships three examples, opened nowhere until you tick *Opens every day*: *Pre-opening*, *Close-down* and *Promotion readiness*.

### Runs

A run (*PP TSK Run*) is one store's checklist for one day. Its questions are copied from the template the first time it is opened, so a later change to the template never changes what was asked. On the page:

- **Pick your store** once (the phone remembers it), then tap the checklist.
- **Answer each item:** *Yes* or *No*; a figure and *Save*; *Take photo*. Any item may carry a photo (*Add photo*). The page shows who answered and whether it is in order.
- **A finding** is raised at once, as described under *Findings*.
- **The score** is the share of the run's items in order: of its required items and the optional ones answered (an optional item left blank counts neither way).
- **Certify** (on *Certify checklists*, for *PP TSK Supervisor*): refused while a required item has no answer, with the items named: *Not yet: 2 required items have no answer: Chiller temperature, Fresh counters stocked and labelled.* Open findings do not stop it. A certified run takes no more answers. For a hand-over, the person taking over certifies: that is the acknowledgement.

![Certify checklists, refused while two required items have no answer; the No on Alarm armed already a finding](../samples/s66_store_tasks/screenshots/03_certify.png)

*Certify checklists, refused in words while required items have no answer.*

### Findings

A finding (*PP TSK Finding*) holds the store, the checklist and its run, the question, the answer with the range it was outside, the photo, who answered and when, who fixes it (*Finding goes to*) and by when (*Fix by*); and a to-do for the owner with that date, which Desk shows on the finding as its assignment. Answering the item again in order does not withdraw it: the owner fixes it, writes *What was done*, and sets it to **Resolved** (or *Cancelled*). The next pass closes the to-do. Closing the to-do in Desk instead resolves the finding on the next pass, with *Closed from its to-do.* A finding still open the day after its *Fix by* date e-mails its owner. *PP TSK Open findings* lists the open ones by their date.

The owner needs *PP TSK Supervisor* to open a finding in Desk: give the role to the store managers who fix them. (iVendNext's own *Non Conformance* is not used: its module is kept out of Desk on a retail site.)

*PP TSK Checklist runs* lists the runs by day and store with their score; group it by store for a score per store.

![A finding in Desk: its status, owner, fix-by date, store, checklist and run, and what was found](../samples/s66_store_tasks/screenshots/04_finding.png)

*A finding in Desk, with its owner and fix-by date.*

## How the page knows who is answering

iVendNext opens a Desk page with a context in the address's fragment (`#ctx=<payload>.<signature>`), signed with that page's own secret, and, because the page asks for it (`page_send_user: 1`), with the signed-in user in it. The page sends the context once to its own server, which checks the signature over the payload's bytes before it reads anything, and its expiry (fifteen minutes). The server then hands the page a session of its own, signed with the same page's secret and good for four hours, so a walk round the store is never cut off. Every answer is written under that user's name. Only a session that came from *Certify checklists* may certify: iVendNext opens that page only for the roles it names, so the server needs no read of the user's roles. See [the partner page recipe](partner_page.md).

## Photos

The page makes each photo at most 1,280 pixels on its longer side, as a JPEG, smaller again until it is under the hosting's 1 MB a call, and sends it to the service, which attaches it to the run as a **private** file over the record API (`/api/resource/File` with its content) and links it on the item. The same photo sent twice is one file.

## Limits

- The page needs a connection. An answer that could not be sent stays on the phone, marked *Not sent yet*, and goes with *Send again*.
- Two people answering one checklist at once both land: a write that met another's is read and written again, up to four times.
- Kinds of answer are the four above. A choice from a list, a signature or a weighted score is a partner's version.
- It adds no screen to iVendNext Handheld.

## Technical notes

- **The pass** (`pass`, every 15 minutes, `app.json` `schedule`): for each template opened every day whose hour has come, one run per store per day, keyed by a unique field (`run_key`), so two passes at once make one; then each open to-do the app's user made on a finding that is no longer open is closed.
- **A finding is made once:** before it is made, the service looks for one naming the run and the item (`run`, `row`), and for a to-do on it, so a retry after a lost answer finds both.
- **What it sends outside:** nothing. The service reads and writes the site as the app's own user: the templates, runs and answers, the stores, the site's time zone, the findings and to-dos it makes, and the photos it attaches.
