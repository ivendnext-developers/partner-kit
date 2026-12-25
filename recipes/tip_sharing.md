# Tip sharing

Share a week's tips among a store's staff, by hours or by role, with a yes before payroll pays. Sample: [S83](../samples/s83_tip_sharing/README.md).

The till keeps a tip apart from the sale and books it to the store's *Tips Payable Account*, and the time clock at the till keeps each person's hours. Nothing in iVendNext divides one by the other. This app does, on a sheet a store and week, and keeps the approval.

**Who needs a licence** for *Tip sharing*: the app itself needs none. Its people: a Desk user for each person who sends or approves a sheet, and for the payroll provider; staff who sell or only clock in need a till sign-in, not a Desk user. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. Make a *Tip rule* record type, one a store: how tips are shared, the roles' percents, and the people with **Yes** or **No**. Let the service fill in the people; an empty answer is a question for the manager and is never guessed.
2. Make a *Tip sheet* record type, one a store and week, named by both (`format:TIP-{store}-{week_from}`), so the site refuses a second one.
3. Every hour, read the till days first and the tips after them. Work each sheet still in *Draft* out again from nothing and replace what you wrote; never add to it. Save only what changed.
4. Give the sheet one button, **Check and send**, that works the shares out again. Send only when nobody's amount moved (below).
5. Let a person approve in a workflow, and lock every figure from the state before the approval on.
6. Let the workflow write a mark on *Approved* (`finished_as`), and let payroll and your report go by the mark, never by the state's name. Let that report list everyone on the sheet, those who get 0 too: hidden by a filter on the line, they can turn up in payroll's exported file in place of someone who is paid ([why](aged_stock.md#one-list-of-every-store)).

## The tip rule

*By hours* divides the week's tips by the hours of everyone in the pool. *Tip-out by role* gives each role its percent of all the tips, by hours among its people, and leaves the rest with whoever took the tips.

![A store's tip rule on our test bench: Bar 5%, Kitchen 10%, and the people the app listed, each with Yes or No](../samples/s83_tip_sharing/screenshots/02_tip_rule.png)

Test the arithmetic before you build a screen. Work in whole cents, round each part down, and give what is left over to the largest part, so the parts always add up. Decide what happens to money with nobody to go to: here it stays on *Not shared*, and nobody gets it by accident.

## The tip sheet

![An approved tip sheet on our test bench: 1,256.59 shared among five people, and nothing for the manager who covered the till](../samples/s83_tip_sharing/screenshots/01_tip_sheet.png)

*What to do next* lists what stops the sheet, in the order the manager puts it right. *Worth knowing* says what stops nothing: someone who took tips on a day with no shift, for example.

## Read the tips

A tip is not on the sale's total. It is a **Journal Entry** the till books with the sale, one for each tipped payment:

| Field | What it holds |
|---|---|
| `custom_reference_1` | the sale's name (**POS Invoice**) |
| `custom_reference_2` | `Tip`. A round-up for charity uses the same fields with `Round-up`, so ask for exactly `Tip` |
| `custom_reference_3` | the mode of payment |
| `total_debit` | the amount |

Take the amount from the journal and the rest from the sale: its till day (`custom_pos_opening_entry`), its till, who rang it (`owner`), and the server of its check, through the link (`custom_mpos_check.server as server`). A cancelled sale keeps its tip journal, because the card was charged, until the accountant cancels that too.

Read one posting date at a time: neither the kind nor the tip on the sale has an index, and the date has one on both records. A pass over 50 stores and a million till sales took 20 seconds on our test bench.

## When a week's tips are final

iVendNext books no sale into a till day that is closed. A sale held on a device while its day closed is posted, with a manager's yes, into the day that is open then. So a week's tips are final once the week has ended and every till day in it is closed, **if you read the till days before the tips**.

A manager can cancel a closing, which opens its day again. Keep a digest of the till days' closings with the figures (`seen` in `tip.py`), and compare it at the button: another closing gives another digest, and the tips are read once more before the sheet can go.

## A button that checks, then sends

A plain **Submit for approval** step would send whatever the last hourly pass wrote, even if the manager corrected a time a minute ago. The button works everything out again and does one of three things: it names what stops the sheet; or it shows the new figures and sends nothing, because somebody's amount moved; or it sends. A second press sends what the first one showed.

The step itself is the service's own. It writes the figures with a mark, then takes the step, and the workflow's condition looks for that mark, so **Actions** offers the step to nobody, the administrator included.

## When the customer's administrator changes it

The service writes only a sheet in your first state, and never lists the open ones: a sheet at a state it doesn't know is left as it is. So the retailer can add *Area manager checked* before *Approved*, or *Paid* after it. A step of theirs goes after *Waiting for approval*, never before it: the button does not go round it, and says so. Each added state goes on the lock rule too (**From these workflow states on**), or its figures can be edited there; and a state after *Approved* needs the same *Update Field* and *Update Value*. [More on changed workflows](approvals.md#when-the-customers-administrator-changes-it).

## The shifts, and one with no store

The hours are on **Retail Time Clock Entry**, one row a shift: `user`, `store`, `clock_in`, `clock_out`, `status`, `hours` and `needs_review`. A shift nobody ended has no hours, and the till marks one for review only when it closes a shift of more than 16 hours, so look for both.

On release 27.1.0 someone who works in several stores and clocks in before choosing a till gets a shift with **no store**; the store is filled in when they open a till day. On 26.12.0 the clock takes their last store. Name such a shift on the sheet, and let the manager put the store in: don't guess it.

## Limits

- The app books nothing and pays nobody.
- A role can't be limited to a state, so payroll's user sees drafts: its integration asks for `finished_as` = *Approved*.
- A shared till sign-in gives one person everybody's tips under *Tip-out by role*.
- A closing canceled after the sheet was sent needs a **Reject**, then the button again. A time corrected after the approval does not change the sheet.
- On release 27.1.0 a *Limited User* can't clock in.
- Give a date your service keeps on a rule `no_copy`, and the list of people too: people use **Duplicate** to make the next store's rule, and a copied start date would bring back weeks already paid.
- Times are the site's: a store in another time zone has the edge of its week moved by the difference.

## Make it your own

The prefix is a setting (`TIP_PREFIX`); `tools/manifest/rename.py` makes your copy. A partner usually changes the rule (points, a share by the day), or adds the file one payroll system reads.
