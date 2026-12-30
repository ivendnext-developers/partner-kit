# Ship your data in a manifest

![What a manifest installs, as staff see it in Desk](../samples/s2_bins/screenshots/s2_flow.gif)

*What the bin-location manifest installs, as staff see it in Desk: the workspace, the bins, and what is in each bin. The workspace is never a heading of its own in the Desk's menu, as this picture shows it: the retailer's administrator opens it from the App library, and your app's users find it with the search bar. From release 27.1.0 they also find it in the *Retail* menu, in the closed group with your app's name.*

A manifest is one file that adds **your record types and fields** to a retailer's iVendNext, and whatever else the retailer's administrator could add in Desk. You write no code inside the retailer's iVendNext. The recipe is for iVendNext Partners, and for the CitiXsys Consulting Team. **Reference implementation:** `samples/s11_approvals/manifest.json` (one workflow on the customer's Purchase Order), `samples/s2_bins/manifest.json` (five record types, a field on Item, a print format, a workspace, two webhooks) and `samples/s1_warranty/manifest.json` (one record type the till key reads). The checker is `tools/manifest/validate.py`, a copy of iVendNext's checker. `tools/manifest/site_rules.py` adds four refusals that iVendNext's install makes after it: a feed description over 140 characters, a record type's name over 61 characters, a field both hidden and required with no default, and a notification subject over 140 characters as written. `ivn check` runs both, and `ivn try` puts a manifest on your sandbox.

**When to use it.** A manifest is rung 4 of the build ladder. Use it when configuration cannot keep your data and your app needs it **inside** the retailer's iVendNext: staff see it in Desk, a till key reads it, or a webhook reports on it. (A webhook is a call that iVendNext sends to your address when something happens.) A manifest runs nothing, except a certified module it carries, which runs in our sandbox. Your logic runs on your server (a connected app) or in a till key.

> **Package or module?** A **package** is your whole app: its records, fields, print formats, buttons, services and label layouts, sent as one manifest. The retailer's administrator presses **Install** in the App library, reads what it will change, ticks **I agree** (the screen's label) and presses **Install**. Later the retailer can update it or remove it, and *Connected apps* lists every one. A **module** is one small program that does one job at an extension point, such as adjusting a price or checking a sale before payment. Two extension points take a module today: **the check before payment** and **pricing**. Your package can carry it ([chapter 7](../guide/07_manifests.md), `extension_modules`), or the retailer's administrator adds your file in Desk, with a certificate our review team signs, and can withdraw it. **In short:** a package is the app, and a module is one program that does one job.
>
> *Technical note:* a package installs from the **App library**, or manually from the **Retail Extension Package** screen in Desk; a module is a **Retail Extension Module** record that the retailer's administrator adds in Desk, or your package installs, at an extension point that takes one ([the Wasm kit](../tools/wasm_kit/README.md)).

## Steps

1. **Choose your prefix.** One to three upper-case words (`ACME BINS`) and the matching app name (`acme_bins`); `ivn new acme_bins --from s2` sets both. Its first word is your company's first word, so the App library accepts it as yours ([Publish your app](../site/pages/publish.md)). A name needs no prefix: only a field you add to one of the retailer's record types starts with the lower-case prefix (`acme_bins_default_bin`).

