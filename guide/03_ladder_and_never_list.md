# 3. The ladder and the four rules

The ladder is the order in which you try the ways into iVendNext. The four rules are what every project keeps. Read this chapter before every project.

**Reference implementation:** one recipe per rung, linked in the table below.

**Download:** [the ladder and the four rules](https://developer.ivendnext.com/downloads/ladder_and_four_rules.pdf) (PDF, one sheet printed on both sides: the ladder on the front, the four rules on the back).

## When to use it

Use it for each need in a project's blueprint. Start at rung 1, and go down only when the rung above cannot meet the need. Most needs stop at rung 1 or 2.

## The ladder

| Rung | Way in | What it is | Your code runs | Recipe |
|---|---|---|---|---|
| 1 | Configure | pricing, promotions, coupons, sale details, line details, till keys and layouts, receipt formats (label layouts printed from the till are an extension point), workflows, numbering, permissions, reports and notifications, all set in iVendNext Desk | nowhere | [4. Configure first](04_configure_first.md) |
| 2 | Outside app | your service reads and writes records over the API and reacts to the event feed; any language | your server or the customer's | [Building a connected app](../recipes/connected_app.md) · [Outside apps and the event feed](../recipes/event_feed.md) |
| 3 | Till key | the cashier taps a key; the till calls your HTTPS service; you answer with a message or sale details | your server | [A till key](../recipes/point_handler.md) · [Till keys](../contracts/pages/remote_till_key.md) |
| 4 | Manifest | your record types, fields, print formats, notifications, workspaces and every other kind the [manifest recipe](../recipes/manifest.md) lists, declared as data; the retailer's administrator installs them, and our code checks them | nowhere: it is data; a print format runs when it prints, some kinds call your service, a module runs in our sandbox | [Ship your data in a manifest](../recipes/manifest.md) · [7. Manifests](07_manifests.md) · [What goes where](07_manifests.md#what-goes-where) |
| 5 | Sandboxed function | a compiled WebAssembly function at a published extension point that offers one (the check before payment and pricing do); the same answer on the server and on an offline till | inside a sandbox we run | [Sandboxed functions: the Wasm kit](../tools/wasm_kit/README.md) |
| 6 | Compose doors, then request | If no single door fits, **compose doors** before you ask for one. An outside app with a document check, a Desk button that asks for inputs, a partner page opened from a button, a capture at the scan, save rules and configuration combine to meet most needs. A composition with its limit stated (a separate screen, a tap, seconds of delay) is the answer to give, never a workaround to hide. Request an extension point only when no composition meets the customer's outcome, and say in the request which compositions you tried and why each falls short. | | [9. The extension-point catalog](09_points_and_requests.md) |

**Combine rungs.** A real project usually uses several rungs: a manifest for the records, configuration for the screens and approvals, an outside service for the logic, and a till key for the cashier. Rung 6 is the same idea for one need: combine the doors you have before you ask for another.

## The steps, for each need

1. Can configuration do it? Look in chapter 4 and the [needs catalog](../needs/README.md) (`python3 tools/needs/needs.py search <words>`). If yes, stop.
2. Can it happen outside the sale? It may happen before the sale (to prepare prices, promotions, customer groups) or after it (to react to a sale, sync a system, send a message). If yes, use an outside app.
3. Does the cashier need an answer during the sale? Use a till key. If your service must give the final answer before the till takes the money (allow, refuse, ask, call a manager), use the check before payment. If the till must ask your service when an item is scanned or a customer is added, use the capture. Both are extension points (chapter 9).
4. Do you need to keep your app's records in iVendNext? Use a manifest. The records use the native screens ([what you can use](../site/pages/map.md)).
5. Must logic run inside the sale, the same online and offline? Use a sandboxed function, at an extension point that offers one.
6. None of these? Check chapter 9. An extension point may already do it: a scan source for a barcode that names one unit, field rules for what the till shows, a check before payment, a capture, a document check before a back-office document is submitted. If no single one does, combine them (rung 6). Tell the person the limit of the combination, and request an extension point only if no combination meets the customer's outcome.

## The four rules: what every build keeps, and why

Each rule says what to do instead. The rules are short on purpose: you may do anything they do not forbid.

| Rule | Why | Instead |
|---|---|---|
| **1.** Money enters the sale visibly, before payment. A price or discount may come from your service, but never change a price, tax or total after the cashier has seen it. On a back-office document (a purchase order, a receipt), a price from your service must show on the document before someone submits it, and must never change after. | The cashier, the receipt and the books must show the same amount. A total that changes behind the till no longer matches what the cashier charged, and iVendNext stops the sale, possibly after the card was taken | prices, promotions and coupons (configuration); a check before payment; a live price or discount through the deal extension point (being specified), within the retailer's limits |
| **2.** Do not override or patch iVendNext. | We upgrade every customer together. An override or a patch is a private copy of our code. The next release changes the code beneath it, and on the till the copy never runs | an extension point; if none fits, request one |
| **3.** Your code runs on your server. Inside the customer's site you ship data, not code: no server code of yours, and no server scripts | Many customers' sites run on one installation of the program code, so code inside one site is code on all of them. A script can also send data anywhere, with no review. Data installs into one site and touches no other site | an outside app, a till key, a payment connector on your server; a manifest inside the site, or a sandboxed function at an extension point that takes one (the check before payment and pricing) |
| **4.** Your screens come through our doors. On the till: your page as a sheet over the sale, the till's built-in sheets when an item is scanned, a customer is picked or a quantity changes, and extra fields. In Desk: buttons, your pages and native screens. You cannot put your JavaScript inside our screens | A script on a form runs in every user's browser, administrators included. The till loads only our code | the doors named in the rule, or a separate app with Sign in with iVendNext ([what you can use](../site/pages/map.md)) |

## When your service is down, and when the till is offline

Each rung's chapter says what happens in both cases. One rule covers them all: the till never waits for a builder's service that it cannot reach.
- **Outside apps** catch up from the event feed.
- **Till keys:** the till dims them offline, and refuses them in words when your service is down.
- **A check before payment and a capture:** the till does not call them offline. It applies the answer you declared for when your service is down.
- **A sandboxed function** runs on the till, offline too (the check before payment and pricing take one, and only one we have certified runs).

This section describes offline behavior from the product's design. The kit has tried it only for a sandboxed function ([the Wasm kit](../tools/wasm_kit/README.md)). Chapter 16 states the product's offline limits.

## Technical notes

### Offline evidence

The kit ran offline for no rung except one: a browser test of a sandboxed function ([the Wasm kit](../tools/wasm_kit/README.md)). That page also records the product team's offline test of a pricing module. Chapter 16 states the product's offline limits.

### The tests

- Every need in your blueprint has one rung, and the rung's recipe.
- Your build keeps all four rules. `ivn check` runs the manifest checker, which refuses a manifest that declares code. When iVendNext installs the app, it runs that checker again inside the site. The kit does not yet cover what we run on a sandboxed function or an endpoint before a customer uses it.
