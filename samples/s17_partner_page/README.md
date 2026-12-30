# S17: A partner page with an order board (`pp_pge`)

A partner page is your screen, shown inside iVendNext. On the till, it opens as a sheet over the sale. In Desk, it opens as a page for a record; from release 27.1.0 it is also a row in the *Retail* menu, which opens it with no record. In this sample, a cashier presses the **Deliveries** key on a sale, and the partner's order board opens in the till's look. After the cashier presses *Attach to sale*, the delivery number is on the sale. iVendNext opens the page with a signed context: details of the sale and the user, signed by iVendNext so that the board can trust them. The board checks the context on its server.

![A sale with one item; the Deliveries key sits with the till's other keys](screenshots/01_till_deliveries_key.png)

**Industries:** every industry

**When to use it:** your service needs a screen in the till or in Desk, and may send one answer back to the sale.

## Start from it

```bash
ivn new acme_board --from s17
```

## What to change

What a partner usually changes:

- **The page's address:** `allowed_urls` in `manifest.json`. Write the address of your page, on your host. iVendNext refuses an address on the retailer's iVendNext site.
- **The board:** `service/board.html`, and `service/app.py` for what it offers and answers with.
- **What the till sends:** `page_send_sale` (the sale, with the cashier's login and the customer's id) and `page_send_user` in `manifest.json`. Set `page_send_sale` to 0 if the board does not need the sale.
- **Who may open it in Desk:** `page_roles` in `manifest.json` (*Desk User* here: every staff user; the retailer can narrow it in *Who may open the page* on the record, *Who may open the Desk page* before release 27.1.0).
- **The answer:** the sale detail *PP PGE Delivery Order*, which the board answers with. In a partner's copy, the sale detail has the name that the partner gives it.
- **The app's id:** `IVN_LIBRARY_APP` in `app.json`.

More: the [recipe](../../recipes/partner_page.md).

## Run it

```bash
ivn check
ivn try
```

## Try it at the till

- On release 26.12.0, or when the app was installed there, switch the Deliveries key on in POS Studio, under Apps. From release 27.1.0 the install puts it on the tills. A theme that came with the till cannot be changed: **Save as a new theme** first, then **Apply to…** for the POS Profiles.
- Press Deliveries on a sale; the delivery board opens over the sale.
- Press Attach to sale, then Apply on the till's confirm sheet; the delivery number is on the sale.
- Close the till day when you are done.

## Versions

### 0.2.2

- Opened with no record, as from its row in the *Retail* menu (release 27.1.0), the board says how to book a delivery on the till. Before, it offered *Attach to sale* with no sale to attach to. The manifest is unchanged: in a copy, bring over `where` from `page.py` and the new block for a page with no record from `service/board.html`. Do not take `page.py` whole: it names our sale detail (`ATTRIBUTE`), and yours has another name.

### 0.2.1

- The board no longer refuses a context it has seen: it may open again until the context expires. Every staff user may open it in Desk. iVendNext takes one answer, so the board no longer counts the answers.

### 0.2.0

- New app makes it into an app we host, for many sites (`Hosted` in `service/app.py`, `app.json`).

### 0.1.0

- First version in the kit: an order board as a partner page.
- The app treats a cut-short answer from a retailer's site as an unknown outcome, like a site that cannot be reached, and does not crash.
- The README says to put your service's address in the manifest before you install.