2. **Write `manifest.json`.** Set `"manifest_version": 2`. An app may do anything the retailer's administrator can do in Desk, on the retailer's record types too. The kinds a manifest may carry:

   | Kind | What it is | Example (S2) |
   |---|---|---|
   | `doctypes` | your record types; child tables allowed. Never name a type by a link (`"autoname": "field:customer"`): after a retailer renames that customer, the next save puts the old name back. Number the records (`format:RULE-{#####}`), head them with `title_field`, and find them by the link | `PP BLN Bin`, `PP BLN Item In Bin`, the child `PP BLN Bin Movement` |
   | `custom_fields` | fields on your types, or on the retailer's, where the field's name starts with your prefix; a field may carry `write_roles` and `read_roles`, so only named roles change or read it ([more on this](#a-field-only-named-roles-read-or-change)) | `Item.pp_bln_default_bin` |
   | `property_setters` | display changes on a record type or a field, the retailer's included: relabel, hide or require a field | `PP BLN Bin.bin_code` bold |
   | `print_formats` | templates for your records or the retailer's; a format may declare `default_print_language`, the language it prints in (a language the site has; `ar` prints right to left) | `PP BLN Bin Label` |
   | `notifications` | e-mail or in-app alerts on any event of a record that the till does not write; on the till's records, a reminder before or after a date | none |
   | `workspaces` | a Desk page with headers and shortcuts | `PP BLN Bins` |
   | `sale_attributes` | an optional sale detail a till key can fill; from release 27.1.0 `"print_on_receipt": 1` prints it on the receipt | none |
   | `webhooks` | signed calls to **addresses you list** in `allowed_urls` | a booked sale → your service |

   **The other kinds** cover the screens, approvals, the feed, the till key and the extension points.

   | Kind | What it is | The rules |
   |---|---|---|
   | `reports` | a **Report Builder** report: columns, filters, order, totals row, roles | Report Builder only: a *query* report (SQL) and a *script* report (Python) are refused. Where a file of the report is paid or ordered from, hide no line of a record with a filter: on release 26.12.0, Desk's **Export** drops a filter on a line, and the file has a hidden line in place of one on the screen ([why](aged_stock.md#one-list-of-every-store)). A report may name a field the same manifest adds, and a workspace may link the manifest's report: the install makes your fields first and your pages after your reports |
   | `number_cards` | a count, sum, average, minimum or maximum over a record type | may name a field the same manifest adds; from release 27.1.0 a `label` is the title your page shows, in place of the card's name with your prefix |
   | `dashboard_charts` | count / sum / average over time, or group-by; line, bar, percentage, pie, donut | may name a field the same manifest adds |
   | `dashboards` | your charts and cards on one page | none |
   | `list_settings` | the list view's columns and counters | any record type, the retailer's as well as yours; an entry with no `fields` leaves the list's columns as Desk makes them |
   | `workflows` | states, transitions, the role per transition, a field set on entering a state (approvals by workflow) | any record type but the till's records. A state may submit or cancel (`doc_status`), a transition may carry a `condition`, and the mail goes as `send_email_alert` says; `update_field` writes only your field; from release 27.1.0 `workflow_state_field` puts the workflow on [a status your record already has](approvals.md#a-workflow-on-a-status-your-record-already-has), and `by_the_app` in a condition keeps [a step for your app alone](approvals.md#a-step-only-your-app-takes). Missing states and actions are made, and removed again at uninstall unless another workflow uses them. Sample S11 is one |
   | `automation_flows` | when a record is made, changed, submitted or cancelled, or [the till books a sale or a return or closes its day](automation_flows.md#a-flow-that-starts-on-a-sale-a-return-or-a-days-close): set or add to your own field, make your own record, or tell the record's owner or assignees, as your app's own user ([Automation flows](automation_flows.md)) | `manifest_version` 2, version 16 sites from release 27.1.0 (a version 15 site refuses the package); on the till's records only through those three events, and no step writes one; conditions are field matches, never code |
   | `naming_rules` | a numbering rule (prefix + digits, optional conditions) | anything but the sale's records (POS Invoice, Sales Invoice, the day's opening and closing, the merge log), which the retailer's series and its tax authority read |
   | `links` | the **Connections** panel: your records listed under an iVendNext record (e.g. claims under a Customer) | `link_fieldname` is a Link on your record type pointing at that record type |
   | `registered_applications` | your service's **event-feed** registration (`recipes/event_feed.md`) | **one per app**: every record type your service follows goes in its `events`; its description has at most 140 characters. The install makes a separate user for your app, `<app>@integration.example` (or `@integration.invalid` where an install before release 27.1.0 made it) (API only, one role `<PREFIX> Integration`), and names it on the feed as the user your service reads as ([the event feed recipe](event_feed.md), step 1, says how its key reaches you and the license bound). An app that reads its records itself and follows the feed only for that user, on its settings record, writes `"reads_events": false` on the feed (*Is it reading?* in the same recipe). The user's role gets **read** on every record type the feed follows, from the install: you ask the retailer's administrator for no read (a site from POS build 2.1.0.691; see *Rights for your roles, and default rows*). At uninstall its queue rows go with it |
   | `role_rights` | a right for **one of your roles** (a role with your prefix, your app's `<PREFIX> Integration` included) on **any record type**, the retailer's as well: what your service writes, or what a role of yours does in Desk | a role that is not yours is refused (*Name a role of your own (it starts with ⟨PREFIX⟩); the retailer gives their own roles rights in Role Permissions Manager.*). A site before POS build 2.1.0.691 reports the kind as unknown and skips it |
   | `records` | **default rows** the install makes if they are missing: a customer group, a loyalty plan, a value on your settings record | never written over; no document that posts, none of the till's records (*⟨type⟩ is one of the till's own records, which the till writes as it sells; the retailer makes these.*), and none of the framework's AI records: every type named *Flow …* (an agent, what starts it, a tool, a model, a skill) is refused, because a trigger acts by itself, as any user it names. For steps that run when a record changes, use `automation_flows`, which act as your app's own user; for AI, use your own service, fed by the events of `registered_applications`. A site before POS build 2.1.0.691 reports the kind as unknown and skips it |
   | `app_user_rights` | the **till rights** your app's user needs, by Retail Permission field name (`custom_mpos_check_open`, `custom_mpos_check_add`, `custom_mpos_check_read`, `custom_mpos_station_ticket`) | the install then makes that user: a Retail Permission for it with those rights only, *Is Device User*, a row for every store and a Shift Profile ([package install](../contracts/pages/package_install.md#the-apps-own-user-at-the-till)) |
   | `remote_keys` | your **remote till key** (the till calls your service) | on every store's till from the install, just before the till's last key; a store moves or hides it in the Designer (**POS Studio > Apps**). `https` only, an address you list; time to answer 3 seconds unless raised, at most 10; `send_cashier: 1` if your service reads the cashier's sign-in name; from release 27.1.0 `send_amounts: 1` if it reads what the sale comes to, and `opens_without_items: 1` if the cashier may press it with nothing on the sale ([the till key page](../contracts/pages/remote_till_key.md)) |
   | `extension_subscriptions` | your service for one extension point: `desk_action`, `page`, `check`, `capture`, `doccheck`, `fulfil`, `price` (a module's service only), `payer` or `earn` (label 1–40, `https` address you list, `timeout_seconds` at most 10: a scan or quantity-change capture at most 3, a payer or an `earn` service at most 5; a page's `page_…` settings and roles; `send_cashier` and `send_customer_contact`, if your service reads who sells or a customer's phone or email: from release 27.1.0 a new install sends them only to a service that asks); a module's service has `transport: "wasm"` and no address ([more on this](#a-certified-module-in-your-package)) | on from the install, under its one consent, for every store; from release 27.1.0 a page's till key is on the tills from the install too (on 26.12.0 the retailer ticks it in POS Studio, under Apps); a payer stays off until the retailer names its clearing mode. The install makes the secret (`<app>:sub:<key>`). Each extension point's settings are in [chapter 7](../guide/07_manifests.md) (a payer's `clearing_mode` is the retailer's, refused in a manifest) |
   | `desk_actions` | a button on a Desk record (roles, when it shows, its inputs, `send_fields`) answered by one of your `desk_action` subscriptions (`service` = its `key`) | a service the manifest does not install is refused, and so is the role `Guest` or `All` |
   | `save_rules` | a rule checked on every save of a record type, the retailer's or yours (the ten kinds and their keys: [the save rules page](../contracts/pages/save_rules.md)) | on from the install; a role rule stays off until the retailer names the role, and `"enabled": 0` keeps any rule off. No markup in the message; on a sale the product lets a rule only flag; rules run in `sequence` order; a rule may name **only a field that exists at install** (a workflow in the same manifest is made first, so a rule may read its `workflow_state`). Check refuses, mostly in the save's words, a `required_when` rule with no condition or more than three and a `derived` rule that writes a booked sale's standard field or a field a total is computed from, so you hear it before the install does |
   | `fiscal_readers` | one outside fiscal service's result on the sale: your result fields at a separate permission level, the status map, the writer role and its users | stays **switched off** until the retailer sets it up; no API key is made (the retailer makes it). The steps the retailer takes are in guide chapter 7 |
   | `extension_modules` (sandboxed modules) | a module we certified, for the check before payment or pricing, run by an `extension_subscriptions` service with `transport: "wasm"` | `manifest_version` 2; one module per partner and extension point; a module version is used once on a site, but from release 27.1.0 an app installed again puts its own version back; the fields and the rest of the rules: [chapter 7](../guide/07_manifests.md). The retailer's administrator can still add a module in Desk instead; a package is refused where the retailer already added a module of yours at that extension point |
   | `label_layouts` | the label the till prints for an item or a line of the sale: HTML, or Zebra printer commands (`zpl`) for a counter's label printer, with placeholders from a closed list ([the label layout page](../contracts/pages/label_layout.md)) | `manifest_version` 2; kind `html` or `zpl`; placeholders from the list only, no code and no scripts; also up to three of the item's fields, `{item.<fieldname>}` (each a Data, Select, Int or Check field every role reads), and one line detail, `{detail.<attribute>}`; a `zpl` template starts with `^XA`, ends with `^XZ` and draws its barcode over `{barcode}`, not `{barcode_svg}`; label stock 10 to 150 mm, 1 to 10 labels per row |
   | `list_marks` | a colored label on a row of a Desk list, when the row's values say so ([the list mark page](../contracts/pages/list_mark.md)) | `manifest_version` 2; display only |
   | `scan_sources` | a table of the retailer's unit codes that the till's scan reads ([the scan source page](../contracts/pages/scan_source.md)) | `manifest_version` 2; nothing leaves the retailer's iVendNext |
   | `needs` | the apps yours does not work without, each with its `app` and its `title`: `[{"app": "ivend_loyality", "title": "iVendNext Loyalty"}]` | from release 27.1.0; on a site without one, the administrator reads which app to add first. A site on 26.12.0 installs your app and shows one notice, so name the other app in your guide's set-up too ([chapter 7](../guide/07_manifests.md), step 4) |
   | `planning_screens` | which of your screens Desk's *Planning* page lists, each with an optional sentence that says what it is for and an optional figure from one of your number cards | from release 27.1.0; each entry names a screen and a number card of this manifest; it asks for no consent; a site on 26.12.0 installs the app and shows the administrator one notice ([build a planning tool](planning_tool.md)) |
   | `register_books` | the books of a regulated-stock register (a controlled-drug register, a liquor or duty-free book), declared as data: one **Retail Register Book** per book | `manifest_version` 2; installed on or off as each book declares; every name a book reads must exist on the site, or the install is refused; an update may add a detail slot to a book and nothing else; a book with lines is kept, switched off, at uninstall; the retailer sets up the register stores, never the manifest ([the regulated register recipe](regulated_register.md), [the register books page](../contracts/pages/register_books.md)) |
   | `field_rules` | rows on a till theme the retailer already has: a till screen, a field, and hide, relabel, require or show | no switch: a rule that requires a field applies at once, the others reach each till at its next start; `show` on `customer_create` asks for up to three of the retailer's Customer fields (an ID number, a date of birth) on the new-customer sheet and the till's customer edit ([*Field rules*](../contracts/pages/fields.md), §7e); to make one required, add a save rule |
   | `translations` | your words in a language, one entry per language ([the install page](../contracts/pages/package_install.md), *Words in a language*) | no markup that carries script |

   A retailer's receipt lines are not a kind: they are the register's *Receipt Header* and *Receipt Footer*, two text fields the retailer fills in on its register; a tax authority's QR and seal reach the receipt through fiscal readers ([the receipt page](../contracts/pages/receipt.md)).

   **Rights for your roles, and default rows.** An app with a feed needs no `role_rights` for its reads: the install gives its user's role read on every record type the feed follows, and the consent says so on one line (*Reads: Batch, POS Invoice, …*). Use `role_rights` for what goes **beyond the feed's reads** (your service writes a customer or reads another record type its handler needs, such as the Item a sale line names; a pharmacist role of yours changes a batch), and `records` for rows every retailer gets alike, made as the administrator would in Desk:

   ```json
   "role_rights": [
     {"doctype": "Customer", "role": "PP HKD Pharmacist", "rights": ["read", "write"]},
     {"doctype": "Batch", "role": "PP HKD Integration", "rights": ["read", "write"]}
   ],
   "records": [
     {"doctype": "Customer Group", "name": "PP HKD Basic",
      "values": {"customer_group_name": "PP HKD Basic", "parent_customer_group": "All Customer Groups"}},
     {"doctype": "PP HKD Settings", "values": {"plan_days": 30}}
   ]
   ```

   The install makes a role you name here if the site lacks it. A row the retailer already gave that role stays unchanged. A default row is never written over: one the retailer edited stays theirs, and the uninstall removes only a row that is unchanged and unlinked. What differs per retailer (a company, a warehouse, a walk-in customer) is not a default: it stays in your setup. The full rules, the consent lines and the update and uninstall behavior are on [the install page](../contracts/pages/package_install.md), in its sections *What the feed's user reads*, *Rights for your own roles* and *Default records*. The minimum POS build is **`2.1.0.691`**: an earlier site gives the feed's user no read and skips both kinds, so the events wait and the app's reads answer 403. Say so in your README, card and docs page ([the event feed recipe](event_feed.md), *When events wait*).

   **Everything is on from the install**, under the one consent, for every store, apart from the switches the table names. After the install, the retailer does only what is theirs to decide: give staff the roles, and fill a setting only they know.

   Each record type lists its permissions by role, including your app's integration role, so your service can read and write its records. A right a row leaves out is off. **The install makes each role** that your manifest names and the site lacks, with no one in it. A role named with your prefix (`ACME BINS Stock Clerk`) belongs to your app, and goes when no installed app uses it; any other name (*PO Approver*) is the retailer's from then on and stays at uninstall. The install uses a role the retailer already has without changing it. The retailer's administrator gives each role to the right people, so never tell a retailer to *create* a role the install makes. Every record type your app makes also gives System Manager every right, unless your manifest gives System Manager a separate row at level 0. `Guest` and `All` are refused.

   **What leaves the retailer's iVendNext.** Nothing leaves that the retailer did not grant. A partner sees a retailer's data only through what the retailer grants: the integration key's permissions, the event feed, the remote till key's fixed context. A manifest cannot open another channel:
   - a **webhook** sends only its fixed, thin body (record type, name, event, time); the service reads the record with its key;
   - a **print format** loads nothing from outside the retailer's iVendNext (an image address can carry data out, so embed images as files or `data:` URIs);
   - a **notification** goes to a role, or to the address in a field of the record (a customer's too, if the field has one), and the consent shows which. It never goes to an address the manifest names.

   Templates that read other retailer data (a receipt reading the company's tax number) are allowed where the output stays with the retailer's staff.

   **Where does each thing go?** The manifest, the retailer's administrator, a setup script or CitiXsys: [What goes where](../guide/07_manifests.md#what-goes-where).

3. **Check it yourself** before anyone installs it:

   ```bash
   ivn check
   ```

   Every refusal names the element and the reason, for example *"REFUSED webhooks[0] (PP BLN Hook): a webhook calls an address the manifest lists in allowed_urls: the consent shows the shop each one"*.

4. **Install.** On your sandbox, `ivn try` installs it in one press (`--site <address>` for another site, where its administrator installs it from the shelf key Try shows, in **App library**): it asks no key, no plan, no card and no questions. For a customer, `ivn publish --to <site>` puts it on their shelf and prints the message to send their administrator ([Publish your app](../site/pages/publish.md)). The **retailer's administrator** installs your app from **App library** in Desk: from a private shelf they first press **Open your shelf** and paste the key you sent; then **Install**, read the summary, tick **I agree** (the screen's label), **Install**. The **Retail Extension Package** screen (paste, **Check**, **Consent and install**) does the same manually. Our code writes the summary from the manifest itself, never from your description of it, and it lists everything your manifest makes or switches on, every outside address, and each print format as a template that runs on the server when printed, able to read, change and send the retailer's data. The install runs as a background task: *Queued → Installing → Installed*. An app CitiXsys hosts receives its secrets when the site connects to it; for an app you host, each secret (a webhook's, a service's) is shown once to whoever installed, and can be read again on its record. **Before each part works** lists only what the retailer still decides.

   **A sample's address is not yours.** A kit sample's manifest names a placeholder address for its service, in `allowed_urls`, its webhooks, its services and its till keys. An app CitiXsys hosts gets a separate address when you publish. On your server, replace it with your service's address, everywhere it appears in the manifest.

   The site checks the manifest again, at the check and again when the job runs. It refuses names another app has and a record type the site lacks. Then it creates everything, and records each element in an **install record** as it goes. If anything fails half-way, it removes what it made and shows **Failed** with the reason.

5. **Use your records** over the record API, like any other type (`recipes/connected_app.md`). The bins service writes `PP BLN Item In Bin` with its movement rows, and the "Where is it?" till key reads it. In Desk:

   ![the workspace](../samples/s2_bins/screenshots/01_workspace.png)

   *The workspace the manifest installs.*

   ![the bins](../samples/s2_bins/screenshots/02_bins.png)

   *The bins, each on its aisle.*

   ![what is in each bin](../samples/s2_bins/screenshots/03_what_is_in_each_bin.png)

   *What is in each bin, kept up to date by the service.*

6. **Update: bring a higher version.** Each `ivn try` is a new version, and `ivn publish` sends it. Before the consent, the screen shows what changes from the installed version. An update adds what is new and changes in place what may change; it removes nothing (a dropped webhook, notification, workflow, sale detail or service is switched off and goes at uninstall). From release 27.1.0 it also adds an automation flow that the site left out (a site on 26.12.0 installs an app without its flow), and gives the app's own user and the heading of its menu the new title, unless the administrator changed them. An update **keeps each rule's switch**, and a service the customer stopped stays stopped.

   **What an update does to your fields**, from release 27.1.0:
   - a property that the installed version gave a record type or a field, and the new version leaves out, goes back to its default, unless the site changed it since. A field keeps its permission level, its length and its place (`insert_after`) when you leave them out;
   - what a Desk button asks and where it sits (`confirm_text`, `group`, `conditions`, `inputs`) and a page's settings (`page_send_user`, `page_route`) go when you leave them out;
   - your record type's form follows the order of your manifest, as on a new install;
   - `allow_import` on a record type reaches the site. On release 26.12.0 it does not, and an update that adds it with an *import* right stops;
   - a number keeps its decimals: a lower `precision` or `length` on a `Float`, `Currency` or `Percent` field is not taken, because it would round every value already stored. A higher one is. A new install takes both;
   - the fields you add to the retailer's records go in first, so a field of yours may fetch (`fetch_from`) from a field that the same version adds. A record made before the update takes the value at its next save.

   **What stays the retailer's**, from release 27.1.0: the tick *May ask for a manager's approval* on your check; the roles on a Desk button and the recipients of a notification, once the retailer changed them (your new ones do not land there); and the rights on your record types that the retailer changed.

   **Your own record type's rights** reach the site's copy of them too, from release 27.1.0. A site has such a copy once your app has an event feed, a flow or a `role_rights` row on that type, or the retailer changed its rights. Before that release, a right that a later version added never reached it, and the update to 27.1.0 does not mend it. If a customer's staff, or your app's own user, are refused on your records after an update, ask the administrator to open **Role Permissions Manager**, choose your record type, press **Restore Original Permissions**, and tick again what they had changed there, and any right your app's role has from `role_rights`, an event feed or a flow.

   On release 26.12.0 an update that changes your check in any way, its label too, clears *May ask for a manager's approval* and says nothing. One that changes a Desk button or a notification writes your roles or recipients over the retailer's. After such an update, ask the administrator to look at these and set them again. That release also keeps a property you left out, keeps the form's old order with new fields at the end, and cannot fetch from a field the same version adds. If your customers still run it, write the default out (`"in_list_view": 0`, `"confirm_text": ""`).

   A lower or equal version, a dropped or renamed record type or field, a field changing type, or a change to a kind that cannot change in place (a number card, a chart, a dashboard, list settings, a naming rule, a Connections link, an event feed, a fiscal reader, a sale detail) is refused: ship it under a new name. From release 27.1.0 two keys of these may change: a number card's `label` and a sale detail's `print_on_receipt`. On 26.12.0 an update that adds either is refused, so [keep them for sites on 27.1.0](../guide/07_manifests.md#keys-from-release-2710). The earlier version's record shows **Superseded**. To go back, `ivn rollback <version>` publishes an earlier version's content as a new, higher version.

   **An update writes no copy of your records**, from release 27.1.0. It leaves them where they are, however many they are. On release 26.12.0 each update first writes them all to a private file on the package, and stops when that file is larger than the site's *Max File Size (MB)* in System Settings: 25 MB unless somebody set it. If your app keeps many records and your customers still run 26.12.0, ask the administrator to raise that setting before the update.

   **Export, then uninstall.** From release 27.1.0 the export may be larger than *Max File Size (MB)*; on 26.12.0 that limit stops the uninstall too. *Export and uninstall* on the installed version's record first writes every record of your types, with their child rows, and the values of the fields you added to the retailer's records, to a private file on the package, then uninstalls.

   From release 27.1.0 an app with any number of records can be removed. If somebody saves one of its records during the removal, that record type and those not yet removed stay, and the package says so. **Finish** then writes what they hold to a second file and removes them. Both files are among the package's attachments: keep both. On release 26.12.0 a record saved after the export was written is removed and is in no file, so remove the app there when nobody uses it.

   **An app that was removed can be installed again at the same version.** iVendNext may have changed the words of the summary since the first consent. From release 27.1.0 the administrator then reads today's words and agrees again; you need not publish a higher version for it. On 26.12.0 the site may ask for one.

7. **Uninstall.** Nothing is left behind. The installer removes everything the install record lists (and that a consented version of your manifest made), newest first: webhooks, workspace, print format, property setters, fields, record types and the module. It also:
   - **drops your tables** and the columns your fields added. iVendNext's standard delete of a custom record type keeps its table and rows, and its delete of a custom field keeps the column and its values. With the drops, the site's schema after the uninstall equals the schema before the install, kind by kind;
   - removes what **the retailer** did to your types after install (a field added in Customize Form, a role-permission edit, a default print format), so a later install does not inherit a field whose column is gone.

   Two cases it handles in the open. **A sale detail in use** is kept, switched off, when booked sales already use it, since a booked sale must keep its detail; a reinstall switches it back on. **If any element cannot be removed,** the uninstall says so (it does not report success); **Finish** on the package completes it. Finish also takes back an install task that was stopped half-way.
   **Comments and version history** on your records are removed with them; the export keeps them with the records, so the export is where they are kept. **Attachments** are kept, as private or public as they were, among the package record's attachments (the export's `files` names the record each was on), and the to-dos, bell notifications and shares that pointed at your records are deleted with the records (from release 27.1.0; before it, attachments stayed as files no longer linked to a record).

8. **Reinstall cleanly.** A reinstall gives exactly the first install's schema. None of the old data comes back.

## Adding details to a sale

Your app needs to keep something on a sale: a delivery slot, a prescription number, a tax authority's answer. The sale is the record every app and every retailer change wants a field on, and its row has a fixed amount of room, shared by all of them. On a busy site there is room for only a few more short fields. So choose where to keep the detail, in this order:

1. **Your record type,** linked to the sale (a `Link` field to POS Invoice on your record). It has separate room, your app owns it, and it can keep as many details as you need. Best for anything with more than two or three values, or anything your service writes after the sale.
2. **A sale detail** (`sale_attributes`): a short value, up to 140 characters, that the cashier or a till key fills on the sale. It takes no room on the sale's row. Best for one or two short values captured at the till.
3. **A field on the sale** (`custom_fields` on POS Invoice), only when the detail must sit on the sale itself, for example a fiscal reader's result. Declare it **`Small Text`** unless something lists, filters or searches by it: a `Small Text` field takes 10 bytes of the row, a `Data`, `Link` or `Select` field 562.

**What happens when the fields do not fit.** The install measures each record your manifest adds fields to, and each record type it brings, before it makes anything, on a first install and on an update. The install refuses fields that would not fit, in one line, for example:

> custom_fields[0] (POS Invoice): POS Invoice has 5,117 bytes of room left on this site (about 9 more Data, Link or Select fields), and this app's fields need 6,744 (the widest: pp_xyz_slot, pp_xyz_ref, pp_xyz_note). A record's row holds at most 65,535 bytes, shared by every app and the shop's own fields: put them in your app's own record type; a sale detail (sale_attributes) for a short value, up to 140 characters, captured on the sale; or use Small Text for text nothing searches, which uses almost no room

Nothing is made, so the retailer's administrator can install a corrected version straight away. A rarer database error (*Row size too large*) stops the install, which takes back what it made, that field included, and says why.

**Technical notes.** The room differs per site: it depends on the other apps installed and the retailer's fields, so a manifest that installs on your sandbox may not fit a busy retailer's site. Your record types have the same limit per row, so a record type with very many long fields is refused the same way; split it, or use a child table. An update counts only what it adds or widens: a field already installed is already counted.

## A field only named roles read or change

A field your manifest adds may carry `write_roles` (the roles that change it, and so read it too) and `read_roles` (the roles that read it; left out, every role that reads the record type):

```json
{"dt": "Customer", "fieldname": "acme_rxc_id_number", "label": "National or residence ID", "fieldtype": "Data",
 "insert_after": "customer_name", "write_roles": ["ACME RXC Pharmacist"], "read_roles": ["ACME RXC Pharmacist", "ACME RXC Records Officer"]}
```

- **Use few role sets** for your limited fields: the installer gives each set of roles a separate permission level, and a record type has nine.
- **An update may add a limited field,** but may not change the roles of one already installed.
- **Who else reads such a field** (System Manager, the till, a print): [chapter 7](../guide/07_manifests.md), *A field only named roles read or change*.

## A print under the letter head

A Jinja print places the retailer's letter head itself; only Desk's standard layout adds it. The site draws the letter head first and hands your template the finished text.

A site made new on release 26.12.0 starts with a default letter head, *Company Letterhead - Grey*. It prints the record's `company`, and the name of its record type. Two things go wrong on a record of your own:

- a record with no `company` field prints **None**;
- the record type prints as you named it, for example *PP DON Donation*.

A site moved from the version before has no default letter head unless somebody set one, so you may not see this there. Put these lines at the top of the print (S57, on one line in its manifest):

```jinja
{% if letter_head and not no_letterhead %}
{% set firm = "" %}{% if ">None<" in letter_head %}{% set firms = ivn_rows("Company", fields=["name"], limit=2) %}{% set firm = firms[0].name if firms|length == 1 else (ivn_value("Warehouse", name=doc.store, field="company") if doc.store else "") %}{% endif %}
<div class="letter-head">{{ letter_head|replace(">None<", ">" ~ (firm or "")|e ~ "<")|replace(">" ~ doc.doctype ~ "<", "><") }}</div>{% endif %}
```

- **The company:** the only one that the reader may see, else the one that the record's store belongs to. Where neither answers, the place stays empty: a mail sent from the queue, or a chain of several companies and a reader with no right to stores.
- **Only its name is filled in.** The standard letter head looks up the logo, the website, the e-mail and the phone by the record's `company`, so they stay out. A retailer who wants them on this print makes a letter head that holds them.
- **The record type's name** is left out. Give the print a title of its own.
- **A letter head of the retailer's own** prints as they made it, less the record type's name. In a copy of the standard one, the picture and the words they put in stay.

If your record type has a `company` field that is always filled, one replacement is enough (S61): `{{ letter_head|replace(">" ~ doc.doctype ~ "<", "><") }}`.

## A certified module in your package

A package may carry a module our certify service signed, for the check before payment or for pricing ([the Wasm kit](../tools/wasm_kit/README.md)):

1. **Have the module certified.** Build it with the kit's meters; our review team signs its SHA-256 for one extension point and one version.
2. **Declare it** in `extension_modules` (manifest version 2): `key` (lower-case letters, digits and underscores), `point`, `version` (a whole number from 1), `metered: true`, `sha256` and `certificate` (from the certificate file) and `wasm` (the module's bytes in base64, at most 256 KB).
3. **Declare its service** in `extension_subscriptions`: the same `point`, `transport: "wasm"` and `module` naming the module's `key`, with no address and no secret. Pricing takes a module only.

   ```json
   "extension_modules": [{"key": "member_price", "point": "price", "version": 1, "metered": true,
                          "sha256": "…", "certificate": "…", "wasm": "…"}],
   "extension_subscriptions": [{"key": "price", "point": "price", "label": "Member price",
                                "transport": "wasm", "module": "member_price"}]
   ```

4. **Install it** like any package: only the service has a switch, and a pricing service's limit starts at 0 until the retailer raises it. A module **version is used once** on a site: a fix needs a higher module version, certified again. Installing the app again after an uninstall puts the same version back, from release 27.1.0; on 26.12.0 it needs a higher one too.

- **What the install refuses:** a module our certify service did not sign, or one iVendNext has recalled.
- **The recall.** iVendNext can recall one certified module by its SHA-256, in a POS release: from each retailer's next deploy of that release the module is refused where it is added or installed, the server stops running it, and the extension point takes its declared down answer on every till. A till that stays offline runs the module it has until it next reads a snapshot.
- **Size:** the App library serves a manifest of at most 256 KB, so a library app's module stays near 190 KB.

## What a retailer reads: the card and the guide

A manifest has two readers: the installer, which checks it, and the **people in the retailer's iVendNext**, who decide whether to install the app and what to do next. So write the card and the guide for the retailer's owner or manager, in a retailer's words, not for a developer.

### 1. The card: what the app does

The card is `app.json`'s `card`. `ivn publish --public` asks you once for what the card is missing:

```json
"card": {
  "title": "Bin locations",
  "summary": "Mark where each item sits in a store, by aisle and bin.",
  "what": ["Staff record each aisle and bin and what is in it.", "Each item can have a default bin."],
  "pictures": ["screenshots/01_workspace.png"],
  "industries": ["distribution-and-warehousing", "hardware-and-diy"],
  "price": "free",
  "guide": "https://github.com/acme/acme-bins#readme"
}
```

- **`price`** is `free`, or `key`: retailers ask you for a key.
- **`industries`** names where the app is especially used; the App library lists the app on each one's page.
- **Do not ask the retailer to create roles.** The install makes them: say which roles the install adds, and that a person gives them to staff.
- **Say what leaves the retailer's iVendNext**, from the manifest. If your manifest has an outside address (`allowed_urls`), webhooks, till keys, event feeds, services, print formats or label layouts, or an outside service that signs in to read and write, say what it sends or runs outside; do not say *nothing leaves your iVendNext*.

### 2. The guide

Your page or report registers its help too, with `ivendnext_mpos.v1.help_link("query-report/<report>", [{label, url}])`, and opens a page with `ivendnext_mpos.v1.open_help(url)`, each guarded by `window.ivendnext_mpos && ivendnext_mpos.v1`. The guide link may be any https page; your repository's README is enough. A retailer finds its way fastest with five headings, in a retailer's words:

1. **What it does**: two or three sentences, and who uses it.
2. **What you set up first**: numbered; each step names the Desk screen by the name a retailer searches for.
3. **Where it shows**: Desk, the till, POS Studio, print layouts.
4. **What leaves your iVendNext**: taken from your manifest: outside addresses, till keys, webhooks, services, event feeds, print and label layouts. *Nothing* only when the manifest names nothing.
5. **How to remove it**: from the app's **Details**, **Export and uninstall**, and what is kept.

**A standard role can hold less on a new site.** A site made new on release 26.12.0 lacks some rights that a site upgraded to it has. *Sales User* and *Sales Manager* have none on *POS Invoice* and *Mode of Payment*. *Stock Manager* has none on *Warehouse*. Only *Stock User*, *Stock Manager*, *Item Manager* and *Retail Cashier* read *UOM*. When such a person fills in a Link to one of these, the form says *Insufficient Permission*; the same Link as a box above a list finds nothing and says nothing. So:

- Try your app's screens as each role on a site made new, not only on one that was upgraded.
- In the guide's setup, name a role that has the right: *Stock User* beside *Stock Manager*, for example.
- Or keep the document's number in a plain text field as well, and put the box on that field ([extended warranties](extended_warranties.md)).

## What is refused, and why

An app may do anything the retailer's administrator can do in Desk. The install refuses only what would:

- book a wrong money, tax, stock or fiscal figure;
- stop the till saving a sale, the day's close or a new customer at the counter;
- send the retailer's data somewhere the consent does not show;
- let someone act as someone else, code running in the retailer's saves or in a viewer's browser included.

Every refusal, with the reason for it, is on [What an app may not do](../contracts/pages/what_an_app_may_not_do.md). iVendNext checks everything else when the install saves it, in its words.

## When your service is down, and when the till is offline

A manifest runs no code itself, and the rules of this recipe keep anything it declares out of the till's saves, so it cannot stop a sale. Its webhooks behave as every webhook does (`recipes/webhook_receiver.md`): three tries, then your reconciliation pull. A till key that reads your records is online-only: on an offline till it is dimmed.

## What we would like to improve

- A till key declared from data, so a manifest can ship one with no code (the remote key covers keys answered by your server).

## Technical notes

### What was proven where

- The recipe's install, export, uninstall and reinstall were proven on our test bench with a manifest carrying every kind but the remote till key (`tools/manifest/tests/fixtures/full_v2_ok.json`).
- `extension_modules`: not walked with this recipe.
- Screenshots in step 5: our test bench; frame: Desk, 1440 wide.
- Export, **on the bench:** the export had the bin, its item record with its movement, and the Item field's value.
- Uninstall, **measured on the bench:** with those drops switched off, both tables and the column were still there; with them on, the site's schema after the uninstall equals the schema before the install, kind by kind. The retailer's changes to your types: measured, all three swept, schema diff empty.
- The kept sale detail and the failed removal: both were measured by forcing the failure on the bench.
- Reinstall: on the bench a reinstall gave exactly the first install's schema, and none of the old data came back: no bin records, no old Item value.
- A custom block on a workspace (measured: such a block ran as the administrator).
- Offline: a till key that reads your records is online-only (on an offline till it is dimmed, as the till's documentation says; not run here).

### Tests

- `python3 -m unittest discover -s tools/manifest/tests -p 'test_manifest_check.py'`: your manifest and the refusals, without a running iVendNext; `test_allowbydefault.py` and `test_site_rules.py` in the same folder test what is allowed and the install's four extra refusals.
