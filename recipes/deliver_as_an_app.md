# Deliver every customization as an installable app

Every customization you agree with a customer is built and handed over as an installable app: a rule at Pay, a screen, a link to their system, a script. Settings you make on the site's own screens (fields, roles, print layouts) go to production at the go-live sign-off; code and scripts do not, so they ship in an app. This recipe is for an iVendNext Partner, or a customer's own team, who is taking a customer live.

**Why.** iVendNext Switch (the guided go-live, [Take a customer live with iVendNext Switch](https://docs.ivendnext.com/docs/ivendnext-switch/take-a-customer-live-with-ivendnext-switch)) lists each app under **The customer's solution**, checks it on the test site and on production, carries its business cases into the customer's UAT, and will not sign off the go-live while a customization has no app named.

## Steps

1. **List each customization as its own row** in the blueprint's section (b), with the door you chose. One customization is one row; write each app it ships as.
2. **Build it as an app.** A person who does work through an app signs in as themselves; the app's own user is only for the app's machine work. Each app page does one job ([Who may open your page](partner_page.md#who-may-open-your-page)). Start from the nearest sample or from [a copy of one of our apps](make_it_your_own.md). Your own records and formats, as data, are a **manifest** ([Ship your data in a manifest](manifest.md)).
3. **Test it** on your sandbox, then on the customer's test site once Switch has loaded it. Write its business cases as you test, one line each: *what to do → what it gives*.
4. **Publish it to the customer's test shelf**, as [Copy one of our apps and adapt it](make_it_your_own.md) step 6 shows. A shelf for one customer needs no approval from us.
5. **Add its row in Switch**, at step 5 with the plan, in **The customer's solution**: its name, **What it is**, **Installable app** as the site names it, and its business cases. Press **Save the list**.
6. **Install it on the test site.** The customer's administrator installs an App library or kit app from the App library in iVendNext Desk; for an app of your own, iVendNext's people install it. Press **Read the apps again**, then record each row's result, *Passed* or *Failed*, at the customer's test.
7. **Production.** Our people install each app on production: ask your CitiXsys partner manager while UAT runs. The sign-off waits until production has every row's apps, and the cut-off load until each is connected.

A customer who moves a want to later gets **After go-live** on its row, with who agreed and when. Changing an app or its cases clears the row's result: run its cases again. After the sign-off the list is locked: ask our people for a change.

[Copy one of our apps and adapt it](make_it_your_own.md) · [The project blueprint](../kit/blueprint.md) · [Build your business on iVendNext's apps](../site/pages/business.md)
