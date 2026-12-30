# A partner page: your screen inside iVendNext

![A partner page on the till and in Desk](../samples/s17_partner_page/screenshots/s17_flow.gif)

*A cashier presses **Deliveries** on a sale; the partner's order board opens over the sale; when the cashier applies the till's confirm sheet, the delivery number is on it.*

A partner page is a screen that your server serves and that iVendNext shows inside its frame. Examples are a delivery partner's order board on the till, a console in Desk, or a driver's stops on their own phone. Use it when your work needs **a separate screen** beside the retailer's screens. **Reference implementation:** `samples/s17_partner_page/`, an order board.

**How it differs** from an app inside the retailer's iVendNext: nothing of yours runs inside the retailer's iVendNext. Your page stays on **your** server and iVendNext frames it. On the till (counter and tablet) it is a sheet over the sale, in Desk it is a page for a record, and at a short address of its own (`/delivery`) it fills the phone of a person who never opens the Desk. The frame keeps your page on its origin (your server's address), so it cannot read iVendNext's screen, session or storage. The till on a phone shows no app keys, so no page either.

## Steps

1. **Declare the page in your manifest**, with what it may answer on the till and who may open it in Desk:

   ```json
   "allowed_urls": ["https://your.server/board/"],
   "sale_attributes": [{"name": "PP PGE Delivery Order"}],
   "extension_subscriptions": [{"key": "board", "point": "page", "label": "Deliveries",
     "endpoint_url": "https://your.server/board/", "page_placement": "Till key and Desk page",
     "page_roles": ["Desk User"], "page_send_user": 0, "page_send_sale": 1,
     "page_returns_message": 1, "page_returns_sale_attributes": 1, "page_height": 45}]
   ```

   Ask only for what your page uses: the consent text is built from these settings.
   - `page_send_user` sends the viewer's login (personal data). S17 does not need it, so it leaves it at 0.
   - `page_send_sale` sends the sale as the till has it. That **includes the cashier's login** (`operator`) and **the customer's id**, which are personal data too. Send it only if your page uses the sale.

   **Look like the till.** The context carries the till's design tokens (`theme.vars`: background, card, ink, muted text, lines, accent, corner radius, text scale). Design tokens are the named colors and sizes the till draws with. Draw with them the way the till's sheets do: the till's type, a bold title, muted detail rows, one full-width button in the accent, and a `page_height` that fits what you show (S17 asks for 45, a share of the screen's height on the counter; a tablet shows a page full height). S17's `board.html` is the pattern. Or load the design kit (`kit/design/`) and call `ivnKit.applyTheme(theme)`: it maps these names onto the kit's tokens (card → surface, ink → text, muted → text-muted, line → border, accent → primary).

   Your page must be on **your host**: at install, iVendNext refuses a page on the retailer's site address.

2. **What the retailer does after install.** The retailer reads what the page will receive when they tick the install's one consent (iVendNext builds the consent text from the declaration). The page is on from the install, and the Desk page opens straight away. From release 27.1.0 the **Deliveries** key is on the tills from the install too: on the counter and the tablet, just before the till's last key. The phone places no app keys. A store moves it or takes it off in **POS Studio → Apps**, and an update does not put back a key that a store took off. On release 26.12.0, and for an app that was installed there, no cashier sees the key until the retailer switches it on in **POS Studio → Apps**.

   ![the Deliveries key on a sale](../samples/s17_partner_page/screenshots/01_till_deliveries_key.png)

   *A sale on the till, with the **Deliveries** key beside the till's other keys.*

3. **Read the context on your server.** Never trust it in the browser. iVendNext opens your page with `#ctx=<payload>.<signature>` in the address. The **fragment** never reaches a server log or a `Referer`. Your page's script reads it once, takes it out of the address bar, and sends it to your server. Your server checks two things:
   - the **signature**: base64url HMAC-SHA256 of the payload's bytes, with the secret the installer handed back (`pp_pge:sub:board`). Check it before you parse the payload;
   - the **expiry**: `exp`, fifteen minutes after it was made.

   The payload says where it was opened: on the till, the store, the POS Profile and the sale as the till has it (no money; from release 27.1.0 each line that the cashier planned a day for carries it, `delivery_date`, so a page that books a slot opens on that day); in Desk, the record type and name. Show what it says with `textContent`, never as markup. It also carries a `nonce`; step 4 sends it back as `ctx_nonce`. Your server refuses a forged context and an expired one, and the same context may open again until it runs out.

