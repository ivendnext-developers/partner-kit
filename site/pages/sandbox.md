# Request a sandbox

A sandbox site is an iVendNext site that we host for your company. You build and test on it before you touch a customer's site. You choose its made-up demo data: [Demo data for your sandbox](demo_data.md). A sandbox comes with the iVendNext partner program. A company that is not a partner yet can still ask. When the request names the company, our partner team receives it as a partner application.

- **One free sandbox for your company.** Every developer of your company sees it on **My sites** and can try apps on it.
- **For customer work:** add your customer's test site on **My sites** with a key you make there. Try then installs your app there in one press.
- **Sixty days with no sign-in:** a sandbox we give out goes back to us if nobody signs in to it for 60 days. **My sites** shows the date under it, and anyone who works on the site starts the 60 days again.

Your site's address looks like `sandbox-partner-13.staging.ivendnext.com`. It is on the home page of your partner portal (the website where partners work with us), and on **My sites** for your developers.

## How to ask

Fill in the sandbox request form on ivendnext.com with your **work e-mail address**. The address you use decides what happens next. We reply to that address by e-mail within minutes.

| You are | What happens |
|---|---|
| An owner or a member of a partner company, on the partner portal | The e-mail says where your company's sandbox is: on your partner portal home. For another one, an owner presses **Ask for another sandbox** there. |
| A developer at a partner company, asking from an address at your company's domain | The e-mail carries a link. Open it, enter your GitHub login and confirm it is yours. The next time you sign in to My apps with GitHub, you are in your company, and its sandbox is on your **My sites**. We tell your company's owners that you joined. An owner can remove a developer on the partner portal, under **People**. |
| Anyone else: a personal mailbox such as Gmail, or a company we do not know yet | If you name your company on the form, your request becomes a partner application and our partner team writes to you. If you do not, the e-mail links the partner application. |

If you are already an iVendNext customer, ask your account manager for your test site instead of using the form.

If your company already works with us, ask on the form before you press **Set up my company** on My apps. That button makes a new, separate company there, and nobody can move a person from one company to another. The link in the e-mail adds you to your existing company.

Some developers have company addresses at a public mailbox, or at a company domain we do not know. An owner adds them instead: on the partner portal, open **People**, press **Add a developer** and enter the developer's GitHub login. If your company joined before the partner portal existed, our partner team writes to you.

If you have no GitHub account, make a free one in two minutes with any e-mail address.

[Open the sandbox request form](https://www.ivendnext.com/developers/sandbox/)

## When access comes

Your company's first sandbox comes when our partner team approves your partner application. It appears on your partner portal home, where everyone from your company sees its address. Your owners also see its logins: an administrator's, a store manager's and two cashiers'. The logins show until an owner presses **I have saved it**, so save the administrator's login before that. The manager's and the cashiers' logins stay under **Show its logins**. A referral partner's owner first accepts the iVendNext Developer Terms there.

**It arrives with a demo chain loading.** The demo chain Multi-category retail is ready to sell about three minutes after the approval. The card says *Getting your demo chain ready*, then *Ready to sell*. Once the logins work, the card shows the manager's and the cashiers' logins, each with its role and till ID.

**To sell,** open the till: the site's address followed by `/pos`. Tap **Use your password instead** on its first screen. Sign in as a cashier with the till ID and password shown. Open the day (the till asks for the cash in the drawer) and ring a sale.

**To change the demo chain,** an owner resets or removes it, or loads another (Electronics and phones only after this one is removed), under **Demo data** on the same card. Your developers do the same under **Demo data** on **My sites**. A further sandbox for an owner arrives the same way. A sandbox given to a developer starts empty, and the developer chooses its demo data.

Every developer of your company sees the site on **My sites**, named after your company. Try on My apps installs on it, and `ivn sites` lists it. There is no key to paste.

A sandbox given to you as a developer is yours, and it is your default. **Show its logins** on **My sites** shows its administrator's login once, so save it then. Press **Demo data** there to load a demo pack. The pack's logins stay under its **Show its logins**. Your colleagues see the sandbox under your name.

## Another sandbox

Your company's sandbox is free. For a customer's work, add your customer's test site on **My sites**. You test on their data and settings, and it costs you nothing. For another sandbox, press **Ask for another sandbox** on **My sites**, with a line on what it is for if you like. Our partner management team approves it. It then appears on your **My sites** with its logins, shown once, and becomes your default. Until then, **My sites** shows the day you asked. A company that has no partner account with us yet uses the sandbox request form instead, and the button opens that form. A partner's owner asks on the partner portal home.

## Sixty days with no sign-in

A sandbox we give out goes back to us if nobody signs in to it for 60 days, and we reset it for the next company. **My sites** and `ivn sites` show the date under it: *Goes back to the pool on ⟨date⟩ unless someone signs in to it.* Anyone at work on the site, a cashier on the till or a manager in Desk, starts the 60 days again. When it goes back, it leaves your list, and so does any key you added for it.

## Connectors on your sandbox

A new sandbox carries iVendNext POS, iVendNext Handheld, iVendNext Loyalty and iVendNext Payments Core. Building for a customer on WooCommerce, Acumatica or Sage 300? Write to our partner management team at partners@citixsys.com with your sandbox's address and the connector you need. We add it to your sandbox and reply with the app's setup page on docs.ivendnext.com. The other system's own account is yours to bring: a test WooCommerce store, an Acumatica test instance or a Sage 300 test server, never your customer's live one.

Building a payment or wallet connector? Ask the same way for the payments Remote Connector: [Your own card or mobile-money connector](../../recipes/payment_connector.md).

## Your sites and your customers' sites

**My sites** lists every site your company tries on and publishes to, and adds any iVendNext site you administer: a customer's test site or their live site. Type its address and paste an API key that you make on that site, on your user. Your user needs the System Manager role. To make the key, open your *User* record, its *Settings* tab, *API Access*, *Generate Keys*. Never make the key on the Administrator user: making keys there replaces the Administrator's secret. Without a key, the site's administrator installs your app in **App library**, with the shelf key that Try shows.

Label each site with the customer's name and *test* or *live*. A *test* site gets what you try: with its key, Try installs there in one press. A *live* site (*live*, *prod* or *production* in its label; never one of our sandboxes) gets what you publish, and Try never installs there. So label a customer's live site *live* in the same step that you add it (**Label** on *Add a site*, or `ivn sites add --label`). On a live site you added with its key, **Install now** shows what installing a published version changes and installs it in one press. In a terminal: `ivn sites add`, `ivn sites label`, `ivn sites use` and `ivn sites remove`.

## What you receive

{{include recipes/hosted_sandbox.md#What you receive}}

## What is on your site

{{include recipes/hosted_sandbox.md#What is on your site}}

## The limits

{{include recipes/hosted_sandbox.md#The limits}}

When it arrives, [build your first app](first_app.md). The full recipe, with your first hour on the site, is [The hosted sandbox site](../../recipes/hosted_sandbox.md).
