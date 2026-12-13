# Sample request — ask for a worked example, or a manifest installed

**For:** an iVendNext Partner, a licensed customer's IT team or the CitiXsys Consulting Team. You have placed a need on the ladder but cannot find a sample close enough to start from, or you have a manifest that you want installed on a sandbox. These forms are for members ([who can file](README.md)). **Reference:** the samples ([`../samples/`](../samples/)), the customer archetypes in guide chapter 15 ([Customer archetypes](../needs/README.md)) and the blueprint ([`../kit/blueprint.md`](../kit/blueprint.md)).

A sample is a small, complete, working example of one pattern, with its recipe and tests. We run each sample on our bench. A request that names the pattern moves a sample up the order.

## When to use it

- The door exists and works, and you want to see it used end to end in a situation like yours.
- A sample exists but differs from your case in a way that matters: another language, another door, a bigger size, money close by.
- You have a manifest and `deploy` stops at the check with *Failed to get method*. Your sandbox needs a newer build: ask here and we update it (guide chapter 2).

**Use another form if:** no door exists for the need → [extension-point request](point_request.md); a sample does not run or does not match its read-me → [kit defect](kit_defect.md) or [recipe or document gap](recipe_or_document_gap.md).

## The form

```markdown
# Sample request: <one-line title>

What you need: <A worked example | An installed manifest>

## 1. The pattern or the manifest
<What the sample should show, in one or two lines. For a manifest: the manifest to install on your sandbox (attach it).>

## 2. The closest sample today (optional)
<Which sample you looked at, and why it does not do.>
```

## What we may ask you next, in the issue

The doors the sample would use · your blueprint and the rows it would serve · your language and stack · whether money is nearby · the size (stores, tills, the busiest hour) · the test you would want it to ship with · where you will use it.

## What happens after you send it

- We give it an **id**, and you see the id in the issue.
- We answer in the issue with one of: **answered** (an existing sample already shows it, and the answer says where), **needs more**, **planned** (the sample joins the list, and the list shows its place in the order) or **declined** (with the reason, for example that it needs a door we do not offer).
- We build a planned sample with its recipe and run it on our bench. If it is near money, we check it with the money kit before we publish it.
