# Extension-point request — ask for a new extension point, or for more from a published one

**For:** an iVendNext Partner, a licensed customer's IT team or the CitiXsys Consulting Team whose blueprint has a need that no rung of the ladder can meet. These forms are for members ([who can file](README.md)). **Reference:** the catalog of extension points (guide chapter 9, [The extension points, and how to ask for a new one](../guide/09_points_and_requests.md)).

An **extension point** is a fixed question that iVendNext asks your service at a published moment in a sale. It has a closed set of answers, and it states what happens when your service is down or the till is offline. It is the last rung of the ladder. Describe the **need**, not the mechanism. If a request needs money changed in a hook, an override or code inside the retailer's site, we read it as a request for another way to meet the need.

## When to use it

- Your blueprint has a row with no door, or whose door is marked *needs a point request*, after you tried to combine the doors you have (rung 6 of the ladder). In the issue, name the compositions you tried and why each falls short.
- A published extension point lacks something you need: a field in the data in, an answer, a moment in the sale. Say which one and what is missing.

**Use another form if:** the page that explains a door is wrong → [recipe or document gap](recipe_or_document_gap.md); a kit piece misbehaves → [kit defect](kit_defect.md); you only want to see a pattern worked → [sample request](sample_request.md).

## The form

```markdown
# Extension-point request: <one-line title>

## 1. What you need to do
<The need in the customer's business terms, and the step it concerns: sale, return, scan, customer add or back office. No names, no shoppers' data.>

## 2. The closest extension point
<Its name as guide chapter 9 gives it and what is missing, or "none".>

## 3. If it is never built
<What you do instead, and what it costs the customer.>

- [ ] It touches a sale, a price or a payment
```

## What we may ask you next, in the issue

Your blueprint and the rows this concerns · the doors you tried and why each falls short · the facts your service needs (the data in, with any personal data marked) · the closed list of answers you need · what the till should do when your service is down · the longest the cashier should wait · what should happen on a till with no network · one sample request and answer, including a refusal · the busiest hour's volume (calls, stores, tills).

If a request does not say what happens when your service is *down*, *slow* or *offline*, we ask those three questions back.

## What happens after you send it

- We give it an **id**, and you see the id in the issue.
- We answer in the issue with one of: **answered** (a published door already meets it, and the answer says which), **needs more**, **planned** (we specify a new extension point or extend one, and you can follow it) or **declined** (with the reason, for example that it breaks one of the four rules).
- A planned extension point joins the catalog. The rung of the ladder that your blueprint's rows use changes only when the extension point ships. We give no date.
