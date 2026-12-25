# Samples

Start here when you want working code to begin from. A sample shows one way into iVendNext, once, with its tests. Pick the sample nearest to your project, run it against your sandbox, and change it. A reference app is a whole product built through those ways in. Each card's command makes an app: put your company's first word in place of `acme`.

The samples are grouped by the job they do, under the same jobs as the [App library](https://library.ivendnext.app/apps). Where a sample is also an app in the library, it sits under that app's job. A sample with a [planning tool](../../recipes/planning_tool.md) (a screen where someone decides ahead, such as what to buy or prepare) is under *Planning* as well as under its own job. Narrow the list by words, job, industry and way in, together; the way in is how the app reaches iVendNext, such as a till key or a manifest. With an industry chosen, its own samples come first in each group. The page's address keeps your choice, so you can send the list you see as a link.

{{samples: cards}}

## Reference apps

Two reference apps have a repository so far. The CitiXsys Consulting Team builds them with this kit, on a sandbox made the same way as yours. Both have a brief and nothing to download yet. When the team finds something missing, they send it to the kit through the same [feedback forms](feedback.md) that members use.

{{reference-app: Quick-commerce hub | A store's iVendNext site and a quick-commerce marketplace kept in sync: orders arrive as sales orders, stock goes out, and staff pick and pack from an order board. | Outside app, Till key, Manifest, Desk action, Partner page | Brief ready | quick-commerce-hub}}
{{reference-app: Third-party logistics and shipping | The warehouse side of an order: a pick route from a sales order. | Outside app, Till key, Manifest, Desk action, Partner page | Brief ready | 3pl-shipping}}

## Where a sample ends and a reference app begins

| | **Sample** | **Reference app** |
|---|---|---|
| Home | a folder in the kit, `samples/` | a separate repository in the `ivendnext-developers` organization |
| Size | shows one door (sometimes two), once, with its tests | a complete product that combines several doors, with a brief, a manifest, a service, a stand-in for the far side, tests and docs |
| You use it to | copy a piece into your app | start a product: fork the whole repository, once it is open |
| It counts as one when | we merge its change into the kit | its repository exists; we call it *Ready to copy* once we deliver it through the kit only |
