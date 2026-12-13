# What you can use: API endpoints, record types, fields and screens

This page is the developer's map. It answers the questions a developer asks before building on iVendNext:

- Which API endpoints can my app call?
- Which record types and fields can it read and write?
- What does iVendNext call on my service?
- What can a manifest add? (A manifest is a file of data that adds record types, fields and screens to a retailer's iVendNext.)
- Which screens can I make?

Each part is a table that links to its detail. The site builds each table from the kit file that defines it. When a name or a quoted sentence no longer matches its source, the site's build fails until the map matches again.

**Watch:** [What an app can plug into](https://youtu.be/9bY6Xw3jW34), this page's four parts walked through.

**The four parts:** [(a) iVendNext endpoints your app calls](#a-ivendnext-endpoints-your-app-calls) · [(b) endpoints iVendNext calls on your service](#b-endpoints-ivendnext-calls-on-your-service) · [(c) what a manifest can add](#c-what-a-manifest-can-add) · [(d) screens you can add](#d-screens-you-can-add) · and [every record type with its fields](site:records/index.html).

**Calls go three ways.** Your service calls iVendNext's endpoints at the retailer's address, with your app's key (part a). iVendNext calls your service's endpoints at your one address, and signs each call with that retailer's secret (part b). Your service may also call an outside system with the retailer's account for that system, and iVendNext never sees those calls. Everything inside the retailer's iVendNext is data that your manifest declares (part c), never code.

## (a) iVendNext endpoints your app calls

Every API endpoint your service calls on a retailer's iVendNext: the record calls, the iVendNext methods, the event feed and reports. The site builds this table from [`api/openapi.yaml`](../../api/openapi.yaml) and [`api/README.md`](../../api/README.md).

{{map: calls}}

## (b) Endpoints iVendNext calls on your service

One row per extension point, from its contract page in [`contracts/`](../../contracts/README.md): when it fires, what it sends, what you answer, its time limit and what the cashier or user sees. How the extension points fit together, and how to ask for a new one: [chapter 9](../../guide/09_points_and_requests.md).

{{map: points}}

## (c) What a manifest can add

{{map: manifest}}

## (d) Screens you can add

The screens an app can show: on the till, in the back office (Desk) and as a separate page. Your JavaScript never runs inside our screens. Your screens come through these doors (rule 4 of [chapter 3](../../guide/03_ladder_and_never_list.md)).

{{map: screens}}

## Record types and fields

Every record type an app commonly reads or writes, with each field: its type, whether it is required or read-only, and what it links to. [Record types: what your app can read and write](site:records/index.html).

---

**Next:** [Build your first app](first_app.md).
