# A price checker in the store: the recipe

A price checker is a screen in the store where a customer scans an item and reads its price, without asking a cashier. iVendNext's guide calls this *a genuinely different screen*, a separate application, not a till key. This recipe builds it as **a kiosk page that your app serves**. **iVendNext itself** prices each scan. The recipe is for an iVendNext developer who has made an outside app before ([the event feed recipe](event_feed.md)).

**Reference implementation:** `samples/s24_price_checker/` (*Price-checker kiosk*).

**When to use it.** Use it for a screen on the shop floor that nobody signs in to, that only **reads**, and that shows only what anyone standing in the store could see: a price checker, or an *is it in stock* screen. ⛔ **Not** for a member's balance, a customer's order, a staff clock-in or anything that writes: whoever has the address can use it, so those need a sign-in ([recipe](sign_in.md)). For a screen the cashier opens on the till, use a partner page ([recipe](partner_page.md)): the till opens it and hands it the sale.

**Who needs a licence** for *Price-checker kiosk*: the app itself needs none. Its people: none for the kiosk and its shoppers; a Desk user for whoever adds a kiosk. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## Steps

1. **Declare one record per screen** in your manifest (`samples/s24_price_checker/manifest.json`). Add a record type `<PREFIX> Kiosk` named by the framework's random name (`"autoname": "hash"`), so each record's name is a code nobody can guess. Give it a link to the store's till profile, and read-only fields that fetch what you need from it (`fetch_from`: company, price list, currency, walk-in customer, store). Give **System Manager** the rights to edit it and your integration role **read only**. The install makes a role the manifest names that the site lacks, with no one in it (the sample's is `PP PRC Integration`). Add a feed registration naming the record type. The install makes a separate user for the app, which has that role, names it there and gives it read on the record type. The reads the service makes beyond the feed go in `role_rights` (Item, Item Price and Promotion Bonus Buys Master in the sample).

2. **Serve the page from your app**, and let its address name the retailer. The till opens a partner page, and its call names no retailer. A kiosk is a browser: its address carries the retailer and the screen after a `#`, which never reaches a server log:

   ```text
   https://your.app/#shop=shop-a.example.com&kiosk=k3v9q0abcd
   ```

   The page sends both with each scan to your service (`POST /prc/price`, same origin). It has no key and signs nothing. Serve it with a content policy that allows only your script and style (`default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src https:`), keep the script in a separate file, and draw every answer with `textContent`.

