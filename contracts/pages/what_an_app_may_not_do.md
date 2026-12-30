<!-- Source: ivendnext/iVendNext_PWA docs/extending/what_an_app_may_not_do.md @ b36471ac3a54, copied unchanged except the links: its one home is there; a defect here is a defect there: report it through the feedback forms (feedback/README.md in this repository), and we take it to the product's board. -->
# What an app may not do

An app may do anything the shop's administrator can do in Desk: a workflow that approves and
submits a Purchase Order, a notification when one is submitted with its print attached, a numbering
rule on Material Request, list columns, a required field, a relabelled field. The install refuses
only what would:

- **A** book a wrong money, tax, stock or fiscal figure;
- **T** stop the till saving a sale, the day's close or a new customer at the counter;
- **B** send the shop's data somewhere the consent does not show the shop;
- **C** let someone act as someone else, code running in the shop's saves or in a viewer's browser included.

Two more kinds are not refusals of what an app does: **S**, the installer cannot read or carry it
out as written (a missing name, a record type the site does not have, a name another app holds),
and **K**, the App library's commercial rules (a paid app's key, the private shelf's key).

The till's own records are POS Invoice, POS Opening Entry, POS Closing Entry, POS Invoice Merge
Log, the records the till's booking writes (Sales Order, Sales Invoice, Delivery Note, Payment
Entry, Journal Entry, Serial and Batch Bundle, Repost Item Valuation, Stock Reservation Entry,
Store Expense, and the ledgers), Customer, Contact and Address, and what the till writes inside its saves (Manager Override Log,
Loyalty Point Entry, Coupon Code, Retail Card Terminal Txn, Retail Partner Code), with their rows. Everything else the framework and the product
check when the installer saves it, in their own words.

## The list

Every refusal on the install path is on this list: its file, the function it is in, how many
refusals that function holds, the kinds it serves, and why. A build check counts them, so a
refusal added anywhere else fails the build.

