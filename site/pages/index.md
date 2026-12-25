# Build on iVendNext

CitiXsys builds [iVendNext](https://www.ivendnext.com), the open retail platform.

The guide on this site shows how to build the behavior a customer wants on iVendNext, without changing iVendNext itself. It is for anyone who builds for an iVendNext customer: an iVendNext Partner and its developers, a licensed customer's IT team, and the CitiXsys Consulting Team. The CitiXsys Consulting Team is our team, and it uses this same guide.

**New here?** Read [Before you start](first_app.md#before-you-start) first. Nothing of iVendNext goes on your computer: we host your sites in the cloud. That page says what you need, and gives one line that gets your terminal ready. Then read [How it all works](../../guide/01a_how_it_all_works.md), which takes ten minutes. It explains where your app runs, where the data is kept, and why each customer's data stays separate.

**Want a site with data in it?** A sandbox is a site of your own to sell on and to show a customer. [Load a made-up retail chain](demo_data.md) on it: stores, tills, people, items with photos, stock and past sales.

[Build your first app](first_app.md) · [Request a sandbox](sandbox.md)

> The site builds every page from the kit's guide. Chapter 9 lists each extension point (a fixed question that iVendNext asks your service at a set moment, such as Pay), and every chapter says what the kit has proven and what it has not.

## Three ways in

- **A customer sent me a list of needs.** Find each one in the [needs catalog](../../needs/README.md), or go straight to its [A to Z list](../../needs/README.md#a-to-z) of what customers ask for, in the words they use. Each card says whether you can build it today, by which door (the way your app reaches the retailer's site: settings, a manifest, an outside app, a till key, an extension point and others), from which recipe, and what to tell the customer. Then [plan the project](plan.md).
- **I know what I am building.** [Learn the kit](learn.md): the ladder, the recipes, the samples and your sandbox.
- **I am new.** [Build your first app](first_app.md), from a sample to your customer in six steps. [Request a sandbox](sandbox.md) · [Host with CitiXsys or on your server](apps.md).

## Samples for your customer's industry

Working code to start from, already narrowed to one industry. Each list, and the number on its link, holds the samples made for that industry and the ones that fit every industry. On the page you can narrow it further by job, such as *Stock* or *Planning*.

{{samples: industries}}

## What you can build

You build the behavior a customer wants, without changing iVendNext itself:

- the customer's rules at the till;
- the customer's records in iVendNext Desk;
- links to the customer's other systems;
- reports and approvals;
- an AI assistant that runs on the user's key.

[Chapter 1](../../guide/01_welcome.md) says what each means, and the [needs catalog](../../needs/README.md) answers need by need. [Chapter 16](../../guide/16_possible_not_possible.md) gives the limits to know before you quote.

## Build your first app, in six steps

1. **Sign in** with GitHub.
2. **Make the app,** blank or from the sample nearest your customer's need.
3. **Change it.** One file, `manifest.json`, for most apps.
4. **Check it.** The same checker your customer's install runs.
5. **Try it on a site.** Pick a site, or add one. It asks for no key, no plan and no card.
6. **Publish it to your customer.** They install it in one press.

Each step is on [Build your first app](first_app.md), with its commands.

## The ways in, simplest first

{{include guide/03_ladder_and_never_list.md#The ladder}}

## The four rules

{{include guide/03_ladder_and_never_list.md#The four rules: what every build keeps, and why}}
