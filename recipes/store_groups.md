# Store groups

Let promotions and coupons follow groups of stores, and keep their store lists right when a store opens, closes or moves region. Sample: [S84](../samples/s84_store_groups/README.md).

A promotion (*Promotion Bonus Buys Master*) and a coupon (*Coupon*) list their stores in `table_applicable_source`: one row a store, with `source_type` *Warehouse* and `source` the store. The till and the engine match that row exactly, online and offline, and iVendNext refuses a save with no store. So a group has to be written out as rows, and somebody has to keep the rows right. This is the pattern for any list on a retailer's record that your app keeps in step with a list of your own.

**Who needs a licence** for *Store groups*: a Desk user for each person who uses it. The app itself needs none. [Which licence is which](partner_page.md#who-needs-a-limited-user-licence).

## A store group

1. A record type of your own, *Store Group*: a name, a table of stores, and a read-only text, *Could not update*. Make the table required. Leave `ignore_user_permissions` off its store link, so a manager who sees only some stores cannot open, or change, a group that holds others.

   ![A store group on our test bench: its three stores](../samples/s84_store_groups/screenshots/02_store_group.png)
2. On the promotion and on the coupon, a multi-select (`Table MultiSelect`) of store groups. Its row type is a child table of your own whose link is **shown in the list**, or Desk drops the rows at the save. Desk's list then offers *Store group* in its **Filter**: that is how a person sees which promotions a group reaches.
3. On the two row tables, one more link to the store: **the mark**. Set `ignore_user_permissions` on this one, or a manager with a store limit could be stopped by it.
4. One event feed that follows all three record types from your first version: an update cannot add one.
5. `role_rights`: read and write on both record types for your app's own role.

## The mark, instead of a list of your own

Your service has to tell its rows from a person's. Keep that on the row itself, not in your own store: put the row's own store in the mark. **A row counts as yours only while its mark equals its store.** Then a row that a person retypes becomes theirs, a promotion made with **Duplicate** brings its marks with it, and a renamed store changes both links together. Your service can lose everything it knows and still be right at its next pass.

![A promotion that names a store group, on our test bench: three rows follow the group, and the fourth is a person's](../samples/s84_store_groups/screenshots/01_promotion.png)

## Read and save without receiving the record

A promotion's record holds the items and the discount, and a coupon's holds its code. Opening one by name brings all of it, and a `PUT` is answered with all of it. So:

- **Find** the records in two reads. First their names: a list read with `fields` `["name"]`, filtered on your row type (`["⟨your choice type⟩", "store_group", "is", "set"]`), ended records left out with `or_filters`. Then, 50 names at a time, named fields and each table as an object: `{"table_applicable_source": ["name", "source_type", "source", "⟨your mark⟩"]}`, filtered on `name` alone. ⚠ Never ask for the tables in the first read: a record that names two groups matches twice, and its second copy comes back with **empty tables**. ⚠ Nor for all the records at once: the site's work on the tables grows with the square of the records in one read.
- **Plan** from reads taken just before the save, in this order: the record's `modified`, dates, groups and row names, in one list read filtered on its name; then each group's stores, from your own record; then the store rows whole, from their own record type (`GET /api/resource/Promotion Applicability Detail` with `parent` the promotion's record type, `fields` `["*"]`, `filters` on `parent`, `parenttype` and `parentfield`, `order_by` `idx asc`). `modified` comes first, so a save that someone makes between your reads refuses yours.
- **Save** with `POST /api/method/ivendnext_mpos.api.v1.bulk_update`: `doctype`, `docname`, that `modified` and the store rows. Nothing else. Send every row back with every column that you read: a row you leave out is deleted, and a column you leave out is emptied, another app's too.

## Never act on half a read

Each of these would take a promotion away from stores, or give it to them, with no error anywhere:

- A list read gives 20 rows unless you send `limit_page_length` 0.
- A list read **leaves out a column that your key may not read**, or that you misspelt, without an error. If the mark went missing, every row would look like a person's. Check that each column is there.
- No promotion and no store group has an empty store list, so an empty one is a failed read.
- The names of the rows you read must be the names that the record's own read gave. If they are not, do nothing: the next pass comes soon.
- If one of a promotion's groups cannot be read, leave the whole promotion as it is.

## Two passes

- **The feed, every minute:** the event gives only a name. Bring each promotion and coupon it names in step, and for a store group, every one that names it. Mark the event done when its records are right, or need nothing, or were refused. When another save was in the way, or a read failed, leave it for the next pass.
- **The compare, every 15 minutes:** the same for every record that names a group, event or no event. An event can be lost, and one save can land while your service is down.

## When iVendNext refuses

⚠ A refused `bulk_update` answers **200**: read `failed_docs`. The last error that its `exc` names is the kind. `TimestampMismatchError`, `QueryDeadlockError` and `QueryTimeoutError` mean that another save was in the way: say nothing and try again. Anything else needs a person, for example a promotion saved before iVendNext checked its exclusion list. Put the words for a person (the last of `_server_messages`) on the store group, in *Could not update*: that is a screen the promotions user has. Only the compare writes it, from its own results, so a line goes when its promotion is right.

## Limits

- The stores arrive within a few minutes of the save.
- A till that is offline uses the stores it had when it last connected.
- Every save counts as an edit of the promotion: when a till that was offline connects again, a sale it rang may wait for review. So save only when a row really changes.

## Make it your own

The prefix is a setting (`GRP_PREFIX`); `tools/manifest/rename.py` makes your copy.
