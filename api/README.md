# The generic kit — an API description and a request collection

Build against iVendNext **from your own server, in any language**. This folder describes the calls the samples make and gives you each one as a request you can read and send. No client library is needed.

**When to use it:** your service reads or writes a retailer's sales, items, customers or stock over the API.

| | File | What it gives you |
|---|---|---|
| **API description** | `openapi.yaml` (OpenAPI 3.1, hand-written) | the calls the samples make: sales, items, customers, warehouses, serial numbers and their bundles, stock movements (create and book), comments |
| **Request collection** | `collection/NN_*.http` + `collection/run.sh` | every one of those calls, as plain HTTP files a person can read and any tool can send. `run.sh` sends them with `curl` and checks them with `jq` alone: no client library |
| **Webhook recipe** | `../recipes/webhook_receiver.md` | how to receive iVendNext's signed webhooks safely |

## Steps

1. **Before the first run, make sure iVendNext has the item `PP-WRC-PHONE`**, a stock item with serial numbers. Files 05 and 06 receive it, and six more files read what those two made, so without it eight files fail (*PP-WRC-PHONE is not a stock Item*). The integration user may not make items, so make it once with your administrator's key:

   ```bash
   curl -s -X POST "https://<your-sandbox-site>/api/resource/Item" -H "Authorization: token <admin key>:<admin secret>" \
     -H "Content-Type: application/json" \
     -d '{"item_code": "PP-WRC-PHONE", "item_name": "PP Warranty Phone", "item_group": "All Item Groups",
          "stock_uom": "Nos", "is_stock_item": 1, "has_serial_no": 1}'
   ```

   Or in Desk: Item → New, code `PP-WRC-PHONE`, *Maintain Stock* and *Has Serial No* ticked.

2. Send every call in the collection to your sandbox site:

   ```bash
   BASE=https://<your-sandbox-site> KEY=<api key> SECRET=<api secret> bash api/collection/run.sh
   ```

3. Optional: check that the API description is valid.

   ```bash
   bash api/validate.sh
   ```

   `validate.sh` needs a local venv: `python3 -m venv .venv && .venv/bin/pip install openapi-spec-validator==0.7.1 pyyaml`. Never install it globally.

## Things you must know

