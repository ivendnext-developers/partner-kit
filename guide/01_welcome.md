# 1. Welcome and the one path

This guide shows how to build a customer's behavior on iVendNext without changing iVendNext itself. There is one path for everyone who builds for an iVendNext customer: an iVendNext Partner, the IT team of a licensed customer, and the CitiXsys Consulting Team. The Consulting Team is our team, and it uses this same guide.

## When to use this guide

Use it before you quote a customer. First, place every need on the ladder (chapter 3). Most needs are configuration or an outside app, and a few need an extension point, a fixed question that iVendNext asks your service at a set moment in a sale (chapter 9). The [needs catalog](../needs/README.md) answers, need by need, what is possible. Chapter 16 gives the limits for every project.

## What you can build

You can build the customer's behavior without changing iVendNext itself:
- the customer's rules at the till: a warranty check, a member's balance, a refusal before payment;
- the customer's records in iVendNext Desk, such as warranties, bins or a loyalty ledger, with native screens;
- links to the customer's systems: an ERP, a web store, a warehouse system, a loyalty program;
- reports, approvals, print formats and labels;
- an AI assistant that works with the customer's data on the user's key.

Your work keeps working when we upgrade iVendNext, because it uses only published doors. A door is a published way for an app to work with iVendNext. [The changelog](../CHANGELOG.md) says how long we serve each version of a door. We upgrade every customer together, so a change that reaches inside our code breaks on the next release. That is why the doors exist.

## The path, in nine steps

1. Sign in on [My apps](https://developer.ivendnext.com/apps) with GitHub and set up your company ([Build your first app](../site/pages/first_app.md)).
2. [Request a sandbox site](../site/pages/sandbox.md). A sandbox is an iVendNext site where you build and test, with demo stores, tills and users. It is ready when it arrives: you paste no key and install nothing.
3. Learn the ladder: the six ways in, in order, and what is never allowed (chapter 3).
4. Write the project's blueprint. For each need, write down its rung on the ladder. Add a scale profile (stores × tills × products × sales a day) and a map of the systems the project connects.
5. Build with the recipes and samples. `ivn new <app> --from <sample>` makes the app, and `ivn check` runs the checks on your machine.
6. Try it on your sandbox. `ivn try` installs it there in one press. `--site` picks another site. On a site that we did not give you, its administrator installs the app in **App library**, from the shelf key that Try shows. It is free, and it asks you nothing.
7. Publish it to one site with `ivn publish --to <site>`, or for every retailer with `ivn publish --public` ([Publish your app](../site/pages/publish.md)). The customer's administrator installs it from the App library and consents once, to a summary that our code writes (chapter 7).
8. Before every upgrade, the customer's release gate runs against the new release ([the release gate](../recipes/release_gate.md)).
9. Tell us what is missing: an extension point, a recipe, a sample, a defect ([feedback](../site/pages/feedback.md)).

The path is the same for a three-store retailer and for a fifty-store chain. A large project's blueprint adds three things: a scale proof, a release gate in the customer's CI and, where an extension point is missing, joint work with us on that extension point. The project's needs decide this, not its size.

## What is refused, and why

You never put your server code inside a customer's iVendNext site. You never change money, overrides or our code. Chapter 3 has the rules, and [What an app may not do](../contracts/pages/what_an_app_may_not_do.md) lists every refusal. Your logic runs in one of three places:
- on your server;
- as data that the retailer installs and our code checks (a manifest, which is a file that declares records and rules as data);
- as a sandboxed function that we certify (a small sealed WebAssembly module that runs inside the sale), at the extension points that take one: the check before payment, and pricing ([the Wasm kit](../tools/wasm_kit/README.md)).

This keeps every customer on the same product, and it keeps every upgrade safe.

## When your service is down, and when the till is offline

Design for both from the first day:
- **Your service is down or slow:** the till carries on. For a till key that your service answers, the cashier reads that your app could not finish and that nothing was added to the sale ([till keys](../contracts/pages/remote_till_key.md)). Each extension point states in advance what the till does without your answer (chapter 9).
- **The till is offline:** the till does not ask your service; it dims the key, and the sale goes on. Your service catches up from the event feed once the sale reaches the server ([the event feed recipe](../recipes/event_feed.md)).

## Checking your work

Every chapter ends with the tests for its door, in its Technical notes. You can run three checks yourself: `ivn check` (the manifest checker and your app's tests), [the money kit](../tools/moneykit/README.md) and [the customer's release gate](../recipes/release_gate.md). When iVendNext installs your app, it runs the same manifest checker again, inside the site (chapter 7).

**Read next:** [Build your first app](../site/pages/first_app.md) · [3. The ladder and the four rules](03_ladder_and_never_list.md).
