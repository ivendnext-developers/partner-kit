# S24: Price-checker kiosk

This sample is a price-checker page for a tablet or screen in the store. A customer scans an item and reads its name, its picture and its price. The price is the store's price for one unit before any offer, in the scanned unit, and iVendNext works it out. From release 27.1.0 the customer also reads the offer on the item at that store. Nobody signs in on the tablet, and the retailer switches each kiosk on and off in Desk. For an item with no price, the kiosk says so and never shows the item as free. The kiosk never shows a price after an offer: the till works that out on the whole sale, and the page says so.

**Industries:** Grocery, Hardware and DIY

## Start from it

```bash
ivn new acme_prices --from s24
```

## What to change

What a partner usually changes:

- **The kiosk record:** the record type `PP PRC Kiosk` in `manifest.json` (one record for each screen, named by its code). The record takes its company, price list, currency, walk-in customer and store from the till profile that you choose on it.
- **The sentences on the kiosk:** the answers that `price.py` writes, and the page in `service/kiosk.html`, `kiosk.js` and `kiosk.css`.
- **How a scan is priced:** `price.py`. The service asks iVendNext for one unit on the store's price list and never sends a `rate`. In the same call it asks for the offer's words (`with_offer`), with the kiosk's store in `args`: a kiosk whose till profile has no store shows the price and no offer.
- **The record type's name:** `PRC_PREFIX` (default `PP PRC`).
- **Your address:** `allowed_urls` in `manifest.json` names `https://prc.partner.example`; write your address.

More: the [recipe](../../recipes/price_checker.md).

**Who needs a licence:** none for the kiosk and its shoppers; a Desk user for whoever adds a kiosk.

**The customer sets:** one **Price-checker kiosk** (`PP PRC Kiosk`) record for each screen, with the store's till profile. On the tablet, open the app's address in full screen, with `#shop=` and the site's **key address**, then `&kiosk=` and the record's name. The App library shows the key address at its top: *This site's key address: …*, with **Copy**. A domain that the retailer owns and points at the site is not the key address. A kiosk given another address answers *This kiosk is not set up*. A barcode scanner connected as a keyboard scans into the page. The kiosk also reads a pre-packed label. It reads a label that carries the price or the weight (a scale's label for a meat pack) in the same way as the till, and shows the item's price for one unit. This needs POS build `2.1.0.698` or later; on an earlier build, the kiosk says it could not find the item.

**The offer** needs release 27.1.0 and *Read* on *Promotion Bonus Buys Master*, which the install or the update gives the app's role. The words are the promotion's *Description*, or its *Name* where it has none, so the retailer writes them for customers: how many to buy, the least spend, the days and the hours. With several offers on an item, the kiosk names the first that the store's tills try. **It does not name** an offer on the whole sale, on every item, on another unit or on a parent item group; one on some lots or serial numbers, unless the scanned code carries that lot or number; or one on goods sold by weight. Without an offer, on an earlier release or without the right, the page reads *Any offer is worked out at the till.*, as before.

**The price on release 27.1.0** is the one the till rings for the store's walk-in customer (the *Cash Customer* on its Warehouse). Where that customer, or their customer group, has a price list of its own, the kiosk now shows that list's price. On release 26.12 it shows the price on the till profile's list.

**On a version 16 site at release 26.12.0** of 17 December the kiosk shows no price: iVendNext refuses the price to a user who may not read sales, and the page says *This store is not set up for price checks*. From the next update of 26.12, or release 27.1.0 (POS build 3.0.0.815), it prices, with no change to the app or its rights. No setting fixes it before then, so set up the kiosk on such a site after it moves.

**What the kiosk says when it gets no price from the site.** *This store is not set up for price checks* means that the site answered and refused the app: its key was changed, or the app was removed with its user (401), its user may not read what it needs (403), or the record type is not there (404). Someone at the store puts that right. (A hosted service that a site told of the removal says *This kiosk is not set up*.) *Price checks are not available right now* means that the service got no usable answer: the site is down, too slow or answers with an error of its own. When such an answer stops the price check, the service's log line carries the site's own status code as `site`.

## Run it

```bash
ivn check
ivn try
```

## Versions

### 1.2.0

- **The offer under the price, from release 27.1.0:** *On offer: Buy 2, get 1 free*, in the promotion's own words, and *The price above does not include the offer. The till works it out.* The service asks for it in the call it already makes. An item with no offer, and a site that does not say, read as before.
- Manifest 0.3.0 asks for one new right for the app's role: *Read* on *Promotion Bonus Buys Master*.
- A tablet shows the new page once it is reloaded: a kiosk that stays open keeps the page it has.
- The page writes the item's offer in its own direction, so an offer in Arabic reads right in an English page.

### 1.1.7

- A site that refuses the app (401, 403 or 404) is a store to set up, not a service that is down: the kiosk says *This store is not set up for price checks. Please ask a member of staff.*, and the service answers 403 where it answered 503. The service keeps 503 for a site that it cannot reach. When that answer stops the price check, the log line carries the site's status code (`"site": 403`). A kiosk whose code is wrong, or whose record was deleted, says *This kiosk is not set up* again: since 1.1.3 gave the record type a plain name, the site's answer no longer held the name that the service looked for. The manifest is unchanged.

### 1.1.6

- The manifest marks its event feed `"reads_events": false`. This app reads its records itself and follows the feed only to get its user. So the package's connection test, which `ivn try` and the hosting dashboard read, reports the feed as *Passed* on POS build 2.1.0.728 or later. No logic changed.

### 1.1.5

- The kiosk asks the site's price check (`ivendnext_mpos.api.v1.price_check`) in one call. That call wraps the barcode lookup and the line pricer that the service called before. So the kiosk reads a scale's price-and-weight label as the till reads it, and shows the item's price for one unit. Manifest 0.2.4: the app's role, `PP PRC Integration`, reads the Kiosk records. It is the role that the install gives the app's user; before, it was `PP Integration`, which that user does not have. The description no longer asks the site to make a role first.

### 1.1.4

- The kiosk asks for a price at `/prc/price` from the address's root, so its page works at the app's address and at `/prc/` in an app made from S24 and another sample with a page. The manifest is unchanged.

### 1.1.3

- Desk shows plain names (Price-checker kiosk) through the manifest's `translations` block, so a search for *kiosk* finds the record. The stored names are unchanged: an installed site keeps its records. Manifest 0.2.3.

### 1.1.2

- The kiosk finds its store when the key address is pasted as the browser shows it, with `https://`, a closing `/`, or a page after it; before, it answered *This kiosk is not set up*. Manifest 0.2.2: the Kiosk record says which address to use: the site's key address, shown at the top of the App library, not a domain that the retailer owns.

### 1.1.1

- Words only, manifest 0.2.1: the manifest says store or site where it said shop. The service is unchanged.

### 1.1.0

- The role's rights beyond the feed's reads move into the manifest (`role_rights`): the install gives the feed's user its reads and the manifest the rest, so the retailer's administrator grants none. Needs POS build `2.1.0.691` or later.

### 1.0.1

- A kiosk's scan is never told to wait.

### 1.0.0

- First version in the kit: a price-checker page in the store, priced by iVendNext.
- It names its service's address, so a hosted copy is connected.
- Each setting in app.json says its purpose (the line the Settings screen shows), whether it is required, and which settings go with it.