- Calls other than records go to `/api/method/ivendnext_mpos.api.v1.<name>`: the engine's own functions under iVendNext names, with the same checks and answers (from POS version 2.1.0.667, also the POS app's own open-check calls, and from 2.1.0.669 its station-ticket and item-availability calls). The names: `scan_barcode` · `get_item_details` · `price_check` (both in one call) · `apply_workflow` · `submit` · `bulk_update` · `get_count` · `get_password` · `get_docinfo` · `add_comment` · `generate_keys` · `get_logged_user` · `get_versions` · `get_role_permissions` · `add_role_permission` · `update_role_permission` · `reset_role_permissions` · and, from POS build 2.0.0.654: `run_report` · `prepare_report` · `get_gift_card_status` · `material_request_to_stock_entry` · `sales_order_to_delivery_note` · `sales_order_to_sales_invoice` · `get_batch_qty`; from POS version 2.1.0.666: `payer_coverage` · `payer_bill_back`; from POS version 2.1.0.667, the open check's: `check_open` · `check_add_lines` · `check_change_line` · `check_remove_line` · `check_move` · `check_move_lines` · `check_merge` · `check_split_line` · `check_transfer_server` · `check_edit` · `check_close` · `check_mark_sent` · `check_void_line` · `check_comp_line` · `check_get` · `floor_status` · `check_preview`, and a till's own: `check_claim` · `check_release` · `check_note_pending` · `check_clear_pending` · `check_break_claim` · `check_print`; from POS version 2.1.0.669, the station ticket's: `station_tickets` · `station_ticket_move` · `item_availability` · `set_item_availability`; from POS version 2.1.0.675: `sales_order_to_kitchen` · `item_names`; from POS build 2.1.0.697: `item_prices`; from POS build 2.1.0.782, on v16 sites: `assistant`; from POS build 2.1.0.800: `brief_store_day` · `brief_returns` · `brief_expenses` · `brief_open_checks` · `brief_running_out` · `brief_price_gaps` · `brief_promotions` · `brief_returns_by_supplier` · `brief_stores_compared` · `brief_table_service` · `brief_gift_cards` · `brief_loyalty` · `brief_layaway` · `brief_connectors` · `brief_fiscal` · `brief_sections` · `promotion_conflicts` · `replenishment_draft`. A call you need that has no name here: read and write records through `/api/resource/…`, or ask for the call with a *Recipe or document gap* form (`feedback/`).
- **The seven names added at POS build 2.0.0.654**, each the engine's own function with the rights iVendNext gives it:
  - `run_report`: run one of the retailer's reports by name, with filters, as Desk runs it. ⚠ On the v15 release customers run, a caller who names another `user` reads **as that user** (a v16 site ignores the `user` argument), and a prepared report's named run is read whole by its record name: [`recipes/shop_reports.md`](../recipes/shop_reports.md).
  - `prepare_report`: queue a background run of a prepared report; it answers the run's record name. ⚠ It checks no right: any signed-in user may queue any report and read its output, filtered only by their own User Permissions (the same recipe).
  - `get_gift_card_status`: a gift card's status as the till reads it (its balance, whether it has expired, whether a payment has used it).
  - `material_request_to_stock_entry`, `sales_order_to_delivery_note`, `sales_order_to_sales_invoice`: an unsaved document built from its submitted source, as Desk's *Create* menu builds it; you save it as a record (`POST /api/resource/…`).
  - `get_batch_qty`: a batch's quantity in a store, or, given an item and a store, that store's batches of the item with stock.
- **The two names added at POS version 2.1.0.666**, the payer's ([the payer page](../contracts/pages/payer.md) §4c and §4d; chapter 9):
  - `payer_coverage` (POST): with `doctype` and `name` of a saved draft Sales Invoice, the customer's covers, each with a `ticket`; with a cover's ticket in `cover`, asks your payer service what it pays and seals its answer into the invoice. A till sale's payer is asked at the till, never here.
  - `payer_bill_back` (POST): with `sale`, `claim_ref`, `amount` (in the company's currency) and `reason`, bills a claim the payer rejected back to the customer and answers `{"journal": "<name>"}`. The same sale, claim, reason and amount answer the journal booked the first time. It needs a user who may submit a journal, or the role the payer service names.
- **The 23 names added at POS version 2.1.0.667**, the open check's ([the open check page](../contracts/pages/open_check.md); chapter 9). Every one is `POST` (the three reads, `check_get`, `floor_status` and `check_preview`, take `GET` too), and each asks its own right (the page's §2 table names it), which the retailer grants in a Retail Permission linked to your app's user:
  - **17 your app may call:** `check_open` (open a check at a place, or a tab or pre-order by its label), `check_add_lines`, `check_change_line`, `check_remove_line`, `check_move`, `check_move_lines`, `check_merge`, `check_split_line`, `check_transfer_server`, `check_edit`, `check_close` (an empty check), `check_mark_sent` (to the kitchen), `check_void_line` (a line the kitchen has) and `check_comp_line` (any line; for either, a manager's sign-in sent by your app is refused), `check_get`, `floor_status` (the store's sections, places and tabs) and `check_preview` (the shop's price of the open lines, never stored). Ask the retailer only for *open a check*, *add to a check* and *see the checks*: the rest are a person's decisions. Your app's user needs the store and one register there on its user record; `pos_profile` is that register.
  - **6 a till's own, refused to your app whatever it is granted:** `check_claim`, `check_release`, `check_note_pending`, `check_clear_pending`, `check_break_claim` (paying a check) and `check_print` (the printed check).
  - Every write carries `key`, a fresh random value per press of your button (a retry re-sends the same key and the same arguments); a change carries the `version` you last read. A line with a `rate`, `price`, `amount` or `discount`, or a `concession_note`, is refused: the shop prices a check only when the table pays it at a till.
  - The check's records are written only through these calls: `/api/resource/…` on them is refused (`WrittenOutsideDoorError`).
- **The four names added at POS version 2.1.0.669**, the station ticket's ([the station ticket page](../contracts/pages/station_ticket.md); chapter 9), the POS app's own calls for a kitchen screen:
  - `station_tickets` (`GET` or `POST`): with `store` and, optionally, `station`, that station's board now (every station's when none is named): every ticket sent in the last 12 hours that is not bumped, and those bumped in the last 30 minutes, oldest first. It asks *May Work a Kitchen Screen* in the Retail Permission linked to your app's user, and is fenced to that user's stores.
  - `station_ticket_move` (`POST`): with `store`, `kitchen_order`, `ticket` and `state`, moves one ticket one step (`new` to `started` to `ready` to `bumped`); the same step again answers `"already": true`, and a skip or a step back is refused. The same right and fence.
  - `item_availability` (`GET` or `POST`, with `warehouse` and, optionally, `item_code`) and `set_item_availability` (`POST`, with `item_code`, `warehouse` and what changes: `sold_out`, `sold_out_until`, `available_from`, `available_to`; one left out keeps its value): read, and mark, an item sold out at one store (until a time or until cleared) or the hours it is sold. ⚠ They answer to the item-availability rights (read or write on Retail Item Availability), and a mark keeps to your user's stores: give your app's user its store rows (a user with none is head office and marks every store).
