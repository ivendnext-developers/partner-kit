# 16. What is possible, what is not, and the limits

This chapter answers one question: "Can we do this for the customer?". There are three answers: yes; not through an extension point, with what to do instead; or never. Each answer comes with its limit. Builders and salespeople read it before a quote.

Each answer is a card in the [needs catalog](../needs/README.md). Each card has one need, in the customer's words, with its verdict, its door, the recipe and sample to start from, and its limits. On the partner site, the build makes the two lists *Possible today* and *When the product has no door for it* from those cards. This chapter keeps the limits that apply to every project.

## When to use it

Use it before you quote. Find each of the customer's needs in the catalog (on the site, its A to Z list; at a terminal, `python3 tools/needs/needs.py search <words>`). If a need has no card, place it on the ladder (chapter 3). If no single rung fits, combine doors (chapter 3, rung 6) and state the limit of the combination. Request an extension point (chapter 9) only if no combination meets the need.

## Possible today

This list has two kinds of answer. The first is configuration, our connectors and outside apps. The second is an extension point or a manifest (chapters 7 and 9), which you build and test on your [sandbox](../site/pages/sandbox.md). The build makes this list from the catalog's cards with the verdict *Ready* or *Ready, with limits*. By area: [prices](../needs/prices/) · [stock](../needs/stock/) · [customers](../needs/customers/) · [till](../needs/till/) · [documents](../needs/documents/) · [reports](../needs/reports/) · [integrations](../needs/integrations/) · [setup](../needs/setup/).

{{needs: possible-today}}

## The four rules

- Money enters the sale visibly, before payment, and never changes after the cashier has seen it. On a back-office document, it enters before someone submits the document.
- Do not override or patch iVendNext.
- Your code runs on your server. Inside the customer's site, you ship data.
- Your screens come through our doors. On the till, these are your page as a sheet over the sale, the till's built-in sheets when an item is scanned, a customer is picked or a quantity changes, and extra fields. In Desk, they are buttons, your pages and native screens. You cannot put your JavaScript inside our screens.

The reasons and the alternatives are in chapter 3.

## When the product has no door for it

This list shows the catalog's cards with the verdict *Not yet* (the need takes a new extension point or product work on our side: ask us) or *Not possible* (it breaks one of the four rules). Each card says what to do instead.

{{needs: no-door}}

## How it behaves, before you quote

| How it behaves | What to do |
|---|---|
| A customer's busiest hour sets the load | run the customer's scale profile on a sandbox before go-live |
| Our Acumatica connector: about 2.75 complete sales a minute per connection | size the busiest hour against it |
| One ERP per company | choose one ERP per company |
| Handheld books online only, and its one extension point is an app page under **Apps** (release 27.1.0) | receiving and counts need a connection; a job of your own on the Handheld is your page there ([chapter 12](12_handheld_and_other_apps.md)) |
| A sandboxed function that runs on a till is compiled from Rust | JavaScript started too slowly on a slowed-down till stand-in; a function that only runs on the server may be JavaScript ([the Wasm kit](../tools/wasm_kit/README.md)) |
| Till keys answer online only, and the request carries no serial numbers, and no money unless the key asks for it (`send_amounts`, from release 27.1.0) | read money and serials from the booked sale, after it is booked |
| An API key acts with its user's role; there are no scoped keys and no server-to-server sign-in grant | narrow the role; one user per app |
| The kit's older samples read the shared feed, whose key is not limited to one app; S22 and new apps read a feed scoped to the app (an extension point: chapter 9); webhooks try three times, then stop | use the feed for anything you must not miss; a webhook is only a nudge |
| Only the Desk form checks fields made required by a condition; API writes and imports skip that check | your service checks its writes; a save rule of kind *required when* applies on every save, imports and API writes included (chapter 9) |
| Only the browser checks who may edit a record in a workflow state | a save rule of kind *locked in state* applies on every save (chapter 9) |
| Permissions hide an action, never a field | hide some fields on the till's screens with field rules, as far as the library's list goes (chapter 9) |
| Member pricing goes through promotions, not pricing rules, and a promotion can only exclude customer groups | one promotion per tier that excludes every other group, non-members included (chapter 4) |
| Offline, the till does not apply pricing rules, and loyalty, gift cards and store credit wait for a connection | plan the offline behavior for each need |
| A company keeps its books in one currency, and one site holds one company today | invoices in other currencies within a company (the card multi-currency); several countries, several sites |
| Our WooCommerce connector does not reserve stock, and takes percentage vouchers only | state it to the customer |
| Labels from the back office and from Handheld print through a desktop utility | use the desktop utility; labels printed from the till use a label layout (*Possible today*) |
| A warehouse permission does not limit every stock report. On a sandbox, *Item Balance (Simple)*, *Warehouse wise Item Balance Age and Value* and *Stock Ageing* in its default layout showed every store to a user with one store. The other reports and layouts we ran showed only that store | test each stock report a branch may open before you promise it, and remove access to the ones that show other stores (the card branch-sees-own-stock) |
| The standard automatic reorder submits its request, never a draft | a draft request needs an outside app (the card stock-and-expiry-alerts) |

## What is refused, and why

We refuse anything that breaks one of the four rules. Chapter 3 gives the reasons, and [What an app may not do](../contracts/pages/what_an_app_may_not_do.md) lists every reason an install is refused.

## When your service is down, and when the till is offline

Offline, the till does not apply pricing rules, and loyalty, gift cards and store credit wait for a connection (the offline row in the limits table). Each chapter has a section on what happens when your service is down.

## The tests

Every need in your blueprint has a card in the catalog, or a request for one. You write every limit on its card and in *How it behaves* into the customer's proposal.

## Technical notes

This section gives the exact wording behind some limits in this chapter, with the evidence for them. The build makes the lists of what is possible and what has no door from the cards in `needs/` each time it builds the site, so this file does not contain them. Each card says when someone last checked it.

- **Feed limit.** The kit's samples read the engine feed. Its key is not scoped to one application (a scoped feed is an extension point: chapter 9). Webhooks try three times, then stop.
- **Rust on the till.** A sandboxed function that runs on a till is compiled from Rust. JavaScript compiled to WebAssembly started too slowly on a slowed-down till stand-in; a function that only runs on the server may be JavaScript ([the Wasm kit](../tools/wasm_kit/README.md)).
- **Required-by-condition fields.** Only the Desk form checks conditional mandatory fields. API writes and imports skip that check.
- **API keys.** An API key acts with its user's role. There are no scoped keys and no server-to-server sign-in grant.
