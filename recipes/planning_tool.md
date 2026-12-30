# Build a planning tool

A planning tool is a screen where a person decides ahead what to range, buy, stock, move, mark down, prepare or promote: a range plan, a buying budget, a prep plan for tomorrow's kitchen. This recipe is for an iVendNext Partner whose app has such a screen. A report of what already happened is not a planning tool, and neither is a rule the till applies.

On a release that has the *Planning* page, iVendNext Desk gathers a chain's planning tools there, opened from the top of the *Retail* menu. iVendNext keeps no fixed list for this page. It shows the planning screens of the apps installed on that chain's site, so a fashion chain and a restaurant chain each see their own. Your app joins it by naming, in its manifest's `planning_screens`, which of its screens are planning tools. There is nothing else to build. [What a site without the page does](#what-a-site-does-with-planning_screens) is below.

## What the planner sees

| You do | On a site with the page, the planner gets |
|---|---|
| name a screen in `planning_screens` | a box for it on *Planning*, once your app is installed, if her roles may open the screen |
| say what it is for, in one sentence | that sentence, under the tool's name |
| name a number card for it | one line in that box, such as *Plans to decide: 14* |
| nothing: this comes by itself | a *Planning* link at the top of your screen: one press takes her back to the page |
| name your settings screen with `set_up` | a row for it under the page's *Set-up*, with the other set-up screens, not a box among the tools |

From release 27.1.0 an installed app has a box on *Installed Apps* and a group in the *Retail* menu. On a site that has the *Planning* page, a screen you name is listed there instead of in that group, and an app whose every screen is named has no group. A screen that already has a place in another Desk menu keeps it, and *Planning* is a second way in.

## Steps

1. **Pick the screens.** Each is one your manifest already brings: a record type that is not a child table, a report, your Desk page (a `workspaces` entry), or your own page placed on Desk ([a partner page](partner_page.md)). Name screens, not the app: one app can hold several planning tools and screens that are none.
2. **Add `planning_screens` to the manifest,** one entry for each screen:

   ```json
   "number_cards": [
     {"name": "ACME RNG Plans to decide", "document_type": "ACME RNG Range Plan",
      "function": "Count", "filters": [["status", "=", "Open"]]}
   ],
   "planning_screens": [
     {"kind": "doctype", "name": "ACME RNG Range Plan",
      "says": "What each group of stores sells, and what to add or drop",
      "line": {"number_card": "ACME RNG Plans to decide", "text": "Plans to decide: {0}"}},
     {"kind": "report", "name": "ACME RNG Weekly trading"},
     {"kind": "doctype", "name": "ACME RNG Settings", "set_up": true}
   ]
   ```

   | Part | Write |
   |---|---|
   | `kind` | `doctype`, `report`, `workspace` or `page` |
   | `name` | the code name, with your prefix, as your manifest has it (`ACME RNG Range Plan`, not *Range plan*); for your own page, the `key` of its `extension_subscriptions` entry |
   | `set_up` | `true` on the screen where your tool's set-up is kept. Leave it off a tool |
   | `says` | on a tool: one sentence of up to 75 characters that says what it is for. A longer or an empty one is refused |
   | `line` | on a tool, if you want a line in its box: one of your manifest's own `number_cards`, and up to 40 characters of `text` with `{0}` once, where the figure goes |

3. **Give each screen its plain name** in your manifest's `translations`. The box, the menu and the App library's card show that name, never the code name with your prefix. For your own page, the plain name is its `label`.
4. **Say what the tool is for,** in `says`: one sentence of up to 75 characters, which is what the box holds. Say what the planner reads or decides there (*Your buying budget by category and month, and what is left of it*), not how the tool works. Give it in your `translations` too. Without `says`, a record type's box shows its `description`, and a report's or a page's box has its name alone.
5. **Choose the line with care.** It is one figure in a few words, and it should tell her whether to open the tool today: what waits for a decision, or what is left to spend.
   - The card is an ordinary entry in your manifest's `number_cards` ([S63](../samples/s63_room_charge/manifest.json) has three). It counts or adds up one record type with fixed filters. For a money figure use `"function": "Sum"` and name the field in `aggregate_function_based_on`.
   - iVendNext reads the card with the rights of the person who asks. A manager limited to her own stores sees her own stores' figure if the record type has a link to the store. If your service works the figure out, have it write one record of your own for each store, and point the card at that record type.
   - Put the figure last (*Plans to decide: 1*), and the words are right for one and for many.
   - Count what is not finished, not one state alone, where a retailer may add a step to your workflow ([S75](../samples/s75_aged_stock/manifest.json)).
   - A box shows no line when the figure is zero, when she may not read that record type, or when you name no line.
   - A number card cannot change in place, but for its `label` from release 27.1.0: to change one later, ship it under a new name and point the line at it.