- **The name added at POS build 2.1.0.697**, the POS app's own call for a page that prices a whole menu: `item_prices` (`GET` or `POST`, with `pos_profile` and `items`, 1 to 500 item codes): many items' list prices in one read, `{pos_profile, price_list, currency, items: [{item_code, price_list_rate}]}`, in the order asked. It reads the register's price list and the store's walk-in at the item's default selling unit: no pricing rule, no lot, no quantity break, and no price row is written. An item the list holds no price for answers 0; an item that does not exist, or that the caller may not read, is left out. The right is *Read* on *Item*.
- **The name added at POS build 2.1.0.782**, on v16 sites only: `assistant` is the address of the assistant connection, the open assistant protocol (MCP) a person's own AI assistant uses to work as that person, with that person's rights. It is off until the retailer's administrator switches it on in the App library, names the one assistant app let in and the roles that may connect, and allows changes or keeps it read only; every call is recorded in the API Request Log.
- **The 18 names added at POS build 2.1.0.800**, the role briefs' sections, reads for five roles (store manager, buyer, owner, finance and admin), each run as the person who calls it, with the caller's rights on the records and reports it reads (`GET` or `POST`; `replenishment_draft` takes `POST` only). Each of the fifteen `brief_*` sections answers `section`, `title` and `applies` and, where `applies` is true, `rows`; `totals`, `link` and `note` come where the section has them (`applies` is false where the site does not use what it reads: table service, loyalty, layaway). A section may add lists beside `rows`: `tills_short_or_over` (`brief_store_day`), `by_item` and `by_cashier` (`brief_returns`), `cash_out` (`brief_expenses`), `below_cost` and `per_store` (`brief_price_gaps`), `expiring` (`brief_gift_cards`):
  - **The day** (`day`, default yesterday; `store`, a warehouse, default every store you may read): `brief_store_day` (sales, refunds, tax and cash per store, and each till that closed short or over), `brief_returns` (by reason, item and cashier), `brief_expenses` (store expenses and cash taken out of the tills), `brief_open_checks` (`store`; checks still open, with when each was opened), `brief_table_service` (checks paid, covers, tips, voids and comps).
  - **Buying:** `brief_running_out` (`cover_days`, `top`: best sellers that will run out, with other stores' stock), `brief_price_gaps` (`store`, `limit`: items in stock with no price, or priced below cost), `brief_promotions` (`days`: how each promotion did), `brief_returns_by_supplier` (`days`).
  - **The owner and finance:** `brief_stores_compared` (`days`), `brief_gift_cards` (`store`, `within_days`: balances owed, cards expiring, breakage), `brief_loyalty` (`company`, `store`, `from_date`, `to_date`: points owed and what moved them), `brief_layaway` (`store`, `within_days`: installments past due and due soon).
  - **The admin:** `brief_connectors` (one line per connector, with a link to the Integrations Hub), `brief_fiscal` (`days`, `store`: sales whose tax receipt is still waiting or failed).
  - `brief_sections` (`brief`: `morning`, `buyer`, `owner`, `finance` or `admin`; none for all five) lists a brief's sections and what each takes (`{briefs: {<brief>: [{method, what}]}}`). `promotion_conflicts` (`promotion`) reads a promotion's overlaps with other active promotions, which one the till applies first, the sale-wide discounts that stack on it and the lines it would sell below cost (`{promotion, description, active, window, overlaps, stacks, below_cost, link, order_link}`; `below_cost` is `null` where the caller may not read stock costs).
  - `replenishment_draft` (`store`, optional; `POST`) **writes**: one draft purchase Material Request per store for today from the items' reorder levels, never submitted, with the caller's create right on Material Request. It answers `{skipped, drafts}`, with `day` and each draft's `{store, draft, new, lines, link}` when it drafts (`new` is false where the store's open draft was kept; `stores_not_yours` names the stores the caller may not draft for), and `skipped` true with a `note` where the site already raises its reorders by itself (Stock Settings).
  - The assistant connection's read-only mode (v16) also runs `brief_sections`, the fifteen sections and `promotion_conflicts`, never `replenishment_draft`.
