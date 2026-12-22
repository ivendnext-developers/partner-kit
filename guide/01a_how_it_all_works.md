# 1a. How it all works

This chapter takes ten minutes to read. It is for a developer who meets iVendNext for the first time, and it explains where your app runs, where the data is kept, and why customers never collide. It covers:

- what an app is, and where it runs (Docker, a container, a function, or nowhere);
- where a retail chain's data is kept;
- how one app serves many customers (multi-tenant) without a conflict;
- how many apps and boxes you need, and which endpoints call which;
- what publishing and hosting cost you.

Each section starts with a picture.

**Download:** [How iVendNext apps work](https://developer.ivendnext.com/downloads/how_ivendnext_apps_work.pdf) (PDF, this chapter to read offline or in a meeting); chapter 1c as [How the data travels](https://developer.ivendnext.com/downloads/how_the_data_travels.pdf).

**For:** anyone about to build for an iVendNext customer: the developer of an iVendNext Partner, the IT team of a licensed customer, or the CitiXsys Consulting Team. You need no knowledge of iVendNext.

**The one idea.** An iVendNext app is not software that you install at the customer. It is **data** that goes into the customer's iVendNext, plus, if the app needs one, a single web service that serves every customer.

## 1. The three pieces

![Three pieces: the retail chain's iVendNext, which CitiXsys runs for that chain; your app; and the App library. Your app is a data part, installed from your manifest into the chain's iVendNext, plus an optional web service that serves every chain and reaches the chain only through its front door. A chain's administrator installs your app from the App library, with consent. No app connects to the store data directly.](img/how-it-works-pieces.svg)

- **The retail chain's iVendNext.** Each customer (a retail chain) has a separate iVendNext site. The site has its Desk (the back office), its tills (counter, tablet, phone) and its store data (sales, stock, customers, money). CitiXsys runs the site for that chain. You never get a server, a database or the software. You get the chain's address and, through your app, a key.
- **Your app.** This is what you build, in two parts (section 2).
- **The App library** (`library.ivendnext.app`). You publish your app there, and a chain's administrator finds it and installs it there. Your app can be on the public list for every retailer, or on the private *Made for you* shelf of one chain.

Some people call a chain's site a *tenant*. In this guide, it is **the chain's iVendNext site**, or **the retailer's site**.

## 2. What your app is made of: data (records, fields, screens), plus an optional service

- **The data part: your manifest.** A manifest is one JSON file that says what your app adds to the chain's iVendNext: record types and their fields, fields on existing records, roles, print formats, workflows, notifications, reports, till keys, a check at Pay, Desk buttons, and the event feed it reads. The chain's administrator installs it from Desk, and iVendNext creates each record from it. Nothing of yours runs inside the site ([chapter 7](07_manifests.md)).
- **The service part (optional).** This is your web service, if you need one: a program that you write, in any language. iVendNext calls it when a cashier presses your till key or Checkout, and it calls iVendNext's API to read and write records. **One service serves every chain** that installs your app.
- **Many apps need no service at all.** Settings and records, field rules, a print format or a workflow are only data.
- **The one exception that runs inside:** a *sandboxed function*. This is a small sealed WebAssembly module that CitiXsys certifies. It runs inside the sale, and on an offline till, for two extension points: the check before payment, and pricing ([the Wasm kit](../tools/wasm_kit/README.md)).

## 3. Where your service runs, and whether that is Docker

![Three choices for where your app's code runs: your server, iVendNext App Hosting, or nowhere when the app is only settings and records. Every one reaches the retail chain's cloud only through its front door; no app connects to the store data directly.](img/where-your-app-runs.svg)

You choose one of three:

- **On your server.** Use any language, any cloud and your machines. A Docker container is fine, and the kit's template includes one: one image runs the same on your laptop, on a test copy and in production. You give each chain's site your address, and each chain gives you its secrets manually.
- **On iVendNext App Hosting.** CitiXsys runs it for you. We run your service at `https://<app>.ivendnext.app`, with the same code, in one of two ways:
  - **as a function**, for an app that answers presses (a till key, a check at Pay, a webhook), or that works in short runs on its schedule (reading the event feed every minute, a daily background task). It runs only when called, or on that schedule;
  - **as a container**, for an app that needs a process that stays up (a connection it keeps open, a queue it serves), or a background task longer than 15 minutes. It runs all the time.
  
  Either way, the price is per app, per month. An app that runs only when called (a function without a schedule) is free once its listing in the App library is approved (section 7). Each chain that installs your app from the App library connects to it automatically ([Publish your app](../site/pages/publish.md)).
- **Nowhere.** An app that is only settings and records has no service.

## 4. Where the customer's data is kept

![Where the chain's data is kept. It stays in the chain's iVendNext: sales, stock, customers, money, and the record types your app adds, which your service reads through the API. By default, your service keeps nothing between calls. On App Hosting it keeps each retailer's connection, its address, secrets and key id, in an encrypted table that belongs to the app, and no sales or customers. Anything you keep in a store that you run, or send to an outside system, is declared in your manifest and shown to the chain before it installs. App Hosting and the App library run in AWS us-east-1; other regions are added when a customer needs its data there.](img/where-data-goes.svg)

The chain's data **stays in the chain's iVendNext**. Your app reaches it through the API, as your app's user, with only the rights that the chain gives that user.

- **Checks keep no sale data.** For a till key or a check, iVendNext sends your service the sale that it needs to judge. Your service answers and forgets it. What your service caches between calls, it keeps for each chain separately (S18 keeps each chain's rule for a minute).
- **Outside links are declared.** Your manifest lists each address that your app sends data to. The chain's administrator reads each one, with what each service sends, before ticking the one consent that installs your app.
- **Your app's data** is kept in the chain's records (the record types your manifest adds), or in a store that you run. You declare a store that you run, and you look after it.
- **What App Hosting keeps:** for each chain that your hosted app serves, it keeps the connection: the chain's address, the secrets its install made, and its key's id. It keeps these in an encrypted table that belongs to your app, with the short claims a scheduled run takes on a chain. It keeps no chain's sales or customers. For anything else, hosting gives your app no database and no lasting disk.
- **Which region:**
  - App Hosting and the App library run in AWS `us-east-1`. We add other regions when a customer needs its data there.
  - On your server, you choose the region: near the chain's site, and where the customer's data may be kept.
  - The chain's iVendNext runs where CitiXsys hosts that chain's subscription. For a given chain, ask your partner manager.

## 5. The three directions of a call, and which endpoint, key and secret each uses

![Calls go three ways. One: your service calls the iVendNext API at the chain's address, with your app's key, as your app's user. Two: the chain's iVendNext calls your service, for a till key, a check at Pay or a Desk button, at your one address, signed with that chain's secret. Three: your service calls an outside system, such as a loyalty or telecom system, with that chain's account for it.](img/call-directions.svg)

| | From | To (the endpoint) | Proved by |
|---|---|---|---|
| **1** | Your service | The iVendNext API, at the chain's address: `https://<chain site>/api/…` | Your app's key, as your app's user, with one narrow role |
| **2** | The chain's iVendNext (a till key, a check at Pay, a Desk button, a webhook) | Your service, at your one address: `https://<app>.ivendnext.app/…` or an address on your server | A signature made with **that chain's secret**, and the header that names the chain's site |
| **3** | Your service | An outside system (a loyalty system, a telecom company, an ERP) | That chain's account for it |

Other platforms call direction 2 a webhook or a callback. In iVendNext, it is a till key, a check, a Desk button or a webhook. Read the other way round, it is also the event feed, which your service pulls.

## 6. One app, many customers: why calls never collide

![Two retail chains press the same key at the same moment. Each press is a separate call: chain A's names chain A and is signed with A's secret, chain B's names chain B and is signed with B's secret. Two copies of your one service answer them at once. Each copy checks the call with that chain's secret, taken from the retailers' connections, and answers from that chain's data only. A call signed with another chain's secret is refused. Your service keeps nothing between calls, or keeps it by retailer.](img/two-chains-same-press.svg)

Two cashiers at two chains press your key in the same second. There is no conflict:

- **Each press is a separate call.** The call names its chain's site, and it is signed with that chain's secret, which was made when that chain installed your app. Your service checks the signature with that chain's secret before it reads anything, and it answers from that chain's data only. Your service refuses a call signed with another chain's secret, or a call from a site your app does not know.
- **Several copies run at once.** A hosted function runs up to 10 copies at the same moment. A hosted container runs one copy, or two on the Managed plan. Each copy handles each call separately.
- **The design rule.** Keep nothing between calls, or key it by retailer. A call for one chain must never read a value that a call for another chain left in memory. The kit's template does this for you: each chain's connection is one row, keyed by its site.

So a multi-tenant app needs nothing special from you beyond the template's handshake: one service and many chains, with each call checked and answered separately.

## 7. How many apps, how many boxes

![One chain needs four things. As one app: one manifest carrying two till keys, a check at Pay, three record types and a Desk button, served by one service at one address; one version, one consent, one removal; on App Hosting one box at one price, free when it runs only when called and is listed in the App library. As four apps: four manifests and four services; four versions, four consents, removed one by one; on App Hosting four boxes at four prices; on your server they can share one container. A separate copy for one chain only when you choose it.](img/four-needs-one-app-or-four.svg)

A customer asks you for four things. Do you build four apps in four containers, or one?

- **Usually one app.** One manifest can carry many till keys, checks, record types, fields and Desk buttons, and one service at one address serves them all.
- **No container for each customer.** One app serves every chain that installs it (section 6).
- **On App Hosting, each app is one box,** priced per app (Starter $49, Standard $129, Managed $399 a month). An app that runs only when called is free once the App library lists it. Four apps on App Hosting are four boxes and four prices.
- **On your server,** apps can share one container if you want them to. That is your design.
- **Split only what changes separately.** Separate apps have separate versions, separate consent screens and separate removal, so a chain can remove one app and keep the others. That is the reason to split, not the box.
- **A copy for one customer,** only when you choose one: when that customer needs separate rules or separate release dates, or when its contract asks for it.

## 8. How your app reaches the customer's iVendNext

- **The install creates your records.** The chain's administrator installs your manifest, and iVendNext creates each record type, field, role and button that it lists. A new version is an update, not a schema migration that you run.
- **The install makes a user for your app.** The install makes this user if your manifest has an event feed, or lists in `app_user_rights` the till rights that its user needs.
  - The user is `<app>@integration.example` (or `@integration.invalid`, where an install before release 27.1.0 made it). It works through the API only, and it has one role, `<PREFIX> Integration`.
  - The install gives that role read on every record type that your app's feed follows (POS build `2.1.0.691` or later). Any right beyond a read is a `role_rights` entry in your manifest: the chain grants none.
  - With `app_user_rights`, the install also gives that user a Retail Permission with only those rights, *Is Device User* (called *Is POS User* before iVendNext release 26.12.0), a row for every store and a Shift Profile (POS build `2.1.0.682` or later).
  - Nobody makes or chooses this user, and nobody can sign in with it. The hosting decides whether the chain's user license counts it, and has not yet confirmed it. A site at its user limit refuses the install, and names the license ([the event feed recipe](../recipes/event_feed.md)).
  - An app with no event feed that still calls the API gets a user that the chain makes for it ([the integration user recipe](../recipes/integration_user.md)).
- **The site connects to your service.** For an app on App Hosting that a chain installs from the App library, the chain's site connects automatically once the app is installed. It sends your service its library key, its address and the secrets the install made, including the key of your app's user. For a service on your server, the chain sends you those manually.
- **Then the three directions run.** Your service calls the API. The till calls your service at a till key or at Pay. The event feed tells your service what changed (a sale, a return, a record) when your service reads it.

## 9. Publishing does not give us your repository

![Who sends what to whom. One: you publish your app to the App library with ivn or My apps. Two, only if CitiXsys runs your service: the hosting builds each version from your app's folder, never your repository. Three: the App library shows your app on its public list or on one chain's Made for you shelf. Four: the chain's administrator reads what it will change, ticks "I agree" and installs. Five: the chain's iVendNext connects to your service, handing over its address, its key and the secrets the install made. Your repository stays yours.](img/publish-and-host.svg)

Neither publishing nor hosting gives us your repository.

- **Publish:** `ivn publish`, or **Publish** on My apps, uploads your app's folder and puts its manifest and card on an App library shelf ([Publish your app](../site/pages/publish.md)).
- **Hosting:** only if CitiXsys runs your service. Publishing orders the hosting and asks for the plan the first time. The hosting builds each version from that folder. It never builds from your repository, and it has no access to it. An app on your server pays us nothing: run the folder at any public https address.
- **The customer installs with consent.** The chain's administrator presses **Install**, and reads what the app will change, which iVendNext writes from your manifest. Then the administrator ticks **I agree** and presses **Install**.

## 10. What the customer sees

- **The administrator** finds your app in the App library and reads its card: what it does, where it sends data, and whether it needs a key. The administrator presses **Install**, reads what the app will change, ticks **I agree** and presses **Install**. Everything the app adds is on from that moment, for every store. Then the administrator gives their staff the roles. *Connected apps* lists every app installed.
- **The cashier** sees your till key on the till, or your answer at Pay (allowed, refused in your words, or a question to ask the customer). The cashier never sees where your service runs.
- **When your service is down or late:** the till keeps selling.
  - A till key tells the cashier it *did not answer in time* or *could not finish*, and that *nothing was added to the sale*.
  - A check at Pay does what your manifest says for when your service is down: it allows the sale, or refuses it until your service answers.
- **When the till is offline:** the till dims a till key, and the sale goes on without it. A check at Pay applies the same answer as when your service is down. A sandboxed function still runs on the till.

## 11. Words we use

| You may say | In iVendNext |
|---|---|
| tenant, instance, customer environment | the chain's iVendNext site (the retailer's site) |
| plugin, extension, add-on | app |
| deployment, provisioning | `ivn publish`, or **Publish** on My apps (the hosting builds it, when CitiXsys hosts your service) |
| schema migration, database migration | the manifest install, or an update to a higher version |
| webhook, callback | a till key, a check, a Desk button, a webhook, or the event feed |
| API credentials, service account | your app's user and its key |

## Technical notes

Each claim above, with the page or code that proves it:

- **The one idea,** and nothing of yours inside the site: [chapter 3](03_ladder_and_never_list.md), the four rules.
- **What a manifest can add:** [chapter 7](07_manifests.md) and the manifest's checker, `tools/manifest/`.
- **The sandboxed function** and its two extension points: [the Wasm kit](../tools/wasm_kit/README.md).
- **A function or a container,** and the 15-minute line: [`tools/deploy_app/`](../tools/deploy_app/README.md). A function runs Python 3.13 on ARM64, with 512 MB and 10 seconds per press (up to 900 on a schedule), and at most 10 copies at once.
- **Copies for each plan:** `tools/deploy_app/plans.json`, each plan's `enforced.instances` (Starter 1, Standard 1, Managed 2). App Hosting enforces the same file.
- **Region:** `tools/deploy_app/plans.json`, `regions` (`us` = `us-east-1`) and `regions_on_request`. `deploy_app.py` refuses a region that the hosting does not serve.
- **One box for each app:** each hosted app has a separate address, image registry or package folder, secrets, logs and firewall rule ([`tools/deploy_app/`](../tools/deploy_app/README.md)). The hosting writes one listener rule for each address.
- **When hosting is free:** the hosting takes no charge for an app that runs only when called (a function without a schedule), and that the App library lists as that maker's app. That covers all its copies, the sandbox copy included. If the hosting was already billing, the billing stops at its next renewal, and nothing already paid is refunded. The hosting always charges for a function with a schedule and for a container. The plan prices: `tools/deploy_app/plans.json`, `price_usd_month`.
- **The connections table** (the shops table in the code): `tools/app_template/service/shops.py`, `connect()`. For each site, it has the call-back address, the secrets and the previous set, the library key's id and kind, and when the site connected. On App Hosting, the table belongs to the app, and it is encrypted at rest.
- **What a function keeps between runs:** nothing but a copy's `/tmp` while that copy runs, as a cache only.
- **The handshake** and the secret for each chain: [the app template](../tools/app_template/README.md) and [the install page](../contracts/pages/package_install.md), §10 (`POST /ivendnext/connect`, `/disconnect`, the `X-iVendNext-Site` header, 401 for an unknown site or another site's secret).
- **The signature:** `base64(HMAC-SHA256(secret, "<timestamp>.<raw body>"))`, with five minutes of clock skew ([the signature](../contracts/pages/remote_till_key.md)).
- **The app's user:** the install makes it for a manifest with an event feed ([the event feed recipe](../recipes/event_feed.md); [chapter 7](07_manifests.md)).
- **Consent and declared addresses:** `allowed_urls` and the install's one consent ([chapter 7](07_manifests.md)).
- **What the cashier reads:** [till keys](../contracts/pages/remote_till_key.md); a check's `down_answer` ([chapter 7](07_manifests.md); sample [S18](../samples/s18_rule_guard/README.md), *Where it shows*).
- **Publishing and hosting:** [Publish your app](../site/pages/publish.md).

**Next:** [Build your first app](../site/pages/first_app.md), from a sample to your customer in six steps.