4. **Answer the till, server to server.** Your **server** (never the browser, which never has the secret) posts `{"ctx_nonce", "result"}` to `/api/method/ivendnext_mpos.api.page.submit`. It is signed like every extension point's call: `X-iVendNext-Timestamp` and `X-iVendNext-Signature` = base64 HMAC-SHA256 of `<timestamp>.<body>`. The result uses the till's vocabulary: a `message` and `sale_attributes` (no money). Then your page may `postMessage({type: "ivendnext:done"})` to the till. The till checks the message's origin and reads nothing else from it.

   iVendNext takes one answer. It refuses a second answer, with *"This page has already answered."* until the till has picked up the first, and with *"This page is closed, or its time ran out. Nothing was added to the sale."* after that. The till picks up the first.

   ![the board framed over the sale](../samples/s17_partner_page/screenshots/02_board_on_till.png)

   *The board, framed as a sheet over the sale, drawn with the till's tokens.*

   ![after *Attach to sale*, the till's confirm sheet](../samples/s17_partner_page/screenshots/03_till_confirm_sheet.png)

   *After **Attach to sale**: the till's confirm sheet, with the sale detail and the number. The cashier presses **Apply**.*

   ![the delivery number on the sale](../samples/s17_partner_page/screenshots/04_sale_detail_on_sale.png)

   *The delivery number is on the sale.*

5. **Who may open it in Desk.** iVendNext's server checks this. `/app/partner-page/<page>?doctype=Sales Order&name=…` (`/desk/partner-page/<page>` on a release that serves Desk at `/desk`; a link that begins `/app/` works on every release and is sent on to `/desk/` where that applies) asks iVendNext for a context. `page_roles` says who may open it: S17's *Desk User* is every staff user, and the retailer can narrow it in *Who may open the page* on the record (*Who may open the Desk page* before release 27.1.0). iVendNext gives a context only to a user who has one of those roles **and** may read that record. Anyone else sees *"You can't open this page for that record."*

   **Its row in the menu, with no record.** From release 27.1.0 a page placed on Desk is also a row under your app's name in the *Retail* menu, and in its box on *Installed Apps*, for whoever may open it. You add nothing to the manifest, and an app already installed gets its row when the site moves to that release. Your page also fills the window down to its foot from that release, so let it scroll inside itself.
   - **The row reads the page's `label`**, so name the screen (*Range plan*), not the action. Your manifest's `translations` may word it in other languages.
   - **The row opens the page with no record named.** The context then has no `doctype` and no `name`, and, unlike a till's, no `pos_profile`. Show something useful, such as a list, or say what to do next. S17 says to press **Deliveries** on the till with the items on the sale.

   ![the board as a Desk page for a Sales Order](../samples/s17_partner_page/screenshots/05_board_as_desk_page.png)

   *The same board in Desk, as a page for a Sales Order.*

6. **Test it.** Unit-test the context check and the answer with contexts minted the way iVendNext mints them (`samples/s17_partner_page/tests/`). Check your answers against `partner_page.v1.schema.json` in [`contracts/`](../contracts/README.md) (S17's contract test runs it).

## Who may open your page

Anyone signed in who holds one of the page's roles: no one needs a Desk login only to open an app's page. A person outside the Desk also needs **Is Limited User** ticked on their login.

### Who needs a Limited user licence

**An app never needs a licence. A person who works for the retailer does, if they use an app on their own phone or computer, to view or to record, and have no Desk, till or handheld login.** That person is a **Limited user**: one named person, whatever number of apps they use.

Most apps need no Limited user: a connector, a check or a discount rule at the till, a receipt layout, a report or an approval in Desk. Nobody opens those outside the Desk, a till or a handheld. Shoppers need none either.

**Which licence each person needs.** Where a person works decides it, not what they do: looking counts, as it does in the Desk.

| The person | Where they work | Licence |
|---|---|---|
| A cashier, a server | At the till | The till's licence: any number of cashiers sign in by name, none needs a seat of their own |
| Anyone who scans on iVendNext Handheld | On the handheld | The handheld's licence: its operator takes no seat |
| A manager, a buyer, the finance team, head office, an administrator | In Desk | A Desk user |
| A driver, or anyone else who works for the retailer and opens an app's page on their own phone or computer, with no Desk, till or handheld login | At the page's short address | A Limited user (from release 27.1.0) |
| Whoever uses a screen that opens by its link: a kitchen screen, a *Now serving* board, a price-checker kiosk | Nobody signs in | None |
| A shopper, a guest, a patient, a customer | Never signs in on the retailer's site | None |
| A supplier | Never signs in; gets a statement or a feed outside iVendNext (an app page is not open to a supplier yet, so give one a statement or a feed, not a page) | None |
| The app's own user | The app's machine work | None: it never takes a seat |

A person counts **once**, however many apps and kinds of work they use: a Desk, till or handheld login opens any app page its roles allow, at no extra charge, and a Limited user is never also a Desk user. Contractors who work for the retailer count as staff. Each App library listing and each sample's README says who needs which licence in one line, *Who needs a licence*. Write the same line for your own app.

### Where each person opens it

| The person | Where they open it |
|---|---|
| A cashier | On the till, as a till key |
| A Desk user | In Desk, or at the page's short address |
| A **Limited user**, such as a driver | At the page's short address, on their own phone |
| A Handheld user | On iVendNext Handheld, under **Apps**, when you place the page there (`page_placement` *Handheld page*): it opens with the store they chose ([chapter 12](../guide/12_handheld_and_other_apps.md), [S66](../samples/s66_store_tasks/README.md)) |

**For people who never open the Desk**, give the page a short address in your manifest and name their role:

```json
"page_placement": "Desk page", "page_route": "/delivery", "page_roles": ["ACME DLV Driver"], "page_send_user": 1
```

They sign in on the retailer's site and land on `/delivery`; with several pages they get a list. The install makes a role that you name only there without Desk access; a role an earlier version of your app made keeps its Desk access until the retailer unticks **Desk Access** on it. The retailer gives each person a login with that role and ticks **Is Limited User**. One address opens one page: an install that names an address the site already uses is refused, in words. [S76, Customer deliveries](../samples/s76_deliveries/README.md) is the example.

- **A person who does work through your app signs in as themselves.** Your app's own user is only for the app's machine work.
- **A Limited user is not a Desk user with fewer rights.** They never open the Desk: your page is all they see.
- **Make each page do one job**, and let the role say who does it.
- **A page needs no sign-in step of its own.** Its signed context names the person (`page_send_user`). An app that signs people in with the *Allow* step ([Sign in with iVendNext](sign_in.md)) is for Desk users.
- The short address, the Handheld placement and *Is Limited User* come with iVendNext release 27.1.0 (January 2027). Before it, a page opens on the till and in Desk only.

## When your page is down, and offline

- If your page does not load within 10 seconds, the till says *"⟨label⟩ isn't answering."* and adds nothing.
- If **iVendNext** cannot be reached when your server answers, say so on your page and let the cashier press again. If the answer never arrived, the retry gets through. If only the reply was lost, the retry gets *"This page has already answered."*: the first answer stands, and the till shows it when your page sends `ivendnext:done` or the cashier presses **Close**.
- iVendNext refuses an answer after the context ran out, and says why.
- The page key is dimmed when the till is offline: a page is online only.

## Technical notes

### What was proven where

- Proven on our test bench on 2026-10-07.
- Your host, **on the bench:** the install refused the same manifest with the retailer's address, and left nothing. It said, in the product's words: *"A partner page cannot be on this site's own address."*
- The context, **on the bench:** the board saw the till, its store and this sale; a forged context and an expired one (signed with the real secret, its time gone) were refused.
- The answer, **on the bench:** the till picked up the delivery order number and the message, **once** (a second pick-up found nothing). A second answer for one context was refused by **iVendNext**: *"This page has already answered."* The till still got the first answer only.
- Desk, **on the bench:** with the sample's earlier roles, a Stock User got the context for an order of a customer they may read, and the board read the record from it; a Stock User without read on another customer's order was told *"You can't open this page for that record."*
- The 10-second timeout is the extension point's rule. We did not drive it on our bench.
- Tests: the mutation canary removes the signature check and the tests go RED.

### Screenshots

- Step 2, in a real browser (our test bench, 2026-10-10, iVendNext POS app at `87812e141`; frame: the till, `/pos?frame=terminal`, 1440 wide).
- Step 4, in a real browser (our test bench, 2026-10-10, iVendNext POS app at `87812e141`; frame: the till, 1440 wide).
- Step 5, in a real browser (our test bench, 2026-10-10, iVendNext POS app at `87812e141`; frame: Desk, 1440 wide).

### Figures beside the run that measured them

Our test bench, 2026-10-07: the till's press, the framed page over HTTPS, one answer, one pick-up, the double answer refused, the Desk context and its refusals, the address change: **19 of 19**; the POS day the till opened was closed in the same test. Re-run after the restyle at `page_height` 45: 19 of 19.