3. **Answer only known screens**: a retailer you know and a screen they switched on. Your service finds the retailer among those that connected (the [app template](../tools/app_template/README.md)'s handshake, keyed by site; or the one retailer it is set up for), reads the screen's record with **that retailer's** key, and answers only when it exists and is switched on. Keep the record a minute, so switching it off stops that address within a minute. Treat a 404 as *no such screen* only when iVendNext's answer names that record (look for the record's code: the answer calls the record type by its plain name, in the site's language); any other 404 (the record type is not on that site) means that the site refuses your app. **Say which it is:** a 401 (the key was changed, or the app was removed with its user), a 403 or such a 404 is a store to set up (the sample says *This store is not set up for price checks*), and only a site that you cannot reach, or that answers with an error of its own, is *not available right now*. Log the site's status code beside your own.

4. **Ask iVendNext for the price.** Never work it out yourself. Make one call with your key, to a call that iVendNext allows from outside:

   ```text
   POST /api/method/ivendnext_mpos.api.v1.price_check   {"search_value": "<scanned text>", "args": {...one unit, no item...}}
   ```

   It answers `{"scan": …, "price": …}`. It finds the item from a barcode, a serial number, a batch or a price-and-weight label (decoded as the till reads it), with the barcode's unit, then prices it. It reads a label from POS build `2.1.0.698`; before it, a label reads *not found*. The pricer finds the price row for one unit on the store's price list, the walk-in customer's row first, in that unit (it converts a price in the stock unit), on the kiosk's date. Send `qty` 1, `doctype` `Sales Invoice`, the company, `selling_price_list`, `currency`, `conversion_rate` 1, `transaction_date`, the customer, the store's `warehouse`, and `ignore_pricing_rule` 1. ⛔ **Never send a `rate`**: given one, the pricer may write a price row when the retailer's *auto-insert price* setting is on. Show `price_list_rate`; a 0 or no row is *no price here*, never *free*. From release 27.1.0 it is the price the till rings for the store's walk-in customer (the *Cash Customer* of `args.warehouse`): that customer's own price list, or their customer group's, comes before the list you send. **Your app's user needs *Read* on *Item* and *Item Price*, nothing on sales**, from the next update of release 26.12, or release 27.1.0 (POS build 3.0.0.815). On release 26.12.0 of 17 December the version 16 pricer answers `403` to a user who may not read sales, so every scan that finds an item fails there and the sample's page says *This store is not set up for price checks*. Do not give the user *Read* on *Sales Invoice* instead: your service could then read every invoice. A 417 from the pricer means iVendNext will not price that item (disabled, past its end of life, a template). The call in full: [the price check page](../contracts/pages/price_check.md).

5. **Name the offer, never its price.** On iVendNext a selling offer is a **promotion**, which the till works out on the whole sale. So a check of one unit cannot say what the customer will pay, but from release 27.1.0 it can say which offer is on the item. Send `"with_offer": 1` beside `args`, and give your app's role *Read* on *Promotion Bonus Buys Master* (`role_rights`). The answer then has a key `offer`:

   | `offer` | What it means | What the sample shows |
   |---|---|---|
   | text | the promotion's *Description*, else its *Name*. With several offers, the first that the store's tills try | *On offer:* and the text, then *The price above does not include the offer. The till works it out.* |
   | `null` | no offer names the item | *Any offer is worked out at the till.* |
   | no key | not known: an earlier release (which drops `with_offer`), no right, no `warehouse` in `args`, or promotions that the site could not read | the same |

   Show the words as they are: *Half price when you spend 20* carries its own condition. Draw the offer with **every** answer, so that the last item's offer never stays under the next one. **Not named:** an offer on the whole sale or on every item; one on another unit (the case, when a single is scanned) or on a parent item group; one on some lots, unless the scanned code carries the lot; a second offer on the same item; and goods sold by weight. Tell the retailer to write each promotion's *Description* for customers before they update: until now only staff may have read it.

### The kiosk record

What the retailer does after install, in words you can give them:

- **After install:** the install makes a separate user for the app, `pp_prc@integration.example` (or `pp_prc@integration.invalid` where an install before release 27.1.0 made it), and names it on your feed registration. Nothing is left for the retailer to switch on.
- Make one Kiosk record per screen: where it stands, and the store's till profile. The record's name is the screen's code. If you change the profile's price list later, save the Kiosk again: it fetches its fields when it is saved.
- On the tablet, open your app's address with `#shop=` and the site's **key address** (the App library shows it at its top: *This site's key address: …*, with **Copy**) and `&kiosk=` and the record's name, in full screen. Another domain of the retailer's that points at the site is not the key address: a kiosk given another address answers that it is not set up. A barcode scanner connected to the tablet as a keyboard (USB or Bluetooth) scans into the page.
- To stop a screen, switch its record off or delete it.

## What iVendNext needs from you

- The address of your app, and the words for the tablet's set-up above.
- The note that the kiosk's address works without a sign-in: anyone who has it can check prices and offers at that store, as anyone standing in it can.
- What your service reads from iVendNext (item names, units, public pictures, prices and the words of offers), and that it writes nothing.

## Technical notes

- **Many retailers:** the template's handshake hands your app iVendNext's integration user's key when the retailer connects. iVendNext makes that user at the install, and the retailer's site hands the key over when it connects, after the install or an update (*Connect again* only if the site could not reach the app, or a key was lost or changed); until the key arrives the kiosk says it is not set up. Name your service's one `*.ivendnext.app` address in the manifest's `allowed_urls`: the site connects only to that address.
- **Hosting:** a page and a press-only answer, so it can run as a function that runs only when called (`app.json` `"runs": "function"`; its price is in [publish](../site/pages/publish.md)); the sample's `lambda_handler` returns the page with its content type.
- **Bounds:** a typed item code is not looked up (the sample's 1.0); the price is shown in the till profile's currency, converted by the retailer's exchange rate when the list is in another currency (read in the engine's pricer, not run); whoever has a real kiosk's address can check as often as they like (two calls to iVendNext each); on release 26.12 a walk-in customer with a price list of their own, or of their customer group, is priced on the store's list (from release 27.1.0, on their own); online only. An open tablet keeps the page it loaded: after you change the page, reload it on each one.

### What was proven where

- **Laptop:** the sample's tests (the core, the service over the wire with one retailer and many, the function entry, the three calls to iVendNext against a stand-in that answers as iVendNext does, the manifest) and its canaries, each RED with its baseline passing.
- **Our test bench:** see the sample's README.
