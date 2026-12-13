# Save rules: one tax ID for each group, and a submit kept for a role

A **save rule** is a rule that the retailer's site applies to a record type on every save, from every door (Desk, an import, the API). It needs no service and no code: the retailer's site checks it. Your manifest can carry save rules, and they are on from the moment of install. This recipe shows two kinds: one tax ID for each customer group, and a submit kept for one role. Both are in one manifest that installs on a sandbox as it stands. The recipe is for an iVendNext Partner, or the CitiXsys Consulting Team.

**Reference implementation:** the manifest below, installed on our sandbox (see *What was proven where*). The product's [save rules page](../contracts/pages/save_rules.md) lists all nine kinds, the keys each takes and every refusal in the product's words.

**When to use it.** The rule reads only the record itself (its header fields, never its rows) and needs nothing from outside the retailer's iVendNext. For a rule that needs your system's data before a document is submitted, use a document check ([recipe](document_check.md)); for the till's sale, a check before payment ([recipe](rule_guard.md)).

## Steps

1. **Write the rules in your manifest.** `scope_fields` and `bypass_roles` are lists.

   ```json
   {
    "manifest_version": 2,
    "app": "pp_svr",
    "prefix": "PP SVR",
    "title": "Two save rules: one tax id per customer group, purchase requests by a purchase manager",
    "version": "0.1.0",
    "publisher": "Partner Programme sample",
    "description": "Two save rules. One: a customer's tax id is on no other active customer of the same customer group (a second one is refused when it is saved). Two: a Material Request of type Purchase is submitted only by a person holding Purchase Manager, from Desk, an import or the API; any other submit is refused. Nothing leaves the retailer's site and no service is called.",
    "save_rules": [
     {"rule_name": "PP SVR One tax id per group", "record_type": "Customer", "kind": "unique_across", "field": "tax_id",
      "scope_fields": ["customer_group"], "mode": "refuse"},
     {"rule_name": "PP SVR Purchase requests by a purchase manager", "record_type": "Material Request", "kind": "role_for_action",
      "action": "submit", "bypass_roles": ["Purchase Manager"], "mode": "refuse",
      "conditions": [{"field": "material_request_type", "operator": "=", "value": "Purchase"}]}
    ]
   }
   ```

   - **`unique_across`**: the value of `field` is on no other active record of the type with the same values in up to three `scope_fields`. Without `scope_fields` the value is unique across every record of the type.
   - **`role_for_action`**: when every condition is met, only a person who has one of `bypass_roles` may take the `action` (`submit` or `cancel`). A rule has 0 to 3 conditions; none means every record. A second rule with `"action": "cancel"` keeps the cancel for the role too.
2. **Check it on your machine:** `python3 tools/manifest/validate.py manifest.json` takes it.
3. **Install it** on your sandbox with `ivn try`. Each rule is on from the moment of install. A rule limited to a role stays off until the customer names the role, and `"enabled": 0` on a rule in the manifest keeps it off: the customer switches it on in *Retail Save Rule*.
4. **Test it** the way the retailer will see it. The site refuses a second customer with the same tax ID in the same group, and saves one in another group. It refuses a submit by someone without the role, and accepts a submit by someone with it.

5. **A daily cap, and a minimum shelf life.** A `count_per_day` rule counts records for each day and each value of a field. This rule allows no more than ten discount approvals in a store each day:

   ```json
   {"rule_name": "PP SVR Ten approvals a store a day", "record_type": "Retail Override Request", "kind": "count_per_day",
    "scope_field": "store", "day_field": "resolved_on", "cap": 10,
    "message": "This store has given its 10 discount approvals today. Deny this one; the cashier can sell at the normal price.",
    "conditions": [{"field": "request_type", "operator": "in", "value": "Markdown, Discount Stack, Open Price, Sale Discount"},
                   {"field": "status", "operator": "in", "value": "Approved, Consumed"}]}
   ```

   The site refuses the eleventh approval that a store's managers give that day, at the manager's **Approve**, in the retailer's words. It does not count an approval given offline. It only flags an *Action* request (an action approved in person, written after it ran). A count rule never applies to a till sale or the day close: the site refuses such a rule when it is saved.

   Save rules also take:
   - `sum_rows`, `count_rows` and `days_between` (the derived rule);
   - a limit judged only on change (`judge_on_change`);
   - a limit and role read from a settings record (`value_from_type`);
   - `parent.⟨field⟩` in a row rule's conditions.

   The [save rules page](../contracts/pages/save_rules.md) §8 builds a minimum shelf life on a batch from them (the card *minimum-shelf-life-at-receipt*). This recipe's sample does not run it.

## What the user sees

- *"Tax ID PP-TAX-0001 is already on another Customer."* when the second customer is saved.
- *"Only Purchase Manager can submit this Material Request."* when someone without the role submits.

## What is refused, and why

- **A rule on a table's rows.** A `unique_across` or `role_for_action` rule on a table's rows (*"A … rule checks the record itself, not a table."*): the rule reads only the record's header fields.
- **A role rule on a till record.** A `role_for_action` rule on a till sale, or on the POS day's opening and close: a role never stops the till's booking. On a till sale, a save rule only flags.
- **A `role_for_action` rule with no role:** *"Name at least one role that may submit."*

## When your service is down, and when the till is offline

- **No service is called:** the retailer's site applies the rule.
- **Offline:** a save rule never refuses a write inside a till's offline sync; it only flags it for review. The till's work makes some submits and cancels: a sale, the day close, a layaway's forfeit, the quote edit and cancel. A `role_for_action` rule flags these, and never refuses them.

## Technical notes

### Limits

- **A rule, not a constraint.** `unique_across` is a rule, not a database constraint: two saves at the same moment can both pass. A canceled record does not count; a disabled one still does (add `disabled` as a scope field to let the value repeat there). An empty value passes. The comparison follows the database's case rules.
- **On a table above 10,000 records** the field must be indexed when the rule is saved; the product refuses the rule otherwise and says so.
- **The person's roles.** `role_for_action` reads the roles of the person who acts, so the site's Administrator passes every role. Its conditions read the header: a Stock Entry's rows keep the store each names, so add a `required_when` rule that makes the header name the store.
- **Duplicates already there** when the rule is switched on never block an unrelated edit: the value is judged when a record is new or the value or a scope field changes.

### What was proven where

- **Laptop:** the kit's checker takes this manifest.
- **The sandbox `demo-1`** (2026-10-21, POS app 2.0.0.656): this manifest installed; a second customer with the same tax id in the same group was refused in the words above and a third in another group was saved; a Material Request of type Purchase was refused at submit for a user who had *Stock User* only, and submitted by the same user once given *Purchase Manager*. Every record made for the test was removed after.