| File | Function | Refusals | Kind | Why, and who meets it |
|---|---|---|---|---|
| manifest_check | `validate` | 7 | A B C S | The manifest is an object with an app name, prefix and version the installer keys on (S); a prefix that starts like a flag the engine reads (A); server and client scripts, web pages and templates (C); outside addresses that are not plain, which the consent could not show (B). A partner meets each once, writing the manifest. |
| manifest_check | `_V.list_of` | 1 | S | A kind is a list of entries the installer reads one by one. A partner's typo. |
| manifest_check | `_V.no_script` | 1 | C | Markup carrying script in any text Desk shows as written runs in the browser of everyone who opens it, the administrator included. |
| manifest_check | `_keyed` | 1 | S | Each entry names what the installer reads it by (its name, record type, address). A partner's typo. |
| manifest_check | `_fields` | 7 | A C S T | A field the app adds to the shop's record type carries the app's prefix, so it is never read as one of the engine's flags (A); a required, unique or defaulted field, or one with a length or sign limit, on the till's own records stops the sale or the new customer (T); a default or precision on a ledger or a record type that posts changes a posted figure (A); an HTML field and a display condition in JavaScript run script in Desk (C); a field is an object (S); a field named as the framework names every record's own (`owner`, `name`, `parent`, `docstatus` and the like), which a record type's save refuses and a custom field silently renames (S); a field both hidden and required with no default, which the install refuses (S). A partner meets it once, writing the manifest. |
| manifest_check | `_doctypes` | 1 | S | A field written inside the app's own record type is limited by a `permlevel` and a permissions row at that level, as Desk does it; `read_roles` or `write_roles` there would be dropped at install and leave the field open to every reader of the record type. |
| manifest_check | `_limits` | 2 | A S | A fiscal reader's result field keeps the writer level the reader gives it, so only the fiscal writer writes the authority's answer. A field limited to roles names at least one role in `write_roles`: the installer gives the field its own level only through its writers, so `read_roles` alone would leave it readable by everyone who reads the record type |
| manifest_check | `_property_setters` | 2 | A C T | The same field rules as `_fields` for a change to the shop's own field, and the sale's own numbering (A, T); a display condition in JavaScript (C). |
| manifest_check | `_print_formats` | 5 | B C | A script print format (C); a print that loads from outside, runs raw database queries, builds an address from the record, or reads records past the viewer's rights, because a printed or shared receipt can carry the shop's data out (B). |
| manifest_check | `_notifications` | 9 | A B C S T | Mail and the in-app bell only, to the holders of a role or to a field of the record, which the consent names (by mail a field reaches whatever address it holds, a customer's or a supplier's included; the bell reaches only the site's users), never an address the manifest names, a field the app gives a default address, or a file a field names (B); on the till's own records only a reminder Days Before or After a date or Minutes Before or After a time, because any other event runs inside the till's save (T); a Minutes reminder names its datetime field and an offset of 10 minutes or more, which the install requires (S); a condition is a plain comparison of the record's fields, and the subject and message call nothing, because all three are evaluated with a Server Script's globals inside the save (C); a field set after the alert is the app's own, because the record is saved after it (A). |
| manifest_check | `_workspaces` | 4 | C | A custom block, a shortcut's stats filter, a label with markup and an icon that is not an icon name all run or write markup in the viewer's browser. |
| manifest_check | `_sale_attributes` | 1 | T | A required sale detail stops every sale on every till that does not fill it. |
| manifest_check | `_webhooks` | 4 | B T | A webhook calls an address the consent shows, and sends the thin body, because a body of its own is a template that can read any record without rights and send it there (B); a condition on the till's own records runs inside its save (T).; a condition on a webhook for a step alone (`workflow_transition`), which the step never reads (S). |
| manifest_check | `_reports` | 4 | B C S | A query report runs SQL over the whole database and a script report runs Python (B, C); the sort order is written into the report's query (C); a page size Desk's report screen cannot page by (20, 100, 500 or 2500 rows) is a partner's typo (S). |
| manifest_check | `_roles` | 1 | B | Guest and All open the app's records to people outside the shop's staff. |
| manifest_check | `_required_when` | 1 | S | A required-when save rule names one to three conditions: the install's save refuses the same rule, so Check says it first, in the same words. A partner meets it once, writing the manifest. |
| manifest_check | `_derived_reach` | 3 | A | A derived save rule writes only a field the shop or the package added where it could reach money (a booked sale's own field, a total of rows or days between into a standard field, a field a total is computed from): the install's save refuses the same rule, so Check says it first, in the same words. |
| manifest_check | `_workflows` | 4 | A T S | A workflow on the till's own records holds the sale for an approval nobody at the counter gives (T); a workflow that names its `workflow_state_field` names a Select of the app's own record type whose options are exactly its states and whose default (or first option) is its first state, because the framework refuses a save whose status is not a state, and a new record that does not start at the first (S); a state writes only the app's own field, because it writes and then submits, so a warehouse, tax or discount field would post a figure nobody chose (A); a step's `condition_words` is plain text of 1 to 140 characters, shown to the shop in place of the code (S). |
| manifest_check | `_workflow_picture` | 2 | C S | A workflow's Builder layout (`workflow_data`) that is not the Builder's list of boxes, or whose arrows name a box no state or step carries (S: the Builder would not open it); markup carrying script inside it, which runs in the browser of whoever opens the Builder (C). |
| manifest_check | `_step_tasks` | 7 | C S | A step's `tasks` (v16) is a list, each naming one thing and nothing else (S); one of the app's own webhooks, on the workflow's record type and the event `workflow_transition`, so it is sent on that step alone and not on every save (S: a typo, or a webhook that would also fire on every save); or one of iVendNext's own tasks, never another name, *Server Script* included, which would run code in the shop's saves (C). *Apply the approved price* on the app's own record type needs its fields `item`, `price_list` and `new_rate` (S: every approval would be refused); two steps that leave one state by one action carry the same tasks, which are kept once for both (S). A partner meets it once, writing the manifest. |
| manifest_check | `_naming_rules` | 1 | A | The sale's own records are numbered by the shop's series, which its books and tax authority read. |
| manifest_check | `_endpoint` | 1 | B | A till key or a service calls an https address the consent shows. |
| manifest_check | `_extension_subscriptions` | 2 | A S | The most a module may take off a line is the shop's to set (A); a service's label is 1 to 40 characters, as the install's save requires, so the store's update does not stop on it (S). |
| manifest_check | `_page_route` | 3 | S | A page's short address is one plain word the site can serve, on a page that opens in Desk, with the roles that open it named: anything else would leave the people it is for with no page. A partner's typo. |
| manifest_check | `_payer_settings` | 1 | A | A payer's clearing account is on the shop's books, so the shop picks it. |
| manifest_check | `_app_user_rights` | 1 | S | The rights the app's own user needs are a list of names the installer reads one by one. A partner's typo. |
| manifest_check | `_planning_screens` | 7 | S | A planning screen is one the package itself brings, named once, and not a child table; what it is for (`says`) is one sentence of up to 75 characters, which is what its tile holds; its line is one of the package's own number cards with up to 40 characters around the figure; a set-up screen has no line. The *Planning* page finds the screen and the card by those names. A partner's typo. |
| manifest_check | `_role_rights` | 4 | S B | A right goes to one of the app's own roles, named with its prefix: the retailer's roles are the retailer's to grant, in Role Permissions Manager (B); the record type and the rights are names the installer reads one by one (S). |
| manifest_check | `_records` | 10 | A C S T | A default record is never a document that posts (the retailer's to make, A) nor one of the till's own records, which the till writes as it sells (T), nor one of the framework's AI records (every *Flow …* type), because a trigger acts by itself as any user it names, Administrator included (C); its type, name and values are what the installer makes it from, a record with no name needs a plain value to be found by, a value names a field the app's own type has, and a text value carries no script (S); an item's opening stock books a stock entry at its insert (A). |
| manifest_check | `_automation_flows` | 8 | C S T | An automation flow (v16) does its steps by itself, as the app's own user, so what it may hold is small. Never on the till's own records: the match and the queued row are written inside the sale's save (T). The one way onto them is a till's event (*Custom Event*: `sale.booked` or `return.booked` on POS Invoice, `pos_closing_entry.on_submit` on POS Closing Entry), matched in a job after the commit: it names its `custom_event` and the record that event is about, and no other trigger takes `custom_event` (S). Its conditions are field matches in `filters`, never `condition`, a step's `step_condition` or `related_condition`, nor an If, a Wait or a branch, because those are Python the site evaluates inside the shop's saves (C). It never names who it runs as: always the app's own user with its one role, never `Administrator`, the framework's default (C). It starts when a record is made, changed, submitted or cancelled; a start on one field's change names the field, and it alone takes `from_value` and `to_value`, each a plain value; its filters are rows of field, operator and plain value, its steps are a list, and a key the installer does not read is named as a typo, never ignored (S). A partner meets each once, writing the manifest. |
| manifest_check | `_flow_step` | 10 | A B C S T | A step is one of four. *Set Field Value* and *Increment Field Value* write only a field the package itself added, on the record or on one it links to (`target`, with `target_doctype`), and an amount is a number: the step saves the record, so a standard field (a price, a status, a discount) would change a figure nobody chose (A). *Create Document* makes only one of the app's own record types, never one of the shop's (a price, a customer, a document that posts) (A). *Send Notification* goes by e-mail or the in-app bell to the owner of the record that started the flow and the people it is assigned to, never a named user, an address or an e-mail template, and never aimed at a linked record, whose people may not be allowed to read the first; and no step calls an address (the `webhooks` kind is the door) or assigns a user (B). No script step, and our own *Apply the approved price* stays on an approval step, where a person approves (C). A step's text is a template the site runs with a Server Script's globals, so it holds plain text and whole `{{ doc.field }}` or `{{ trigger.field }}` references only (C). A step never aims at one of the till's own records, nor writes the record a till's event started it on: a save from the background can meet the till's own save (T). A link with no record type, values that are not plain, and a key a step does not take are typos (S). |
| manifest_check | `_desk_actions` | 1 | S | A Desk action names one of the app's own Desk action services, which the installer makes first. |
| manifest_check | `_fiscal_readers` | 4 | A | The fiscal result fields sit at their own permission level, on the sale, in text the receipt prints the authority's QR and seal from. |
| manifest_install | `_site_refusals` | 7 | S | An app the manifest says it does not work without (`needs`) that is not on the site, said alone and by its title. A record type, field, print format or language the site does not have, or a name already on the site that another app made. Met when installing on a site that lacks something. |
| manifest_install | `_site_refusals_v2` | 18 | A C S | The same for the newer kinds, a Desk button whose condition reads a field that neither the site nor the app has (S: the button's own save stopped the install partway through), a workflow state that submits or cancels on a record type that cannot be submitted (S: on v16 the site's own workflow check refuses it partway through the install), a site whose till app predates an extension point, and a till right this site's Retail Permission does not have (S); another app's fiscal writer role, which reaches the sale through the shop's grants (C); a `role_rights` role the site already holds under another spelling or with standard permission rows, the retailer's own (the database finds a role without regard to case) (C); a default record on a type the site holds as submittable (it posts, A), as a table inside another record, as one of the engine's own settings, or as one of the framework's own records (a user, a permission row, a field, a share, a page of its page builder), which are their own kinds or the retailer's, and a value naming a field the type does not have (S). A page's short address that another app's page or the site itself already uses (S). |
| manifest_install | `_flow_refusals` | 4 | A C S T | An automation flow needs a site on version 16, said in one line of its own (S: a v15 site has no such record type, which would read as a typo). A flow starts from, and aims at, the back office's own business records, the shop's own record types and the app's own: never one of the framework's own records (a user, a role, a permission row, a flow), because to run it the install gives the app's own user the right to change the records it acts on (C); and never a record of another installed app, the POS app's and the engine's among them (an open check, a layaway plan), which the till writes as it sells (T). The fields a flow starts on (`trigger_field`, its filters) are fields of its record type on this site (S). A step's `target` names a Link field of the flow's record type that really points at its `target_doctype` (A: the checker held the step's fields to the record type the manifest named, so the site holds the manifest to the field's own). |
| manifest_install | `_role_refusals` | 1 | S | The app's own fiscal writer role is made by its fiscal reader, after everything else that could name it. |
| manifest_install | `_module_refusals` | 1 | C S | A package never replaces a module another app added (C); a module's version is used once, but the app's own withdrawn one comes back unchanged (S). |
| manifest_install | `_width_refusals` | 1 | S | The record type has no room left in the database for the fields the app adds. |
| manifest_install | `install` | 2 | B S | Only a package the shop consented to is installed, so the consent covers it (B); an app already installed is uninstalled first (S). |
| manifest_install | `uninstall` | 3 | S | Only an installed app is uninstalled, its records exported first, and every element it made removed. |
| manifest_install | `export` | 1 | S | Only an installed app's records are exported. |
| manifest_install | `_apply_modules` | 1 | C | A package never replaces a module another app or the shop added, checked again at the insert. |
| manifest_install | `_free_level` | 1 | S | A field limited to roles needs a free permission level on its record type, and all nine are in use. |
| manifest_install | `_make_user` | 1 | S | The site's licence has no room for the app's own user. |
| manifest_install | `_one_role` | 1 | C | The app's integration user would reach more than its one role, through rights this site gave it. |
| extension_package | `check` | 1 | S | A manifest that cannot be read. |
| extension_package | `preview` | 1 | S | A manifest that cannot be read (the same words as `check`, keeping nothing). |
| extension_package | `_other_content` | 1 | B | A consent never carries over to other content under the same version (`check` and `preview`). |
| extension_package | `install` | 6 | B S | The package's state, and a consent to exactly this file and to what the update now changes (B, S). |
| extension_package | `run_job` | 2 | B S | The package left the shelf, or the site changed since its check (B, S). |
| extension_package | `uninstall` | 1 | S | Only the installed version is uninstalled. |
| extension_package | `finish` | 2 | S | Finish runs only for a package stopped part-way. |
| extension_package | `connect_again` | 2 | S | Only an installed app CitiXsys hosts connects. |
| extension_package | `_app_busy` | 1 | S | Another version of the app is still running or its update was not undone. |
| extension_package | `_evaluate` | 3 | S | An earlier run did not finish; a version not higher than the installed one; an app installed outside the install screen. |
| extension_package | `_field_refusals` | 5 | S | An update cannot carry a field's stored values across a change of type, options, target, required or unique, or its roles: ship a new field. |
| extension_package | `upgrade_plan` | 13 | S | What an update cannot change in place (the prefix, a module's partner or version, a service's transport, a record type's shape): ship it under a new name. A register book may gain a detail slot and an event feed a new description; anything else of either is refused with what to do. |
| extension_package | `_module_rights` | 1 | C | Adding a partner module needs the right to create one, a System Manager's by default. |
| extension_package | `_withdraw_rights` | 1 | C | Withdrawing one needs the right to write one. |
| extension_package | `_outside_the_card` | 1 | K | CitiXsys hosts the app only for the companies its card names. |
| extension_package | `name_package` | 1 | S | The pasted file names its app and version, which name the package's record. |
| extension_package | `validate_package` | 2 | B S | A file the shop consented to cannot change, and the record's name is the app and version. |
| extension_package | `refuse_delete` | 1 | B | A consented package is kept as the shop's record of what it agreed to. |
| app_library | `_get` | 1 | S | The App library cannot be reached. |
| app_library | `_list` | 2 | C S | The library's list is not the signed list it should be. |
| app_library | `catalogue` | 4 | C S | The same, for the catalogue. |
| app_library | `_raise_catalogue_serial` | 2 | C | An older catalogue never replaces a newer one. |
| app_library | `_signature_step` | 3 | C | The library's signature is checked against its own key. |
| app_library | `check_key` | 8 | K | A paid app's key: its form, app, site, end date and whether it was withdrawn. |
| app_library | `manifest_for` | 5 | C | The manifest is the one the library's card signs. |
| app_library | `take` | 3 | K | An app is in the library and installs from here, and a paid app's key comes first. |
| app_library | `free_key` | 1 | K | The app is in the library. |
| app_library | `_ask_free_key` | 5 | K S | A free app's key request, and the library's answer. |
| app_library | `check_shelf_key` | 4 | K | The private shelf's key. |
| app_library | `shelf_list` | 9 | C K | The private shelf's signed list. |
| app_library | `_raise_shelf_serial` | 2 | C | An older shelf list never replaces a newer one. |
| app_library | `_old_shelf` | 1 | K | A shelf key that moved. |
| app_library | `_ask_library` | 1 | S | The library cannot be reached. |
| app_library | `_allow_refused` | 1 | K | The library's answer to a request to allow an app. |
| app_library | `allow` | 4 | K | A request to allow an app on this site. |
| app_library | `take_from_shelf` | 5 | K | An app on the private shelf. |
| app_library | `library` | 1 | S | The App library screen needs the right to open it. |
| app_library | `_shelf_section` | 2 | K | The private shelf's section of the library. |