- **A till sale at a POS Profile with a partner's check in scope** (from POS version 2.1.0.666): `submit` refuses a POS Invoice there, as every door but the till's own does, until the check holds (*"This sale needs a partner's check before it is paid. Ring it up on a till."*, chapter 9). Book such a sale from a till.
- Authentication is `Authorization: token <key>:<secret>`. A missing key gets `403`, and a wrong one `401`.
- To book a stock movement in one call, send `docstatus: 1`. Send `purpose` as well as `stock_entry_type`: over the API the purpose is not derived. The two-step form (a draft, then `POST /api/v2/document/Stock Entry/<name>/method/submit/`) also works.
- Booking serialised stock creates the serial numbers and their bundle, so the integration role needs create rights on both.
- **A lot that may not leave the shop** (from POS version 2.1.0.666): a Stock Entry, Delivery Note, stock-moving Sales Invoice or POS Invoice you create that takes a recalled lot, an expired one, or one from a quarantine store (*Is Rejected Warehouse*) out of its store is refused at the booking, with the row, the lot and the reason; a Material Issue, a move into a quarantine store and a return to the supplier are let through (chapter 9). From POS build 2.1.0.786 this also holds for a paid POS Invoice you send through `submit`, `bulk_update` or `apply_workflow`; only the till's Pay is treated as the till.
- **A register book's line** (from POS version 2.1.0): a receipt, stock entry or other stock document you submit for an item a register book takes is refused when it leaves a column the book requires empty or takes the book's balance below zero (chapter 7); a background job's post is flagged instead.
- A sale line's serial numbers are in its **Serial and Batch Bundle** (`items[].serial_and_batch_bundle` → `entries[].serial_no`). The line's `serial_no` text is the fallback.
- No client library is needed. One generated from `openapi.yaml` is optional, and the samples do not need one.

## Technical notes

- The facts under *Things you must know* were measured on our test bench.
- `openapi.yaml` validates (`validate.sh`, with two canaries).
