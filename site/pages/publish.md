# Publish your app

Make your app, try it on a site you pick, send it to your customer and list it for every retailer, on [My apps](https://developer.ivendnext.com/apps) or with the `ivn` command. New to it? [Build your first app](first_app.md) takes you from a sample to your customer in six steps.

**Watch:** [Publish your app](https://youtu.be/OyY6u_dBsuc), to one customer and to every chain, then the next version and going back.

## The steps

**Make it.** On My apps, **New app**, or from a terminal:

```bash
ivn new acme_bins --from s2
```

It makes one app from one sample or several.

**Try it on a site.** On My apps, the button names the site: **Try on** *your site*. **Change** picks another of your company's sites. **My sites** adds any iVendNext site you administer, labels it and makes it your default. In a terminal, run `ivn try`, or `ivn try --site <address or label>`. `ivn sites` lists your sites and `ivn sites add` adds one.

What Try does depends on the site:

- On a site we gave to you or your company, or a site you added with an API key made there on your user, Try shows what installing the app changes. It then installs the app in one press and tests each connection.
- On a site you added without a key, Try gives you a shelf key. That site's administrator installs the app from **App library** and tests it with **Test connection**.

The finished screen says where the app went, with **Open Desk** and **Open the till**. Trying is free, and it asks for no key, no plan and no card. If you have no site, [request one](sandbox.md).

**Publish it to a customer.** On My apps, **Publish**, then **To a customer**, or:

```bash
ivn publish --to retailer.ivendnext.com
```

It puts the version on the customer's shelf and prints the message to send their administrator, with the key in it. An app that CitiXsys hosts connects automatically when the customer installs it. From the second version on, **To a customer** on My apps sends the version to every site the app is already on, so you type no address. To add a site, name it with `--to`. `--to` takes a label too (`ivn publish --to "Acme live"`), and Publish on My apps lists your sites labeled *live* for you to tick. On a live site you added with its key on **My sites**, **Install now** (or `--install`) shows what installing the app changes, and installs it there in one press.

**List it for every retailer.** On My apps, **Publish**, then **To everyone**, or:

```bash
ivn publish --public
```

It lists the app in the [App library](https://library.ivendnext.app). The first time, the listing waits for one approval from us, and the command says so. The card's fields go in `app.json`'s `card`, and the command asks you for them once. For the guide link, any https page will do: your repository's README is enough. We list a later version at once, unless it does more than the version before (a new outside address, or an outside service with a separate user). That version waits for one approval again.

A version that has reached a customer never changes. Any change to what it installs needs a higher version.

## What a retailer sees

Each listed app has a card in the App library: what it does, who uses it, whether it is free or needs a key, whether anything leaves the retailer's iVendNext, the industries it is for, and a link to the app's guide. Browse the cards at [library.ivendnext.app](https://library.ivendnext.app).

The retailer's administrator presses **Install**, reads what it will change, ticks **I agree** and presses **Install**. Everything the app adds is on from that moment, for every store, and the administrator gives staff the roles. Only the choices that belong to the retailer stay off until the retailer makes them, and the install screen lists them. A paid app asks for its key first.

## What it costs

- **Trying:** free.
- **An app with no service of ours** (lists, fields, workflows, Desk settings): free. We run nothing for it.
- **An app with a service we host,** per month: Starter $49, Standard $129, Managed $399. We bill monthly by card, and you can cancel at any month end. A customer may order production hosting through their account team.
- **One that runs only when called** (a till key, a check at Pay, a webhook, which is a call iVendNext sends to your service when something happens), once it is listed in the App library: free, for all its copies, sandbox included. The billing stops at its next renewal, and we refund nothing already paid. Until it is listed, it pays its plan.
- **An app on your server:** nothing to us. Run the folder at any public https address (`ivn package` writes `package.zip` for your function host).

## More you can do

- **Copy and sell one of our apps.** Most apps iVendNext lists in the App library start as working code in this kit, and each such app's page links that code: copy it, change it, put your company's name on it, and sell it. [Build your business on iVendNext's apps](business.md).
- **Publish from a build server.** `ivn token new <name>` makes a token and shows it once. On the server, put it in `IVN_TOKEN`. If you lose a token, revoke it on My apps > Tokens, in one press.
- **Send the next version.** `ivn push` checks the folder and uploads it as the next draft. `ivn status` says where the app stands: the version on our server, each site it runs on, and any newer sample version. Pressing **Try on** again for a version already tried on that site tests the site again and installs nothing twice.
- **See where it runs.** The app's page on My apps lists **Where it runs** (each site and its version, with **Remove this site**) and **Versions**.
- **Go back to an earlier version.** On My apps, press **Go back to this version** on the version you want. It shows what going back does and which sites get it. **Go back** then publishes it and gives you the message for each administrator. In a terminal, `ivn rollback <version>` publishes an earlier version's content as a new, higher version. Each customer's administrator presses **Update**.
- **Keep your copy up to date.** `ivn pull` brings in the server's latest draft and keeps your changes. `ivn take <sample>` takes a sample's newer version.
- **Hand the app to another company.** `ivn handover <word>` asks for the app's name first. The other company accepts on their My apps, and their card pays from the next month.
- **Everything else `ivn` does** is in [its README](../../tools/ivn/README.md).
