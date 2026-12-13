# Build your business on iVendNext's apps

Most apps that iVendNext lists in the App library start as working code in this kit, and each such app's page links that code. When your customer wants one of them to work their way, copy it, change it, put your company's name on it, and sell it. iVendNext's products in the library, such as iVendNext POS, its payment apps and its connectors, are not kit code, and you cannot copy them. The code costs you nothing, and what you build is yours.

[Copy one of our apps and adapt it](../../recipes/make_it_your_own.md) · [Become an iVendNext Partner](https://www.ivendnext.com/partners/apply/) · [Browse the apps you can start from](https://library.ivendnext.app)

## What you sell

Our app is the version most retailers need, free to every iVendNext retailer, and often part of why a retailer chooses iVendNext. Your business is everything around the fit:

- **Your customer's version.** The app works the way this customer works: their fields, their rules, their screens, their links to other systems. You set its price.
- **Setting it up.** You install it, fill its records, train the team, and take it live store by store.
- **Changes over time.** A new store, a new rule, a new report: the customer comes back to you.
- **Support and hosting.** You support what you deliver. Run its service yourself, or with us, and charge your customer what you choose.

The next retailer with the same need can buy the same version from you. When it suits many retailers, list it in the App library for every iVendNext retailer, with your company as its maker, after one review by us.

## What stays yours

- **Your code.** It stays in your repository, private if you like. We never take your repository. To deliver your app, we take only the app folder you upload (without `.env` files, `.git` and caches) and, if we host it, what we build from it.
- **Your name.** Your company's first word (for example `acme`), which we give once. Every app you name under it is yours, and no one else can take a name under it.
- **Your customer.** You lead the customer and keep the account.
- **Your price.** You set it and you invoice it.

## How we work with you

- **We build the standard version.** The version that one customer wants is yours. We add to our apps what every retailer with a need shares. A customer's particular way of working is your business, not ours.
- **Local systems are yours to connect.** A local ERP or accounting system, a local payment gateway or wallet, a loyalty provider, a messaging gateway, a local delivery app: we give you a starting point for most of them ([Starters for local work](starters.md)).

## Our two promises

- **The services are always yours.** We never sell implementation, customization or support to a customer a partner covers, apart from two cases set out on [What iVendNext builds](roadmap.md#our-two-promises).
- **Partner first in the App library.** Where your listed app already answers a need, we build no free app against it, and we feature yours. You may claim a need from our roadmap before we start it, and then we do not start it for 90 days.

**The limit we accept.** A free standard app does remove the product sale of that exact need. We accept that because a free standard version brings more retailers to iVendNext for partners to implement. So we say in advance what we will build, what we give you a starter for and what is yours: [What iVendNext builds](roadmap.md).

## The path

1. **Become an iVendNext Partner.** Fill in the [partner form](https://www.ivendnext.com/partners/apply/), and we talk to you first. For a sandbox site for your company, [request a sandbox](sandbox.md).
2. **Register your company once.** Sign in on [My apps](https://developer.ivendnext.com/apps) with GitHub and press **Set up my company**. It suggests your company's first word.
3. **Start from an app.** An app that starts as kit code has a page in the App library that links the sample it was built from: `ivn new acme_bins --from s2`.
4. **Make it your customer's.** `ivn new` makes it yours, under your company's name. Then change what your customer needs. Your AI assistant can do much of this: point it at the kit's [`AGENTS.md`](../../AGENTS.md).
5. **Check it and try it.** `ivn check` runs the same checks your customer's site will run, before anyone sees your app. `ivn try` installs it on your sandbox in one press. On another site you add, that site's administrator installs it in **App library**, with the shelf key that Try shows.
6. **Deliver it.** For one customer, publish it to that customer's *Made for you* shelf. You need no approval from us. Their administrator installs it from their App library and accepts what it does.
7. **Host its service, if it has one.** Run it on your cloud, or on iVendNext App Hosting at `<your app>.ivendnext.app` ([Host with CitiXsys or on your server](apps.md)).
8. **Sell it again.** To your next customer, or to every iVendNext retailer through the App library, after one review by us.

Every command, with *Bin locations* as the worked example: [Copy one of our apps and adapt it](../../recipes/make_it_your_own.md).

## What it costs

| Item | What you pay |
|---|---|
| The kit and the code of every iVendNext library app that starts as kit code, under the Apache 2.0 license: copy it, change it, sell it, keep your changes private; keep its license notice | Free |
| Becoming a partner, registering your company, your sandbox site | Free |
| Delivering to a customer's *Made for you* shelf, or listing in the App library | Free |
| Running your app's service on your cloud | Only your cloud provider. You bill your customer |
| Running it on iVendNext App Hosting, when it runs only when called (it only answers presses, such as a till key, a check or a button) and its listing in the App library is approved | Free: all its copies, sandbox included. If it was billing, the billing stops at its next renewal, and we refund nothing already paid. You bill your customer what you choose |
| Running any other app on iVendNext App Hosting, if you choose | $49, $129 or $399 per app per month, by plan ([the plans](apps.md)). You bill your customer what you choose |

Your customer pays its iVendNext subscription as usual.

## We keep supporting you

- **The platform is ours to support:** the ways in and their versions, the install, the App library and the hosting. These are versioned contracts: from the general release, each version of what your app relies on is served for 12 months after its successor ships ([the changelog](../../CHANGELOG.md)).
- **Our code comes as is, under its license,** and we fix its faults in the kit like any other. You support what you deliver to your customer.
- **Ask when you need something.** A missing door, a gap in a recipe, a sample you need: the [feedback forms](feedback.md) reach the team that builds the kit. Help and your account manager are there for everything else.

> **Why we do this.** Every app a partner builds makes iVendNext a better choice for the next retailer, and that retailer runs on iVendNext. Your business growing is how ours grows.