6. **Use what the site already keeps.** Read the calendar that exists on the site, and keep no copy of your own.
   - **Stores.** Let the planner pick the stores on your plan (a table with a link to *Warehouse*), and add no named list of store groups of your own. Do not read the groups of the App library's [*Store groups*](store_groups.md): they belong to promotions, and moving a store in one changes the prices its tills charge.
   - **The calendar.** From release 27.1.0, ask `/api/method/ivendnext_mpos.api.v1.trading_day` which week, period and season a day is in, and which day is the same day last year ([the trading calendar](../contracts/pages/trading_calendar.md)). It reads the chain's own *Retail Trading Calendar*, so *last week* is the same week on your screen as on every other. Your app's user needs no right for it from your manifest. Do not store the answer: the chain may change its calendar.
   - **A site on release 26.12.0** does not have that call and answers `417`. Use calendar months there, and start the week on *First Day of the Week* in System Settings: give your app's role read on it in `role_rights`. [S68](../samples/s68_daily_flash/service/app.py) does both in `calendar`.
   - **With nothing set,** work anyway: every store, and what `trading_day` answers.
7. **Where your tool decides what a store orders, write it to the item's reorder levels.** iVendNext's requests for stock follow those levels, so nobody types your plan again. From release 27.1.0, send your rows to `/api/method/ivendnext_mpos.api.v1.set_reorder_levels`:

   ```json
   {"rows": [
     {"item_code": "TEE-RED", "store": "New York - AF", "level_new": 12, "qty_new": 24, "keep_until": "2027-03-31", "level_now": 8, "qty_now": 24, "max_now": 0},
     {"item_code": "TEE-OLD", "store": "New York - AF", "level_new": 0, "qty_new": 0, "not_ordered_from": "2027-01-25"}
   ]}
   ```

   - Write when the planner approves, not while she plans.
   - **0 and 0 stop the store's orders as soon as you send them,** even with a later day in `not_ordered_from`. Send such a row on the day that the store stops ordering the item.
   - **Say how long the level is meant for** with `keep_until`, such as the season's last day. Until then the report *Reorder Levels by Store* leaves it as you set it. Without it, the report soon proposes another level, from the last 90 days' sales, and a buyer may accept it.
   - The app's user needs *Read* and *Write* on *Item*, and *Read* on *Warehouse* (`role_rights`).
   - Read `written` for each row, and show her the `why` of each row that is not written, and the `note` when there is one. The call answers 200 either way.
   - Sent with `level_now`, `qty_now` and `max_now`, a level that a buyer changed since you read it is left alone.
   - The sales to plan from are in the report *Reorder Levels by Store* (`run_report`, with the filter `{"show": "All"}`). To read it, the app's role also needs *Report* on *Item* and a `role_rights` entry for the report itself (`{"report": "Reorder Levels by Store", "role": "…"}`). ⚠ A site on release 26.12.0 does not have this report, and the install stops there on that entry: add it once your customers run 27.1.0.
   - All the fields are on [the API page](../api/README.md).

   A site on release 26.12.0 does not have this call: show the plan there, and let a buyer type the levels on the item.
8. **Check it:** `python3 tools/check/check.py <project folder>`. The check reads each entry of `planning_screens`, as the site does at the install, and refuses:
   - a screen that your manifest does not bring, or a page that is not placed on Desk;
   - a child table, or the same screen twice;
   - a `line` whose `number_card` is not one of your manifest's own, or whose `text` is longer than 40 characters or lacks `{0}`;
   - a `line` on a `set_up` screen;
   - a `says` that is empty or longer than 75 characters.

## What a site does with `planning_screens`

| The site | What happens |
|---|---|
| has the *Planning* page | the screens you named are listed on it after the install or the update |
| is on a release without the page, such as 26.12.0 | the app installs and works as before. The administrator reads one notice under *What it needs from you after installing*: `'planning_screens' is not a kind this product installs`. Nothing is needed from her; say so in your guide's set-up. The site saves `planning_screens` with your app, so your screens are listed when the site moves to a release that has the page, with no reinstall |

A site on release 26.12.0 does not read the entries, so a wrong one is refused only when the app is next installed or updated on a site that has the page. Until then *Planning* leaves out a screen that it cannot find, or its line, and tells nobody. Run the check before you publish.

## In the App library

A listed app with a planning tool is shown under *Planning* on library.ivendnext.app as well as under its own job, and its card there names its planning tools. The library works that out from `planning_screens` when you publish; you write nothing on the card.

## Limits to tell the customer

- **The line is one figure.** A sentence that changes with the month, or two figures, is for your own screen.
- **A person sees only what her roles open.** A box for a screen she may not open is not shown, so give your planning roles to the people who plan.
