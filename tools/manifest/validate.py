# COPY — source: repo ivendnext/iVendNext_PWA, path apps/ivendnext_mpos/ivendnext_mpos/business_logic/manifest_check.py,
# at development b36471ac3a54e76cbbca35b711c1d7938dc448fc. The shop's own checker (the install screen runs it) is the source;
# this copy lets you check a manifest before you send it, and refuses the same manifests in the same words. Everything
# below this header equals the source. A defect here is a defect there: report it with the Kit defect form (feedback/README.md).
"""The companion manifest — the VALIDATOR. Pure Python: no framework import, no network.

A partner's own data (record types, fields, print formats, notifications, workspaces, sale details, webhooks)
ships as one ``manifest.json``. Allow by default: a manifest may do what the shop's
administrator can do in Desk. It is refused only where it would book a wrong money, tax, stock or fiscal figure
(A), stop the till's own sale or customer saving (T), send the shop's data somewhere the consent does not show
(B), or let someone act as someone else, code in the shop's saves included (C); and where the installer cannot
read it (S). Every refusal is on one list, with its reason: ``docs/extending/what_an_app_may_not_do.md``
(``ci/check_gate_list.py`` fails the build on a refusal outside it). The framework and the product refuse the rest at
insert, in their own words. The shop's installer (``manifest_install.py``) calls ``validate()`` before it installs.

    python3 tools/manifest/validate.py samples/s2_bins/manifest.json      # exit 0 = valid; 1 = refused

Shape (every key optional except ``manifest_version``, ``app``, ``prefix`` and ``version``)::

    {"manifest_version": 1 | 2, "app": "pp_bln", "prefix": "PP BLN", "title": "...", "version": "0.1.0",
     "allowed_urls": ["https://partner.example/webhook"],
     "doctypes": [...], "custom_fields": [...], "property_setters": [...], "print_formats": [...],
     "notifications": [...], "workspaces": [...], "sale_attributes": [...], "webhooks": [...],
     # v2: "reports", "number_cards", "dashboard_charts", "dashboards", "list_settings", "workflows",
     #              "naming_rules", "links", "registered_applications", "remote_keys"
     # v2 (the declaration records of the shipped extension points): "extension_subscriptions", "desk_actions",
     #              "save_rules",
     #              "fiscal_readers"
     # v2 (2026-10-08): "scan_sources", "field_rules"; the check and capture extension points are two more
     #              `point`s of "extension_subscriptions"
     # v2: "label_layouts", "list_marks"
     # v2: "extension_modules" (a module our certify service signed, and the "wasm" service that runs it)
     # v2: "register_books" (the books of a regulated-stock register, installed as Retail Register Book)
     # v2: "app_user_rights" (X100: what the app's own user may do at the till, by Retail Permission field)
     # v2: "planning_screens" (growthpage: which of its screens the chain's Planning home lists)
     # "needs" (H113: the apps it does not work without, each {"app", "title"}; refused by title without them)
    }

The rules, in plain words, are in ``recipes/manifest.md``.

⚠ The script check (``_SCRIPT_RE``) is a TRIPWIRE, not a control: it reads the manifest's text, and a print format
is a template whose OUTPUT is not escaped, so a determined author can still assemble markup at render time, or
point an image at an outside address. The shop's administrator decides, from a summary
the installer writes (``extension_package.summary``), where every print format is listed as a template that runs
when printed; this validator catches the honest mistakes and the obvious attempts. It reads text, not
entities (`java&#115;cript:` in a link passes), and its inline-handler arm also refuses a plain word such as
`Online=1` in a label or description (a bound, never loosened — that widens the sink).

⚠ The print-format rules are a TRIPWIRE too. A print format may not name the framework's raw
SQL (``db.sql``), its query builder or its outside fetchers (``make_*_request``), and an address it loads (``src``,
``href``, ``srcset``, ``poster``, ``background``, ``action``, ``formaction``, ``url(``, ``@import``) may hold
template syntax only as one whole ``{{ a.b }}`` reference. Name matching
cannot stop the raw SQL reached by indexing (``db["sql"]``), the ``attr`` filter with a built name, ``render_template`` on a built string, a
whole tag printed from a string, a ``<meta http-equiv=refresh>``, or an address set with ``{% set %}`` and printed as
``{{ u }}`` — six known evasions, each a known-pass canary in ``test_template_readers.py``. The framework's other
template helpers (``get_all``, ``get_doc``, ``db.get_value``) read without the viewer's rights and are only WARNED
(``PRINT_READER_WARNING``); since version 2.1.0 a row or value read (the framework's own ``get_all``, ``get_list``,
``db.get_value`` …) whose quoted record type is one ``ivn_rows`` serves is refused (``PRINT_SERVED_TYPES``,
and, since 2.1.0.668, the manifest's own served types; the framework's own types, such as Address, child tables and
whole-record reads have no replacement and stay warned, and so does another package's type: the check reads one
manifest, and which packages a site holds changes after it). ``ivn_rows`` and ``ivn_value`` apply the rights.
"""

from __future__ import annotations

import json
import re
import sys

KINDS_V1 = (
    "doctypes",
    "custom_fields",
    "property_setters",
    "print_formats",
    "notifications",
    "workspaces",
    "sale_attributes",
    "webhooks",
)
# v2: the screen kinds (native screens first), approvals by workflow, the feed registration, the remote till key
KINDS_V2 = (
    "reports",
    "number_cards",
    "dashboard_charts",
    "dashboards",
    "list_settings",
    "workflows",
    "naming_rules",
    "links",
    "registered_applications",
    "remote_keys",
    # the declaration records of the shipped extension points (2026-10-06); a module before the service that runs it
    "extension_modules",
    "extension_subscriptions",
    "desk_actions",
    "save_rules",
    "fiscal_readers",
    # the declaration records of the scan, field, check and capture extension points (2026-10-08)
    "scan_sources",
    "field_rules",
    # P-LABEL's layout record
    "label_layouts",
    # P-LISTMARK's list mark
    "list_marks",
    # the regulated-stock register books (the register door)
    "register_books",
    # the package's own words, one entry per language (the framework's Translation records)
    "translations",
    # X109 (2026-11-07): rights for the app's own prefixed roles on any
    # record type, and default records made at install if missing
    "role_rights",
    "records",
    # flowskind (2026-12-09): an automation flow (v16 sites), run as the app's own user
    "automation_flows",
)
KINDS = KINDS_V1 + KINDS_V2
# the manifest's own keys beside its kinds
TOP_KEYS = {"manifest_version", "app", "prefix", "title", "version", "publisher", "description"}
TOP_KEYS |= {"allowed_urls", "app_user_rights", "planning_screens", "needs"}
STD_FIELDS = {"name", "owner", "creation", "modified", "modified_by", "docstatus", "idx"}
# The field names the framework keeps for every record. A record type's own field so
# named refuses its save (*Fieldname owner is restricted*, ``core/doctype/doctype/doctype.py``);
# a custom field is silently renamed (``custom_field.py`` adds a ``1``), so every read misses it
RESTRICTED_FIELDNAMES = {
    "name",
    "parent",
    "creation",
    "owner",
    "modified",
    "modified_by",
    "parentfield",
    "parenttype",
    "file_list",
    "flags",
    "docstatus",
    # and the names a record keeps for itself (``model/document.py`` ``RESERVED_KEYWORDS``):
    # the install refuses them as reserved keywords
    "doctype",
    "meta",
    "permitted_fieldnames",
    "dont_update_if_missing",
    "_action",
    "_doc_before_save",
    "_parent_doc",
    "_table_fieldnames",
    "_non_computed_table_fieldnames",
    "_weakref",
}

# ── the till's own records: ONE list (save_rules and partner_doccheck read it from here) ──
# a sale the till booked and the day close (save rules only flag them; FLAG_ONLY)
TILL_SALE = frozenset({"POS Invoice", "POS Closing Entry", "POS Invoice Merge Log"})
# ... and the day's opening (never a document check's target; REFUSED_TARGETS)
TILL_DAY = TILL_SALE | {"POS Opening Entry"}
# what the back office writes for each sale or stock move (ENGINE_POSTED)
ENGINE_POSTED = frozenset(
    {"Serial and Batch Bundle", "Repost Item Valuation", "Stock Reservation Entry"}
)
# what the till's booking inserts (TILL_INSERTS)
TILL_INSERTS = frozenset(
    {"Sales Order", "Sales Invoice", "Delivery Note", "Payment Entry", "Journal Entry"}
)
# a new customer at the counter (api/customer.py, api/capture.py, api/fulfilment.py)
TILL_PARTIES = frozenset({"Customer", "Contact", "Address"})
# the engine's ledgers, written from code at every posting (A), the till's included
LEDGERS = frozenset(
    {"GL Entry", "Stock Ledger Entry", "Payment Ledger Entry", "Advance Payment Ledger Entry"}
)
# a cash expense the till's Cash In Out submits (it posts to the books)
TILL_EXPENSE = frozenset({"Store Expense"})
# what the till writes inside its own saves: a manager's override, a sale's loyalty points and
# coupon count, a card terminal's log, a partner's code
TILL_WRITES = frozenset(
    {
        "Manager Override Log",
        "Loyalty Point Entry",
        "Coupon Code",
        "Retail Card Terminal Txn",
        "Retail Partner Code",
    }
)
TILL_RECORDS = (
    TILL_DAY | ENGINE_POSTED | TILL_INSERTS | TILL_PARTIES | LEDGERS | TILL_EXPENSE | TILL_WRITES
)
# record types that post to the ledgers (A: a default or precision there changes a posted figure)
POSTING = (
    TILL_DAY
    | TILL_INSERTS
    | LEDGERS
    | TILL_EXPENSE
    | {
        "Purchase Invoice",
        "Purchase Receipt",
        "Stock Entry",
        "Stock Reconciliation",
        "Landed Cost Voucher",
        "Asset",
        "Asset Capitalization",
        "Asset Value Adjustment",
        "Period Closing Voucher",
        "Invoice Discounting",
        "Exchange Rate Revaluation",
        "Subcontracting Receipt",
    }
)
# rows several of those share (a sale's or a purchase's own rows are named after it, e.g. POS Invoice Item)
SHARED_ROWS = frozenset(
    {
        "Sales Taxes and Charges",
        "Purchase Taxes and Charges",
        "Advance Taxes and Charges",
        "Payment Schedule",
        "Serial and Batch Entry",
        "Packed Item",
        "Sales Team",
        "Landed Cost Item",
        "Landed Cost Taxes and Charges",
        "Dynamic Link",
    }
)
# what stops a save when set on a field (T on the till's records)
SAVE_STOPPERS = {
    "reqd",
    "unique",
    "non_negative",
    "length",
    "set_only_once",
    "default",
    "precision",
    "options",
    "fieldtype",
}
POSTED_FIGURES = {"default", "precision"}  # A on a record type that posts
# a name that starts like one of those but is a master, never its rows (Customer Group)
MASTERS = {"Group", "Template", "Type", "Category", "Settings"}


def _within(dt, types) -> bool:
    """``dt`` is one of ``types`` or one of their rows (named after the record type, or a shared row)."""
    return isinstance(dt, str) and (
        dt in types
        or (dt in SHARED_ROWS and types is not LEDGERS)
        or any(dt.startswith(t + " ") and dt.rsplit(" ", 1)[1] not in MASTERS for t in types)
    )


def field_refusal(dt, props, own_field=False) -> str | None:
    """Why a field change on ``dt`` is refused (A or T), or None. ``props``: the field keys it sets;
    ``own_field``: a field the app adds (prefixed, so the engine never reads its default)."""
    props = set(props)
    if _within(dt, LEDGERS) and props & (POSTED_FIGURES | {"reqd"}):
        return (
            "the engine writes every ledger row from code: a required field, a default or a "
            "precision there changes the books"
        )
    if _within(dt, TILL_RECORDS) and props & SAVE_STOPPERS:
        return (
            f"{sorted(props & SAVE_STOPPERS)[0]} on {dt} can stop the till saving a sale or a new "
            "customer at the counter"
        )
    if _within(dt, POSTING) and props & POSTED_FIGURES and not own_field:
        return f"{dt} posts to the books: a default or a precision there changes a posted figure"
    return None


# Kinds a manifest may NOT carry, each with the reason a partner reads.
REFUSED_KINDS = {
    "server_scripts": "a server script runs partner code inside the shop's own saves; partners use a till key "
    "or a connected app instead",
    "client_scripts": "a client script runs partner code in the browser of every Desk user who opens the form",
    "web_pages": "a web page is published on the shop's own web address and can carry script or pass itself "
    "off as the shop",
    "web_templates": "a web template puts partner markup on every web page that uses it",
}
# S: what the installer reads each kind's entries by
KEYED = {
    "doctypes": ("name", "fields"),
    "custom_fields": ("dt", "fieldname"),
    "property_setters": ("doc_type", "property", "value"),
    "print_formats": ("name", "doc_type"),
    "notifications": ("name", "document_type"),
    "workspaces": ("name",),
    "sale_attributes": ("name",),
    "webhooks": ("name", "doctype", "event", "url"),
    "reports": ("name", "ref_doctype", "columns"),
    "number_cards": ("name", "document_type"),
    "dashboard_charts": ("name", "document_type", "chart_type"),
    "dashboards": ("name", "charts"),
    "list_settings": ("doctype",),
    "workflows": ("name", "document_type", "states", "transitions"),
    "naming_rules": ("document_type", "prefix"),
    "links": ("doctype", "link_doctype", "link_fieldname"),
    "registered_applications": ("name", "events"),
    "remote_keys": ("key", "label", "endpoint_url"),
    "extension_modules": ("key", "point", "sha256", "version"),
    "extension_subscriptions": ("key", "point"),
    "desk_actions": ("record_type", "service"),
    "save_rules": ("rule_name", "record_type"),
    "fiscal_readers": ("writer_role",),
    "scan_sources": ("source_name", "record_type"),
    "field_rules": ("theme", "field"),
    "label_layouts": ("label_name",),
    "list_marks": ("record_type", "label"),
    "register_books": ("book",),
    "translations": ("language",),
    "role_rights": ("role",),
    "records": ("doctype", "values"),
    "automation_flows": ("name", "document_type", "trigger_type", "actions"),
    "needs": ("app", "title"),
}
NUMBERING = {"autoname", "naming_rule"}  # a record type's own numbering, set by a property setter
RECIPIENT_KEYS = {
    "receiver_by_role",
    "receiver_by_document_field",
    "condition",
}  # condition: C below
ATTACH_FILE_KEYS = ("attach_files", "from_attach_field")
# a notification's condition: a field compared with a plain value, joined by and / or (no call)
_PLAIN_TERM = (
    r"doc\.[a-z][a-z0-9_]*(\s*(==|!=|<=|>=|<|>)\s*"
    r"('[^'\\\n]*'|\"[^\"\\\n]*\"|-?\d+(\.\d+)?|None|True|False))?"
)
_PLAIN_CONDITION_RE = re.compile(rf"(not\s+)?{_PLAIN_TERM}(\s+(and|or)\s+(not\s+)?{_PLAIN_TERM})*")
NOTIFY_CODE_REASON = (
    "a notification's condition, subject and message are evaluated with a Server Script's globals, "
    "database writes included, inside the save that sends it: compare the record's own fields "
    "(doc.grand_total > 50000) and show them ({{ doc.field }}), with no call"
)
SHORTCUT_SCRIPT_KEYS = {"stats_filter", "format", "color"}
CONDITION_WORDS_MAX = 140  # librarywalk72: a step's condition in words

REFUSED_FIELD_TYPES = {
    "HTML": "an HTML field shows its own markup in Desk, which can carry script",
}
# The nine rights the framework's permission record switches ON by default (its permission record's definition file; every other
# right defaults 0). Re-read that file on a framework update: a new default-ON right must join this list.
RIGHTS = ("read", "write", "create", "delete", "report", "export", "share", "print", "email")
# Every right a permission row takes (the installer writes a row with each of these spelled out, so a
# right left out is OFF whatever the framework's default); the names a ``role_rights`` entry may list.
DOCPERM_RIGHTS = (
    "read",
    "write",
    "create",
    "delete",
    "submit",
    "cancel",
    "amend",
    "report",
    "export",
    "import",
    "share",
    "print",
    "email",
    "select",
)
# Roles the framework gives users by itself (its permission module's automatic roles; `Guest` is refused on its own, below): `All` goes to every
# signed-in user, website customers included, `Desk User` to every staff user, `Administrator` is the superuser. A manifest names none of them.
AUTOMATIC_ROLES = ("All", "Desk User", "Administrator")


def _norm(role: str) -> str:
    # measured on the bench: the database finds a role without regard to case or a trailing space, so `all` or `Guest ` is stored
    # as the real role; compare the same way.
    return role.strip().casefold()


# ... and without regard to accents either (`Àll`, `Guèst` were stored as All, Guest; measured), and the same collation ignores hidden
# characters. A Python compare cannot follow it, so a role name is plain ASCII: the shop's roles are (Retail Manager, System Manager).
_PLAIN_ROLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _-]*$")


def _odd(role) -> bool:
    return isinstance(role, str) and not _PLAIN_ROLE.match(role)


def _guest(role) -> bool:
    return isinstance(role, str) and _norm(role) == "guest"


def _automatic(role) -> bool:
    return isinstance(role, str) and _norm(role) in {_norm(r) for r in AUTOMATIC_ROLES}


PUBLIC_REASON = (
    "Guest and All open the app's records to people outside the shop's staff (visitors who are not "
    "signed in, and the shop's website customers): name a role of the shop's staff"
)


def _public(role) -> bool:
    return _guest(role) or isinstance(role, str) and _norm(role) == "all"


# A field the manifest adds names the roles that change it (``write_roles``, who read it too) and,
# optionally, the roles that read it (``read_roles``; left out: every role that reads the record type when
# the app installs). The installer puts the field at a permission level of its own on that record type,
# with one permission row per role (``manifest_install._apply_limits``); the till shows, searches and
# carries offline a Customer field only for a user who reads it, and an Item field above level 0 never.
LIMIT_KEYS = ("read_roles", "write_roles")
NOTIFY_KEYS = {
    "name",
    "document_type",
    "event",
    "channel",
    "subject",
    "message",
    "recipients",
    "condition",
    "days_in_advance",
    "date_changed",
    "datetime_changed",  # v16's Minutes Before / Minutes After: the datetime field, and the offset
    "minutes_offset",
    "value_changed",
    "set_property_after_alert",
    "property_value",
    "attach_print",  # the manifest's own print format, on its own record types only
    "print_format",
}
SINGLE_RIGHTS = ("report", "export")  # the framework strips both from a single's permission rows
NOTIFY_CHANNELS = {"Email", "System Notification"}

_APP_RE = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
_PREFIX_RE = re.compile(r"^[A-Z][A-Z0-9]*( [A-Z][A-Z0-9]*){0,2}$")
# a prefix's first word becomes the start of its fields' names (``field_prefix``): never a word
# the engine starts the names of flags it reads with — some are no field anywhere (``ignore_party``,
# ``for_shopping_cart``, ``include_expired_batches``), so a field named so acts on the line pricer
RESERVED_PREFIX_WORDS = frozenset(
    {
        "IS",
        "IGNORE",
        "FOR",
        "REDEEM",
        "HAS",
        "UPDATE",
        "SKIP",
        "ALLOW",
        "APPLY",
        "SET",
        "DONT",
        "BASE",
        "INCLUDE",
        "NO",
        "DO",
        "POST",
        "REMOVE",
        "PRICING",
        "PRICE",
        "FREE",
        "RECALLED",  # the engine's recalled_invoice (discount_limits.py)
        "NOT",  # ivend_loyality's not_valid_for_loyalty on a sale's line
    }
)
_FIELD_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
_URL_RE = re.compile(r"^https?://[A-Za-z0-9.\-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~/\-]*)?$")
# A help address. Desk writes a record type's `documentation` into the empty list's Need Help? link and a
# field's `documentation_url` into its help icon, unchecked — so the value is https only, with no quote, space,
# `<` or `>` (the quote-safe shape of _URL_RE, plus a #heading), matched whole (a `$` lets a newline through).
_HELP_URL_RE = re.compile(
    r"https://[A-Za-z0-9.\-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~/\-]*)?(#[A-Za-z0-9._~\-]*)?"
)
HELP_PROPS = {"documentation", "documentation_url"}


def help_address_ok(value) -> bool:
    return isinstance(value, str) and _HELP_URL_RE.fullmatch(value) is not None


# Script in markup: a script, frame or object element, an inline event handler, or a javascript: address.
# What leaves the shop. A manifest may hold templates that read the shop's data (the framework gives every template
# get_all, get_doc, db.get_value — verified); that is fine where the output stays with the shop's
# staff, and a leak wherever it leaves: a webhook body sent to the partner, an address a print format loads (an image
# URL can carry data out), a notification sent to an address the manifest names.
_OUTSIDE_URL_RE = re.compile(r"(https?:)?//[A-Za-z0-9]", re.I)
# the framework is reachable by its other names too (the pattern names them)
_SHOP_DATA_RE = re.compile(r"\b(frappe|ivendframework|frappeclient)\b", re.I)
# t3guflowsfinds (1): a template mark, {{ … }} or {% … %}. In a notification's subject or message
# a mark may read the record (``doc.field``, ``if``, ``or``, a loop) but call nothing: the renderer
# runs a call such as ``doc.db_set(…)`` with a Server Script's globals (measured on v16: the write
# is refused and the notification silently never sends). An unclosed mark is refused with it
_TEMPLATE_MARK_RE = re.compile(r"\{\{.*?\}\}|\{%.*?%\}", re.S)
# what a mark may hold beside a read: a quoted word (``or '(not set)'``) and the record's own
# formatter for one of its fields (``doc.get_formatted('grand_total')``, as the kit's print teaches)
_TEMPLATE_READS_RE = re.compile(
    r"\bdoc\.get_formatted\(\s*(['\"])[a-z][a-z0-9_]*\1\s*\)|'[^']*'|\"[^\"]*\"", re.S
)


def template_calls(x) -> bool:
    """A call inside a template mark (a ``(``), or a mark left open."""
    if not isinstance(x, str):
        return False
    rest = _TEMPLATE_MARK_RE.sub("", x)
    marks = _TEMPLATE_MARK_RE.findall(x)
    return any("(" in _TEMPLATE_READS_RE.sub("", t) for t in marks) or bool(
        re.search(r"\{\{|\{%", rest)
    )


# in a print format, the framework's raw SQL, its query builder and its outside fetchers are
# refused (a TRIPWIRE: the six known evasions in the module's opening note pass)
_PRINT_RAW_RE = re.compile(
    r"\bdb\s*\.\s*(sql\w*|multisql)\b|\bqb\s*[.\[]|\bmake_\w*request\b", re.I
)
# an address a print loads (an attribute that names one, url(...), @import "...") and its value
_ADDRESS_RE = re.compile(
    r"""\b(?:src|href|srcset|poster|background|action|formaction)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]*))"""
    r"""|url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*))\)|@import\s*(?:"([^"]*)"|'([^']*)')""",
    re.I,
)
# the framework's template helpers that READ records without the viewer's rights (a print using one
# is warned, naming ivn_rows; formatting helpers such as its value formatter are not readers) — and
# this app's receipt_partner_code, which prints a partner's code with no rights check
_PRINT_READER_RE = re.compile(
    r"\b(get_all|get_list|get_doc|get_cached_doc|get_last_doc|get_mapped_doc|get_value"
    r"|get_single_value|get_cached_value|get_print|attach_print|get_fullname|get_system_settings"
    r"|run_script|db\.\w+|frappe\s*\.\s*call|frappeclient|receipt_partner_code)\b",
    re.I,
)
# the one template form an address may be: a whole plain dotted reference, `{{ row.image }}`
_PLAIN_REFERENCE_RE = re.compile(r"\s*\{\{\s*[A-Za-z_]\w*(\.[A-Za-z_]\w*)*\s*\}\}\s*\Z")
PRINT_READER_WARNING = (
    "this print format reads through the framework's own helpers, which skip the viewer's rights (a share-key "
    "visitor sees what they return): read other records through ivn_rows and ivn_value. The checker refuses "
    "a row or value read of a record type ivn_rows serves, and of this app's own; another app's is only warned"
)
# Since 2.1.0: the framework's row and value readers (the pattern below) whose record type is a quoted first
# argument or a quoted `doctype=`; group 1 or 2 is the type. ivn_rows / ivn_value replace exactly these.
# ⚠ A whole-record reader (get_doc …: its child rows have no ivn_rows door), a render, a map or a count, an
# alias of the framework's database object, a subscript or a built name stays warned.
_PRINT_TYPED_READ_RE = re.compile(
    r"\bfrappe\s*\.\s*(?:get_all|get_list|db\s*\.\s*(?:get_value|get_all|get_list))"
    r"""\s*\(\s*(?:doctype\s*=\s*)?(?:'([^'\\]*)'|"([^"\\]*)")"""
)
# The record types ivn_rows serves (template_readers._record_type_refusal is None), read on the CI site
# migrated to the 2.1.0 release. ⚠ Pinned by test_template_readers: every name here is
# served (no read without a replacement is refused), and every type THIS app ships that ivn_rows serves is
# here (a pack that adds one regenerates the list in the same change). A type the engine adds later is
# only warned until the list is regenerated from the site. ⚠ Served on both releases:
# Lead Source, Closing Stock Balance and Homepage Section (gone on v16), Print Heading and SMS Log (the
# framework's on v16), Bank Account (a password field on v16) and Bank (its Plaid access token, a plain
# field on v15 and a password from v16.62) are left out, so on v15 a read of them is warned, not
# refused.
PRINT_SERVED_TYPES = frozenset(
    "|".join(
        (
            "Account|Account Closing Balance|Accounting Dimension|Accounting Dimension Filter",
            "Accounting Period|Activity Cost|Activity Type|Advance Payment Ledger Entry",
            "Appointment|Apriori Recommendation Data|Asset|Asset Activity|Asset Capitalization",
            "Asset Category|Asset Depreciation Schedule|Asset Maintenance|Asset Maintenance Log",
            "Asset Maintenance Team|Asset Movement|Asset Repair|Asset Shift Allocation",
            "Asset Shift Factor|Asset Value Adjustment|Authorization Rule|BOM|BOM Creator",
            "BOM Update Log|Balance Stock|Bank Account Subtype",
            "Bank Account Type|Bank Guarantee|Bank Statement Import|Bank Transaction|Barcode Mask",
            "Batch|Bin|Bisect Nodes|Blanket Order|Branch|Brand|Budget|Bulk Transaction Log Detail",
            "Button Group Panel|Button Panel Control|Call Log|Campaign|Card View Control",
            "Card View Group Control|Cash Drawer Log|Cashier Closing|Cheque Print Template",
            "Code List|Common Code|Communication Medium|Company|Competitor",
            "Contract|Contract Template|Control Panel Settings|Cost Center|Cost Center Allocation",
            "Coupon|Coupon Code|Coupon Ledger|Currency Exchange|Custom Display Control|Customer",
            "Customer Feedback Question|Customer Group|Customs Tariff Number|Data Grid Control",
            "Delivery Note|Delivery Trip|Department|Designation|Downtime Entry|Driver|Dunning",
            "Dunning Type|Email Campaign|Email Digest|Employee|Employee Group",
            "Exchange Rate Revaluation|Feedback Submission|Finance Book|Fiscal Year",
            "Form Number Card|Fulfillment Plan|GL Entry|Gift Card|Gift Card Balance",
            "Gift Card Master|Holiday List|Import Supplier Invoice",
            "Incoming Call Settings|Incoterm|Industry Type|Information Control|Input Control",
            "Installation Note|Integration Sync Log|Interface Profile|Inventory Dimension",
            "Invoice Discounting|Issue|Issue Priority|Issue Type|Item|Item Alternative",
            "Item Attribute|Item Group|Item Label Printing|Item Manufacturer|Item Price",
            "Item Tax Template|Ivend Font|Job Card|Journal Entry|Journal Entry Template",
            "Landed Cost Voucher|Lead|Ledger Health|Ledger Merge|Location",
            "Look Up Control|Lower Deduction Certificate|Loyalty Point Entry|Loyalty Program",
            "Maintenance Schedule|Maintenance Visit|Manager Override Log|Manufacturer",
            "Market Segment|Material Request|Media Control|Mode of Payment|Monthly Distribution",
            "Non Conformance|Operation|Opportunity|Opportunity Lost Reason|Opportunity Type",
            "POS Closing Entry|POS Command|POS Interface Custom Theme|POS Invoice",
            "POS Invoice Merge Log|POS Opening Entry|POS Profile|POS Shift Profile|POS Terminal",
            "POS Transaction Mode|Packing Slip|Page Config|Party Link|Party Specific Item",
            "Party Type|Payment Entry|Payment Gateway Account|Payment Ledger Entry|Payment Order",
            "Payment Request|Payment Template|Payment Term|Payment Terms Template",
            "Period Closing Voucher|Pick List|Plant Floor|Price List|Pricing Rule",
            "Process Deferred Accounting|Process Payment Reconciliation",
            "Process Payment Reconciliation Log|Process Statement Of Accounts",
            "Process Subscription|Product Bundle|Production Plan|Project|Project Template",
            "Project Type|Project Update|Promotion Bonus Buys Master|Promotion Log",
            "Promotional Scheme|Prospect|Purchase Invoice|Purchase Order|Purchase Receipt",
            "Purchase Taxes and Charges Template|Putaway Rule|Quality Action|Quality Feedback",
            "Quality Feedback Template|Quality Goal|Quality Inspection",
            "Quality Inspection Parameter|Quality Inspection Parameter Group",
            "Quality Inspection Template|Quality Meeting|Quality Procedure|Quality Review",
            "Question List|Quotation|Quotation Lost Reason|Reason Code Master",
            "Registered Application|Repost Accounting Ledger|Repost Payment Ledger",
            "Reprint Transaction Log|Request for Quotation|Retail Badge Credential",
            "Retail Calendar Entry|Retail Coupon Draw",
            "Retail Desk Action|Retail Device Trust|Retail Drawer Spot Count|Retail Extension Install",
            "Retail Extension Module|Retail Fiscal Reader|Retail Fiscal Regime Config",
            "Retail Floor Place|Retail Floor Section|Retail Growth Forecast|Retail Growth Month",
            "Retail Growth Proposal",
            "Retail Item Availability|Retail Kitchen Order|Retail Kitchen Station",
            "Retail Kitchen Ticket",
            "Retail Label Layout|Retail Layaway Plan|Retail List Mark|Retail My Figure",
            "Retail Open Check|Retail Open Check Claim|Retail Open Check Event",
            "Retail Option Group|Retail Override Request|Retail PIN Event|Retail POS Theme",
            "Retail Payer Record|Retail Permission|Retail Provisional Series",
            "Retail Ready Answer|Retail Register Book",
            "Retail Register Count|Retail Register Erasure|Retail Register Line",
            "Retail Register Period|Retail Register Sequence|Retail Register State",
            "Retail Save Rule",
            "Retail Save Rule Count|Retail Scan Source|Retail System Check|Retail Time Clock Entry",
            "Retail UX Metric",
            "Routing",
            "Sale Attribute|Sales Invoice|Sales Order|Sales Partner|Sales Partner Type",
            "Sales Person|Sales Stage|Sales Taxes and Charges Template|Serial No",
            "Serial and Batch Bundle|Service Level Agreement|Session Lock|Share Transfer",
            "Share Type|Shareholder|Shipment|Shipment Parcel Template|Shipping Rule",
            "South Africa VAT Settings|Status Bar Control|Stock Entry|Stock Entry Type",
            "Stock Ledger Entry|Stock Reconciliation|Stock Reservation Entry|Store Expense",
            "Store Expense Type|Subcontracting BOM|Subcontracting Order|Subcontracting Receipt",
            "Subscription|Subscription Plan|Supplier|Supplier Group|Supplier Quotation",
            "Supplier Scorecard|Supplier Scorecard Criteria|Supplier Scorecard Period",
            "Supplier Scorecard Standing|Supplier Scorecard Variable|Surcharge|Task|Task Type",
            "Tax Category|Tax Rule|Tax Withholding Category|Team|Telephony Call Type",
            "Terms and Conditions|Territory|Thermal Label|Timesheet|Transaction Deletion Record",
            "Transaction Item Attribute|Transaction Promotion Detail|UAE VAT Settings|UOM",
            "UOM Category|UOM Conversion Factor|Unreconcile Payment|User Face Maps|Vehicle|Video",
            "Voice Call Settings|Warehouse|Warehouse Type|Warranty Claim|Work Order|Workstation",
            "Workstation Type",
        )
    ).split("|")
)
# P-NOTIFYDATE: the date events match no save event (the framework's save runs only the notifications
# whose event is the save's own); the scheduler sends them (the *Days* pair daily, v16's *Minutes* pair
# through the day). So on a shop's own record type a manifest may ship those, and nothing that would
# read more than the record or write back into it from the scheduler.
MINUTES_EVENTS = {"Minutes Before", "Minutes After"}
DATE_EVENTS = {"Days Before", "Days After"} | MINUTES_EVENTS
MINUTES_LEAST = 10  # the framework's own floor (Notification.validate): the scheduler's pace


_SCRIPT_RE = re.compile(r"<\s*(script|iframe|object|embed)\b|\bon[a-z]+\s*=|javascript\s*:", re.I)
# A field's display condition may name a field ("my_field"); "eval:…" is JavaScript the form runs in every viewer's
# browser — a client script by another name. Refused wherever a condition can be set.
DEPENDS_KEYS = {"depends_on", "mandatory_depends_on", "read_only_depends_on"}
# The one form allowed: a field name, or doc.<field> compared with a plain literal, joined by && / || — no call, no
# bracket, no parenthesis, no quote or backslash inside a string. Enough for "show this when that equals X" (S1 uses it).
_COND_TERM = r"doc\.[a-z][a-z0-9_]*(\s*(==|!=|===|!==)\s*('[^'\\\n]*'|\"[^\"\\\n]*\"|-?\d+(\.\d+)?|true|false|null))?"
_COND_RE = re.compile(
    rf"^(eval:\s*{_COND_TERM}(\s*(&&|\|\|)\s*{_COND_TERM})*\s*|[a-z][a-z0-9_]*)$"
)
EVAL_REASON = (
    "a display condition other than a field name or doc.<field> compared with a plain value is JavaScript "
    "that runs in the browser of everyone who opens the form"
)


# the version is required and compared as major.minor.patch, so an update can refuse
# a lower or equal one. The samples use "0.1.0".
_VERSION_RE = re.compile(r"^(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})$")
VERSION_REASON = "the version is required, as major.minor.patch (for example '0.1.0')"


def version_key(version: str) -> tuple:
    """'1.10.0' → (1, 10, 0): compared as numbers, never as text."""
    return tuple(int(x) for x in version.split("."))


def field_prefix(prefix: str) -> str:
    """'PP BLN' → 'pp_bln_': the prefix a manifest's fields carry on the shop's own record types."""
    return prefix.lower().replace(" ", "_") + "_"


def app_for(prefix: str) -> str:
    return prefix.lower().replace(" ", "_")


class _V:
    def __init__(self, m: dict):
        self.m, self.out = m, []
        self.prefix = m.get("prefix") if isinstance(m.get("prefix"), str) else ""
        self.fprefix = field_prefix(self.prefix) if self.prefix else "\0"
        self.own = {d.get("name") for d in m.get("doctypes") or [] if isinstance(d, dict)}
        self.urls = (
            set(m.get("allowed_urls") or []) if isinstance(m.get("allowed_urls"), list) else set()
        )
        self.results = _result_fields(m) if isinstance(m.get("fiscal_readers"), list) else set()

    def refuse(self, where: str, name, reason: str):
        self.out.append(
            {"where": where, "name": name if isinstance(name, str) else None, "reason": reason}
        )

    def no_script(self, where: str, name, text):
        if isinstance(text, str) and _SCRIPT_RE.search(text):
            self.refuse(
                where, name, "markup carrying script runs in the browser of everyone who views it"
            )

    def list_of(self, key: str) -> list:
        v = self.m.get(key)
        if v is None:
            return []
        if not isinstance(v, list) or any(not isinstance(x, dict) for x in v):
            self.refuse(key, None, f"'{key}' must be a list of objects")
            return []
        return v


def _keyed(v: _V):
    """S: an entry names what the installer reads it by (the framework and the product refuse the rest)."""
    for kind, keys in KEYED.items():
        items = v.m.get(kind)
        for i, el in enumerate(items if isinstance(items, list) else []):
            missing = [k for k in keys if isinstance(el, dict) and el.get(k) in (None, "", [])]
            if missing:
                v.refuse(
                    f"{kind}[{i}]",
                    el.get("name"),
                    f"an entry of {kind} names its {', '.join(missing)}: the installer reads it by them",
                )


def _numbered(dt) -> str | None:
    """A: the sale's own records are numbered by the shop's series, which the books and the tax authority read."""
    if dt in TILL_DAY | {"Sales Invoice"}:
        return (
            f"{dt} is numbered by the shop's own series, which its books and its tax authority "
            "read: a manifest numbers other record types"
        )
    return None


def _fields(v: _V, where: str, owner: str, fields: list, engine: bool, single: bool = False):
    for i, f in enumerate(fields):
        w = where if single else f"{where}[{i}]"
        if not isinstance(f, dict):
            v.refuse(w, None, "a field must be an object")
            continue
        fn, ft = f.get("fieldname"), f.get("fieldtype")
        if isinstance(fn, str) and fn in RESTRICTED_FIELDNAMES:
            v.refuse(
                w,
                fn,
                f"{fn} is a name every record already has; choose another field name",
            )
        if engine and isinstance(fn, str) and not fn.startswith(v.fprefix):
            v.refuse(
                w,
                fn,
                f"a field added to a shop's own record type starts with '{v.fprefix}': the engine "
                "reads fields named like its own flags",
            )
        if ft in REFUSED_FIELD_TYPES:
            v.refuse(w, fn, REFUSED_FIELD_TYPES[ft])
        why = engine and field_refusal(
            owner, {k for k, x in f.items() if x} - {"fieldtype", "options"}, own_field=True
        )
        if why:
            v.refuse(w, fn, why)
        for k in sorted(set(f) & DEPENDS_KEYS):
            if not isinstance(f[k], str) or not _COND_RE.match(f[k].strip()):
                v.refuse(w, fn, EVAL_REASON)
        if f.get("hidden") and f.get("reqd") and not f.get("default"):
            # the install's own refusal (the framework's DocField save), told here first
            v.refuse(
                w,
                fn,
                f"a field cannot be hidden and mandatory without a default: give {fn} a default, "
                "show it, or make it optional",
            )
        v.no_script(w, fn, f.get("description"))
        v.no_script(w, fn, f.get("label"))  # Desk writes a field's label raw too


def _doctypes(v: _V):
    for i, d in enumerate(v.list_of("doctypes")):
        w, name = f"doctypes[{i}]", d.get("name")
        v.no_script(f"{w}.description", name, d.get("description"))  # the empty list shows it raw
        if isinstance(d.get("fields"), list):
            _fields(v, f"{w}.fields", name, d["fields"], engine=False)
            for j, f in enumerate(d["fields"]):
                # X106: the installer writes these fields as the record type has them, so a limit
                # key here would be dropped and the field left open to every reader
                if isinstance(f, dict) and any(k in f for k in LIMIT_KEYS):
                    v.refuse(
                        f"{w}.fields[{j}]",
                        f.get("fieldname"),
                        "read_roles and write_roles go on a custom_fields entry; in a record "
                        "type's own fields, give the field a permlevel and that level a permissions "
                        "row for each role that reads or changes it",
                    )
        for j, p in enumerate(
            d.get("permissions") if isinstance(d.get("permissions"), list) else []
        ):
            if isinstance(p, dict):
                _roles(v, f"{w}.permissions[{j}]", name, [p.get("role")])


def _custom_fields(v: _V):
    for i, c in enumerate(v.list_of("custom_fields")):
        w, dt = f"custom_fields[{i}]", c.get("dt")
        _fields(v, w, dt, [c], engine=dt not in v.own, single=True)
        _limits(v, w, dt, c)


def _limits(v: _V, w: str, dt: str, c: dict):
    """``read_roles`` / ``write_roles`` on a field the manifest adds."""
    fn = c.get("fieldname")
    for k in LIMIT_KEYS:
        _roles(v, w, fn, c.get(k))
    if (dt, fn) in v.results and any(k in c for k in LIMIT_KEYS):
        v.refuse(
            w,
            fn,
            "a fiscal reader's result field sits at the reader's writer_level; its writer role is the "
            "reader's",
        )
    elif any(k in c for k in LIMIT_KEYS) and not (
        isinstance(c.get("write_roles"), list)
        and c["write_roles"]
        and isinstance(c.get("read_roles", []), list)
    ):
        # X106: the installer gives a field a level of its own only through its writers
        # (manifest_install, the custom_fields loop); without one it stays open to every reader
        v.refuse(
            w,
            fn,
            "name the roles that change this field in write_roles, as a list of one role or more "
            "(read_roles, if named, is a list too); to leave it open to everyone who reads the "
            "record, leave out read_roles and write_roles",
        )


def _property_setters(v: _V):
    for i, p in enumerate(v.list_of("property_setters")):
        w, dt, fn, prop = (
            f"property_setters[{i}]",
            p.get("doc_type"),
            p.get("field_name"),
            p.get("property"),
        )
        label = f"{dt}-{fn or ''}-{prop}"
        if prop in DEPENDS_KEYS and not _COND_RE.match(str(p.get("value")).strip()):
            v.refuse(w, label, EVAL_REASON)
        # Desk writes several setter values raw (a field's description and label, a record type's
        # description), so every setter is checked as the text the installer stores, str(value)
        v.no_script(w, label, str(p.get("value")))
        if dt in v.own:
            continue
        why = field_refusal(dt, {prop}) if fn else _numbered(dt) if prop in NUMBERING else None
        if why:
            v.refuse(w, label, why)


def _print_formats(v: _V):
    own = _own_served(v.m)
    for i, p in enumerate(v.list_of("print_formats")):
        w, name = f"print_formats[{i}]", p.get("name")
        if p.get("print_format_type", "Jinja") != "Jinja":
            v.refuse(
                w,
                name,
                "only template print formats; a script print format runs in the viewer's browser",
            )
        for k in ("html", "css"):
            v.no_script(f"{w}.{k}", name, p.get(k))
            outside = isinstance(p.get(k), str) and _OUTSIDE_URL_RE.search(p[k])
            if outside:
                v.refuse(
                    f"{w}.{k}",
                    name,
                    "a print format may not load anything from outside the shop: an address in a "
                    "receipt can carry the shop's data out; embed images as files or data: URIs",
                )
            if isinstance(p.get(k), str) and _PRINT_RAW_RE.search(p[k]):
                v.refuse(
                    f"{w}.{k}",
                    name,
                    "a print format may not run raw database queries or fetch from outside: read other "
                    "records through ivn_rows and ivn_value, with the viewer's rights",
                )
            if (
                not outside and isinstance(p.get(k), str) and _templated_address(p[k])
            ):  # one reason an address
                v.refuse(
                    f"{w}.{k}",
                    name,
                    "an address a print format loads may hold only a whole {{ a.b }} reference, never a "
                    "template built around it: a built address can carry the viewer's data out",
                )
            for rt in _served_reads(p.get(k), own):
                v.refuse(
                    f"{w}.{k}",
                    name,
                    f"a print format may not read {rt} through the framework's own helpers, which skip "
                    "the viewer's rights (a share-key visitor would see what they return): read it "
                    "through ivn_rows or ivn_value, or show the printed record's own fields",
                )


def _own_served(m: dict) -> set[str]:
    """The manifest's own record types ivn_rows serves once installed — not a table, single
    or virtual type, nor one holding a password."""

    def listed(x):
        return x if isinstance(x, list) else []

    return {
        d["name"]
        for d in listed(m.get("doctypes"))
        if isinstance(d, dict)
        and isinstance(d.get("name"), str)
        and not any(d.get(k) for k in ("istable", "issingle", "is_virtual"))
        and not any(
            isinstance(f, dict) and f.get("fieldtype") == "Password"
            for f in listed(d.get("fields"))
        )
    }


def _served_reads(text, own=()) -> list[str]:
    """The record types ivn_rows serves (``own``: the manifest's own) that a print reads through a
    framework helper, once each."""
    served = {t.casefold(): t for t in (*PRINT_SERVED_TYPES, *own)}
    out = []
    for m in _PRINT_TYPED_READ_RE.finditer(text if isinstance(text, str) else ""):
        rt = served.get((m.group(1) if m.group(1) is not None else m.group(2)).strip().casefold())
        if rt and rt not in out:
            out.append(rt)
    return out


def _templated_address(text: str) -> bool:
    for m in _ADDRESS_RE.finditer(text):
        value = next((g for g in m.groups() if g is not None), "")
        templated = "{{" in value or "{%" in value or "{#" in value
        if templated and not _PLAIN_REFERENCE_RE.match(value):
            return True
    return False


def _print_format_warnings(m: dict) -> list[dict]:
    pfs = m.get("print_formats")
    out = []
    for i, p in enumerate(pfs if isinstance(pfs, list) else []):
        for k in ("html", "css"):
            if isinstance(p, dict) and isinstance(p.get(k), str) and _PRINT_READER_RE.search(p[k]):
                out.append(
                    {
                        "what": "framework_reader",
                        "where": f"print_formats[{i}].{k}",
                        "text": PRINT_READER_WARNING,
                    }
                )
    return out


def _minutes_refusal(n: dict):
    """A *Minutes* notification names its datetime field and an offset of 10 or more,
    as the install's own save asks (the framework's Notification); told here, where the partner is.
    """
    if n.get("event") not in MINUTES_EVENTS:
        return None
    off = n.get("minutes_offset")
    if not n.get("datetime_changed"):
        return (
            f"{n['event']} needs datetime_changed, the datetime field it counts from: name one, or "
            "use Days Before or Days After with a date field"
        )
    if isinstance(off, bool) or not isinstance(off, (int, float)):
        return (
            f"{n['event']} needs minutes_offset as a whole number of minutes before or after "
            f"that time to send: {MINUTES_LEAST} or more"
        )
    if off < MINUTES_LEAST:
        return (
            f"minutes_offset must be at least {MINUTES_LEAST} minutes: the site checks at that "
            f"pace, so set {MINUTES_LEAST} or more"
        )
    return None


def _notifications(v: _V):
    for i, n in enumerate(v.list_of("notifications")):
        w, name, dt = f"notifications[{i}]", n.get("name"), n.get("document_type")
        if n.get("channel", "Email") not in NOTIFY_CHANNELS:
            v.refuse(
                w,
                name,
                "a notification uses e-mail or the in-app bell: another channel sends through an "
                "outside service the consent cannot name",
            )
        if _within(dt, TILL_RECORDS) and n.get("event") not in DATE_EVENTS:
            v.refuse(
                w,
                name,
                f"on {dt}, one of the till's own records, a notification is Days Before, Days After, "
                "Minutes Before or Minutes After a date or time: any other event runs inside the till's "
                "save, and an error in it stops the sale",
            )
        why = _minutes_refusal(n)
        if why:
            v.refuse(w, name, why)
        v.no_script(f"{w}.message", name, n.get("message"))
        # its condition, subject and message are evaluated with a Server Script's globals (database
        # writes included), inside the save that sends it: a condition is a plain comparison only
        conditions = [n.get("condition")] + [
            r.get("condition") for r in n.get("recipients") or [] if isinstance(r, dict)
        ]
        if any(c and not _PLAIN_CONDITION_RE.fullmatch(str(c).strip()) for c in conditions):
            v.refuse(w, name, NOTIFY_CODE_REASON)
        for k in ("subject", "message"):
            if isinstance(n.get(k), str) and (_SHOP_DATA_RE.search(n[k]) or template_calls(n[k])):
                v.refuse(f"{w}.{k}", name, NOTIFY_CODE_REASON)
        # the framework sets this field after each alert and saves the record: the app's own field only
        prop = n.get("set_property_after_alert")
        if prop and (prop not in _own_fields(v, dt) - STD_FIELDS or (dt, prop) in v.results):
            v.refuse(
                w,
                name,
                "set_property_after_alert names one of the app's own fields: the record is saved after "
                "each alert, so a standard field (a discount, a status) would change a figure",
            )
        for k in ATTACH_FILE_KEYS:
            if k in n:
                v.refuse(
                    f"{w}.{k}",
                    name,
                    "a file named by a field can be any private file on the site, mailed with no "
                    "rights check to an address the consent does not show",
                )
        defaults = {f.get("fieldname") for f in _added_fields(v, dt) if f.get("default")}
        for j, rcp in enumerate(n.get("recipients") or []):
            if not isinstance(rcp, dict) or set(rcp) - RECIPIENT_KEYS:
                v.refuse(
                    f"{w}.recipients[{j}]",
                    name,
                    "a notification goes to the holders of a role or to a field of the record (by "
                    "e-mail a field reaches whatever address it holds), never to an address written in "
                    "the manifest: the consent could not show it",
                )
            elif rcp.get("receiver_by_document_field") in defaults:
                v.refuse(
                    f"{w}.recipients[{j}]",
                    name,
                    "a recipient field the app gives a default would mail an address the consent does "
                    "not show: leave the default out and let the shop fill the field",
                )
            else:
                _roles(v, f"{w}.recipients[{j}]", name, [rcp.get("receiver_by_role")])


_ICON_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


def _workspaces(v: _V):
    for i, ws in enumerate(v.list_of("workspaces")):
        w, name = f"workspaces[{i}]", ws.get("name")
        # Desk writes the icon into an unquoted attribute and an href, raw
        icon = ws.get("icon")
        if "icon" in ws and not (
            isinstance(icon, str) and len(icon) <= 40 and _ICON_RE.fullmatch(icon)
        ):
            v.refuse(
                f"{w}.icon",
                name,
                "a workspace icon is an icon's name: lower-case letters, digits and -",
            )
        for j, b in enumerate(ws.get("blocks") or []):
            bw = f"{w}.blocks[{j}]"
            if isinstance(b, dict) and b.get("type") == "custom_block":
                v.refuse(
                    bw,
                    name,
                    "a custom block carries script that runs in the browser of everyone who opens "
                    "the workspace, administrators included",
                )
            elif isinstance(b, dict):
                v.no_script(bw, name, json.dumps(b.get("data") or {}))
        for j, s in enumerate(ws.get("shortcuts") or []):
            sw = f"{w}.shortcuts[{j}]"
            if isinstance(s, dict) and set(s) & SHORTCUT_SCRIPT_KEYS:
                v.refuse(
                    sw,
                    name,
                    "a shortcut carries no stats_filter, format or color: Desk runs the filter as "
                    "script in every viewer's browser and writes the other two raw",
                )
            label = s.get("label") if isinstance(s, dict) else None
            if isinstance(label, str) and set(label) & set('<>"&'):
                v.refuse(sw, name, 'a shortcut label is plain text, with no <, >, " or &')


def _sale_attributes(v: _V):
    for i, a in enumerate(v.list_of("sale_attributes")):
        if a.get("required"):
            v.refuse(
                f"sale_attributes[{i}]",
                a.get("name"),
                "a required sale detail would stop every sale on every till that does not fill it",
            )


def _webhooks(v: _V):
    for i, h in enumerate(v.list_of("webhooks")):
        w, name = f"webhooks[{i}]", h.get("name")
        if h.get("url") not in v.urls:
            v.refuse(
                w,
                name,
                "a webhook calls an address the manifest lists in allowed_urls: the consent shows the "
                "shop each one",
            )
        if "json" in h:
            v.refuse(
                w,
                name,
                "a webhook sends the thin body (record type, name, event, time): a body of its own is a "
                "template that can read any record without rights and send it to the address; your "
                "service reads the record with its own key",
            )
        if h.get("condition") and h.get("event") == "workflow_transition":
            v.refuse(
                w,
                name,
                "a webhook on workflow_transition is sent when a step that names it is taken, and "
                "its condition is not read there: filter in your own service, or on the step",
            )
        elif h.get("condition") and _within(h.get("doctype"), TILL_RECORDS):
            v.refuse(
                w,
                name,
                f"a webhook condition on {h.get('doctype')}, one of the till's own records, runs inside "
                "every save of it, and an error in it stops the sale; filter in your own service",
            )


# ── v2 kinds ─────────────────────────────────────────────────────────────────


def _own_doctype(v: _V, dt: str) -> list:
    """The fields a manifest gives its own record type ``dt``."""
    d = next(
        (d for d in v.m.get("doctypes") or [] if isinstance(d, dict) and d.get("name") == dt), None
    )
    return [f for f in (d or {}).get("fields") or [] if isinstance(f, dict)]


def _added_fields(v: _V, dt: str) -> list:
    """The fields a manifest gives ``dt``: its own record type's, or the ones it adds to the shop's."""
    added = [
        c for c in v.m.get("custom_fields") or [] if isinstance(c, dict) and c.get("dt") == dt
    ]
    return _own_doctype(v, dt) + added


def _own_fields(v: _V, dt: str) -> set:
    """The fields a manifest gives ``dt``: its own record type's, or the ones it adds to the shop's."""
    added = {
        c.get("fieldname")
        for c in v.m.get("custom_fields") or []
        if isinstance(c, dict) and c.get("dt") == dt
    }
    return {f.get("fieldname") for f in _own_doctype(v, dt)} | added | STD_FIELDS


def report_names(r: dict) -> list:
    """The field names a report's columns and filters read, as written."""
    filters = r.get("filters") if isinstance(r.get("filters"), list) else []
    return [
        c
        for c in (r.get("columns") if isinstance(r.get("columns"), list) else [])
        + [f[0] for f in filters if isinstance(f, list) and f]
        if isinstance(c, str)
    ]


def report_tables(r: dict) -> set:
    """The tables a report reads rows from (more than one is refused)."""
    return {c.split(".")[0] for c in report_names(r) if "." in c}


def _reports(v: _V):
    for i, r in enumerate(v.list_of("reports")):
        w, name = f"reports[{i}]", r.get("name")
        kind = r.get("report_type", "Report Builder")
        if kind == "Query Report":
            v.refuse(
                w,
                name,
                "a query report is SQL text run against the shop's whole database; use Report Builder",
            )
        elif kind == "Script Report":
            v.refuse(w, name, "a script report is Python run inside the shop; use Report Builder")
        ob = r.get("order_by")
        if ob is not None and not (
            isinstance(ob, str) and re.match(r"^[a-z][a-z0-9_]{0,62}( (asc|desc))?$", ob)
        ):
            v.refuse(
                w,
                name,
                "order_by is one field name, optionally followed by asc or desc: it is written into "
                "the report's database query",
            )
        # one of the page sizes Desk's report screen offers (without one the installer saves 2500)
        if r.get("page_length") is not None and r.get("page_length") not in PAGE_LENGTHS:
            v.refuse(w, name, "page_length is 20, 100, 500 or 2500 rows")
        _roles(v, w, name, r.get("roles"))


PAGE_LENGTHS = (20, 100, 500, 2500)


def _roles(v: _V, w, name, roles):
    if isinstance(roles, list) and any(_public(x) for x in roles):
        v.refuse(w, name, PUBLIC_REASON)


def _number_cards(v: _V):
    for i, c in enumerate(v.list_of("number_cards")):
        v.no_script(f"number_cards[{i}].label", c.get("name"), c.get("label"))  # drawn as markup


def _dashboard_charts(v: _V):
    for i, c in enumerate(v.list_of("dashboard_charts")):
        _roles(v, f"dashboard_charts[{i}]", c.get("name"), c.get("roles"))


def _workflows(v: _V):
    for i, wf in enumerate(v.list_of("workflows")):
        w, name, dt = f"workflows[{i}]", wf.get("name"), wf.get("document_type")
        if _within(dt, TILL_RECORDS):
            v.refuse(
                w,
                name,
                f"a workflow on {dt}, one of the till's own records, would hold the till's sale or new "
                "customer for an approval nobody at the counter gives",
            )
            continue
        own = _own_fields(v, dt) - STD_FIELDS
        states, trs, seen = wf.get("states"), wf.get("transitions"), {}
        # packageflows: the workflow may move a status the app's record already has,
        # as a Desk user's may; the framework then makes no state field of its own
        if "workflow_state_field" in wf:
            field = wf["workflow_state_field"]
            row = next(
                (
                    x
                    for x in _own_doctype(v, dt)
                    if isinstance(field, str) and x.get("fieldname") == field
                ),
                {},
            )
            options = {x.strip() for x in str(row.get("options") or "").split("\n") if x.strip()}
            order = [
                st.get("state")
                for st in (states if isinstance(states, list) else [])
                if isinstance(st, dict)
            ]
            # a new record takes the default, else the first option, and the framework refuses
            # one that does not start at the first state (an empty start is set to it)
            start = str(row.get("default") or str(row.get("options") or "").split("\n")[0]).strip()
            if (
                row.get("fieldtype") != "Select"
                or options != set(order)
                or (start and order and start != order[0])
            ):
                v.refuse(
                    w,
                    name,
                    "workflow_state_field names a Select field of the app's own record type whose "
                    "options are exactly the workflow's states, and whose default (or, with none, "
                    "first option) is the first state, where a new record starts: the workflow "
                    "moves that field, and every other change of it must then be one of its steps",
                )
        for j, st in enumerate(states if isinstance(states, list) else []):
            if not isinstance(st, dict):
                continue
            _roles(v, f"{w}.states[{j}]", name, [st.get("allow_edit")])
            if st.get("update_field") and st["update_field"] not in own:
                v.refuse(
                    f"{w}.states[{j}]",
                    name,
                    "update_field is one of the app's own fields: a workflow writes it and then submits, "
                    "so a standard field (a warehouse, a tax, a discount) would post a figure nobody chose",
                )
        for j, t in enumerate(trs if isinstance(trs, list) else []):
            if isinstance(t, dict):
                _roles(v, f"{w}.transitions[{j}]", name, [t.get("allowed")])
                # librarywalk72 (conditionwords): the step's condition in the partner's own words,
                # shown on the package page in place of "its condition is met"; plain text, as a
                # shortcut label is
                words = t.get("condition_words")
                if "condition_words" in t and not (
                    isinstance(words, str)
                    and 0 < len(words.strip()) <= CONDITION_WORDS_MAX
                    and not set(words) & set('<>"&')
                ):
                    v.refuse(
                        f"{w}.transitions[{j}]",
                        name,
                        f"condition_words is plain text of 1 to {CONDITION_WORDS_MAX} characters, "
                        "with no <, >, \" or &: the step's condition as a store manager would say it",
                    )
                if "tasks" in t:
                    _step_tasks(v, f"{w}.transitions[{j}]", name, dt, t, seen)
        if "workflow_data" in wf:
            _workflow_picture(v, w, name, wf)


# workflowsteps: the tasks of ours a step may name (v16's ``workflow_methods``, registered in
# hooks.py). A name is the key every step that picks it stores: once shipped it never changes.
APPLY_PRICE = "Apply the approved price"
STEP_TASKS = (APPLY_PRICE,)
PRICE_FIELDS = ("item", "price_list", "new_rate")  # what it reads (workflow_tasks; S14's names)


def _step_tasks(v: _V, where: str, name, dt, t: dict, seen: dict):
    """workflowsteps: a step's tasks name one of the app's own webhooks, on this workflow's record
    type and the event ``workflow_transition`` (sent after the step is saved), or one of ours (run
    inside the step's save); never a script. Two steps that leave one state by one action share one
    tasks record (``manifest_install.tasks_name``), so they carry the same tasks."""
    tasks = t["tasks"]
    say = '{"webhook": "<one of this app\'s webhooks>"} or {"task": "Apply the approved price"}'
    if not isinstance(tasks, list):
        v.refuse(where, name, f"tasks is a list of tasks, each {say}")
        return
    key = (t.get("state"), t.get("action"))
    if seen.setdefault(key, tasks) != tasks:
        v.refuse(
            where,
            name,
            f"two steps leave {key[0]} by {key[1]} with different tasks, and a step's tasks are kept "
            "once for both: give them the same tasks",
        )
    hs = v.m.get("webhooks")
    hooks = {h.get("name"): h for h in (hs if isinstance(hs, list) else []) if isinstance(h, dict)}
    for x in tasks:
        if not isinstance(x, dict) or len(x) != 1 or not (x.get("webhook") or x.get("task")):
            v.refuse(
                where,
                name,
                f"each task names one thing, {say}, and nothing else, asynchronous included: the app's "
                "webhook is always "
                "sent after the step is saved, and iVendNext's tasks always run inside it",
            )
        elif "webhook" in x and x["webhook"] not in hooks:
            v.refuse(
                where,
                name,
                f"no webhook called '{x['webhook']}' in this app: a step names one of the app's own "
                "webhooks",
            )
        elif "webhook" in x and (
            hooks[x["webhook"]].get("event") != "workflow_transition"
            or hooks[x["webhook"]].get("doctype") != dt
        ):
            v.refuse(
                where,
                name,
                f"the webhook {x['webhook']} that a step names is sent on that step alone: set its "
                f"event to workflow_transition and its doctype to {dt}",
            )
        elif "task" in x and x["task"] not in STEP_TASKS:
            v.refuse(
                where,
                name,
                f"'{x['task']}' is not one of iVendNext's tasks ({', '.join(STEP_TASKS)}): a step "
                "runs one of the app's webhooks or one of these, never a script",
            )
        elif x.get("task") == APPLY_PRICE and _own_doctype(v, dt):
            lacks = [f for f in PRICE_FIELDS if f not in _own_fields(v, dt)]
            if lacks:
                v.refuse(
                    where,
                    name,
                    f"Apply the approved price reads the fields {', '.join(PRICE_FIELDS)} of {dt}: "
                    f"add {', '.join(lacks)}",
                )


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for y in x.values():
            yield from _strings(y)
    elif isinstance(x, list):
        for y in x:
            yield from _strings(y)


def _workflow_picture(v: _V, w: str, name, wf: dict):
    """workflowkeep: the Workflow Builder's layout, exported from the Builder: plain data, and every
    arrow joins boxes the manifest has (the Builder will not open a picture whose arrow names a
    missing box). A state's box is matched to it by its ``workflow_builder_id``."""
    pic = wf["workflow_data"]
    if not isinstance(pic, list) or any(not isinstance(b, dict) for b in pic):
        v.refuse(
            w,
            name,
            "workflow_data is the Workflow Builder's layout as it stores it: a list of its boxes",
        )
        return
    for s in _strings(pic):
        v.no_script(f"{w}.workflow_data", name, s)
    rows = [r for r in (wf.get("states") or []) if isinstance(r, dict)]
    states = {str(r["workflow_builder_id"]) for r in rows if r.get("workflow_builder_id")}
    actions = {str(b.get("id")) for b in pic if b.get("type") == "action"}
    ends = [
        x
        for b in pic
        for x in (
            [(b.get("data") or {}).get("from_id"), (b.get("data") or {}).get("to_id")]
            if b.get("type") == "action"
            else [b.get("source"), b.get("target")]
            if b.get("type") == "transition"
            else []
        )
    ]
    lost = sorted({str(x) for x in ends} - states - actions)
    if lost:
        v.refuse(
            w,
            name,
            f"the layout's arrows name boxes no state or step carries ({', '.join(lost)}): export "
            "the workflow again from the Workflow Builder, with each state's workflow_builder_id",
        )


def _naming_rules(v: _V):
    for i, n in enumerate(v.list_of("naming_rules")):
        why = _numbered(n.get("document_type"))
        if why:
            v.refuse(f"naming_rules[{i}]", n.get("document_type"), why)


def _endpoint(v: _V, w: str, name, url):
    if not isinstance(url, str) or url not in v.urls or not url.startswith("https://"):
        v.refuse(
            w, name, "endpoint_url must be an https address the manifest lists in allowed_urls"
        )


def _remote_keys(v: _V):
    for i, k in enumerate(v.list_of("remote_keys")):
        _endpoint(v, f"remote_keys[{i}]", k.get("key"), k.get("endpoint_url"))


# ── the shipped extension points ─────────────────────────────────────────────
# The product validates every record when the installer inserts it (its own `validate`), and a refusal there is
# reported word for word; these checks refuse EARLY, in words a partner reads, only what the kit itself decides: what is
# switched on, what carries a secret, which address, which role, which record a declaration points at.

# each extension point's answers when its service is down (`Point.down_answers`, the first the product's default)
DOWN_ANSWERS = {
    "desk_action": ("refuse",),
    "page": ("refuse",),
    "check": ("allow_and_flag", "refuse", "ask"),
    "capture": ("allow_and_flag", "refuse"),
    "doccheck": ("allow_and_flag", "refuse", "ask"),
    # P-FULFIL: fixed — a paid sale is never undone, the receipt waits
    "fulfil": ("wait",),
    # a pricing module that cannot answer takes nothing off: the shop's own price
    "price": ("no_adjustment",),
    # fixed — a payer service that cannot answer means no cover
    "payer": ("no_cover",),
    # earn: fixed — the sale stands, nothing prints for that app
    "earn": ("nothing",),
}
PAGE_KEYS = {
    "page_placement",
    "page_roles",
    "page_send_user",
    "page_send_sale",
    "page_returns_message",
    "page_returns_sale_attributes",
    "page_height",
    "page_route",
}
# the page's own short address, for people who never open the Desk (app_pages.ROUTE_RE)
PAGE_ROUTE_RE = re.compile(r"^/[a-z0-9][a-z0-9-]{0,38}[a-z0-9]$")


def _page_route(v: _V, w, key, s: dict) -> None:
    if "page_route" not in s:
        return
    route = s["page_route"]
    if not isinstance(route, str) or not PAGE_ROUTE_RE.fullmatch(route):
        v.refuse(
            w,
            key,
            "page_route is / and 2 to 40 small letters, digits or hyphens, such as /delivery",
        )
    elif s.get("page_placement") not in ("Desk page", "Till key and Desk page"):
        v.refuse(
            w,
            key,
            "page_route is for a page that opens in Desk: set page_placement to 'Desk page' or "
            "'Till key and Desk page', or leave page_route out",
        )
    elif not s.get("page_roles"):
        v.refuse(
            w,
            key,
            "name who opens the page in page_roles: with none, only Desk users may, and a "
            "page_route is for people who never open the Desk",
        )


def _extension_subscriptions(v: _V):
    for i, s in enumerate(v.list_of("extension_subscriptions")):
        w, key = f"extension_subscriptions[{i}]", s.get("key")
        # librarywalk72 (checklabel): the install's save refuses it (partner_point.
        # validate_subscription), so Check says it first, in its words
        label = s.get("label")
        if not isinstance(label, str) or not 0 < len(label.strip()) <= 40:
            v.refuse(w, key, "The label must be 1 to 40 characters.")
        if "max_discount_percent" in s:
            v.refuse(
                w,
                key,
                "the most a module may take off a line is the shop's to set: a manifest's service is "
                "installed at 0 and the shop raises it",
            )
        if s.get("transport", "remote") != "wasm":
            _endpoint(v, w, key, s.get("endpoint_url"))
        if s.get("point") == "payer":
            _payer_settings(v, w, key, s.get("settings"))
        _roles(v, w, key, s.get("page_roles"))
        _page_route(v, w, key, s)


def _payer_settings(v: _V, w, key, settings) -> None:
    """The clearing mode is the shop's: its account is on the shop's own books."""
    if not isinstance(settings, dict):
        return
    if "clearing_mode" in settings:
        v.refuse(
            w,
            key,
            "the clearing mode is the shop's to pick (its account is on the shop's books): a "
            "manifest installs the payer service without one",
        )
    _roles(v, w, key, [settings.get("bill_back_role")])


def _app_user_rights(v: _V):
    """S: the rights the install gives the app's own user at the till, by Retail Permission field."""
    rights = v.m.get("app_user_rights")
    if rights is not None and (
        not isinstance(rights, list)
        or not rights
        or any(not isinstance(r, str) or not r for r in rights)
    ):
        v.refuse(
            "app_user_rights",
            None,
            "app_user_rights is a list of the Retail Permission fields the app's own user needs",
        )


def _planning_screens(v: _V):
    """growthpage: which of the package's own screens the chain's *Planning* home lists
    (``business_logic/planning.py``; the contract is the partner programme's *An app says which of
    its screens are planning tools*). A mark changes where a screen is listed and nothing a person
    may do, so it asks for no consent."""
    marked = v.list_of("planning_screens")
    if not marked:
        return
    held = {
        "doctype": {d.get("name"): d for d in v.list_of("doctypes")},
        "report": {r.get("name"): r for r in v.list_of("reports")},
        "workspace": {w.get("name"): w for w in v.list_of("workspaces")},
        "page": {
            s.get("key"): s
            for s in v.list_of("extension_subscriptions")
            if s.get("page_placement") in ("Desk page", "Till key and Desk page")
        },
    }
    cards, seen = {c.get("name") for c in v.list_of("number_cards")}, set()
    for i, s in enumerate(marked):
        w, kind, name, line = f"planning_screens[{i}]", s.get("kind"), s.get("name"), s.get("line")
        plain = isinstance(kind, str) and isinstance(name, str)
        screen = held.get(kind, {}).get(name) if plain else None
        if screen is None:
            v.refuse(
                w,
                name,
                "name one screen this package brings: kind doctype, report, workspace or page, and "
                "its name (a page by its key in extension_subscriptions, placed on Desk)",
            )
        elif screen.get("istable"):
            v.refuse(w, name, "a child table has no screen: name the record type that holds it")
        elif (kind, name) in seen:
            v.refuse(w, name, "this screen is named twice: keep one entry")
        seen.add((kind, name) if plain else i)
        says = s.get("says")
        if "says" in s and not (isinstance(says, str) and 0 < len(says.strip()) <= 75):
            v.refuse(w, name, "says is one sentence of up to 75 characters: what the tool is for")
        if line is None:
            continue
        text = line.get("text") if isinstance(line, dict) else None
        if s.get("set_up"):
            v.refuse(
                w, name, "a set-up screen is listed behind Set-up, with no line: take line off"
            )
        elif not isinstance(line, dict) or line.get("number_card") not in cards:
            v.refuse(w, name, "line names one of this package's own number_cards")
        elif not isinstance(text, str) or len(text) > 40 or text.count("{0}") != 1:
            v.refuse(
                w,
                name,
                "line has a text of up to 40 characters with {0} once, where the card's figure "
                "goes: '{0} stores to range'",
            )


def _role_rights(v: _V):
    """X109 (b): rights for the app's OWN roles (named with its prefix) on any record type, the
    retailer's included — an app may do what an administrator does in Desk (2026-11-03). A
    retailer's role is the retailer's to grant. ``rolerightspages`` (2026-11-09): an entry may name
    a ``report`` or a ``page`` instead of a ``doctype``, to give the role that Report or Page (the
    administrator's *Role Permission for Page and Report*); it has no ``rights``."""
    seen = set()
    for i, r in enumerate(v.list_of("role_rights")):
        w, role = f"role_rights[{i}]", r.get("role")
        target = [k for k in ("doctype", "report", "page") if k in r]
        kind = target[0] if len(target) == 1 else "doctype"
        name = r.get(kind)
        if (kind, name, role) in seen:
            v.refuse(
                w,
                role if isinstance(role, str) else None,
                "one entry per record type and role: put every right of the pair in it"
                if kind == "doctype"
                else f"one entry per {kind} and role",
            )
        seen.add((kind, name, role))
        if (
            len(target) != 1
            or not isinstance(name, str)
            or not name
            or (kind != "doctype" and "rights" in r)
        ):
            v.refuse(
                w,
                None,
                "an entry names exactly one of doctype (the record type the role gets rights on, "
                "with its rights), report or page (the one the role may open; it takes no rights)",
            )
        if not isinstance(role, str) or not role.startswith(f"{v.prefix} ") or _odd(role):
            v.refuse(
                w,
                role if isinstance(role, str) else None,
                f"Name a role of your own (it starts with {v.prefix}); the retailer gives their "
                "own roles rights in Role Permissions Manager.",
            )
        if kind != "doctype":
            continue
        rights = r.get("rights")
        if (
            not isinstance(rights, list)
            or not rights
            or any(x not in DOCPERM_RIGHTS for x in rights)
            or len(set(rights)) != len(rights)
        ):
            v.refuse(
                w,
                role if isinstance(role, str) else None,
                "rights lists each right the role gets, once, by the name a permissions row takes: "
                + ", ".join(DOCPERM_RIGHTS),
            )


def _plain_value(x) -> bool:
    return isinstance(x, (str, int, float))


def _records(v: _V):
    """X109 (c): default records made at install if missing, as the administrator would in Desk. Never
    a document that posts (the retailer's to make), never one of the till's own records (the till
    writes them as it sells) and never one of the framework's AI records (a trigger runs as the user
    it names); a master (Customer Group) is allowed. No allow-list of types
    (2026-11-05): the site refuses a submittable type by its own meta (``_site_refusals_v2``)."""
    submittable = {
        d.get("name")
        for d in v.m.get("doctypes") or []
        if isinstance(d, dict) and d.get("is_submittable")
    }
    for i, r in enumerate(v.list_of("records")):
        w, dt, name, values = f"records[{i}]", r.get("doctype"), r.get("name"), r.get("values")
        if not isinstance(dt, str) or not dt:
            v.refuse(w, None, "doctype names the record type of the default record")
            continue
        if _within(dt, TILL_RECORDS):
            v.refuse(
                w,
                name if isinstance(name, str) else None,
                f"{dt} is one of the till's own records, which the till writes as it sells; the "
                "retailer makes these.",
            )
        elif dt in POSTING or dt in submittable:
            v.refuse(
                w,
                name if isinstance(name, str) else None,
                "A document that posts is the retailer's to make.",
            )
        elif dt.startswith("Flow "):  # so is every type of the framework's agents named
            v.refuse(
                w,
                name if isinstance(name, str) else None,
                f"{dt} is one of the framework's own AI records (its agents, triggers, tools and "
                "models), which the retailer makes: a trigger acts by itself, as any user it names. "
                "For steps that run when a record changes, use automation_flows, which act as the "
                "app's own user; for AI, use your own service, fed by the events of "
                "registered_applications",
            )
        if name is not None and (not isinstance(name, str) or not name):
            v.refuse(w, None, "name, when given, is the record's name (its id in Desk)")
        if not isinstance(values, dict) or not values:
            v.refuse(
                w,
                name if isinstance(name, str) else None,
                "values is an object of the fields the record is made with",
            )
            continue
        if "opening_stock" in values:  # an Item's opening stock posts a stock entry at its insert
            v.refuse(
                w,
                name if isinstance(name, str) else None,
                "A document that posts is the retailer's to make: opening_stock books stock",
            )
        own_fields = next(
            (
                {f.get("fieldname") for f in d.get("fields") or [] if isinstance(f, dict)}
                for d in v.m.get("doctypes") or []
                if isinstance(d, dict) and d.get("name") == dt
            ),
            None,
        )
        if own_fields is not None:
            for k in sorted(set(values) - own_fields - STD_FIELDS - {"doctype", "name"}):
                v.refuse(w, name if isinstance(name, str) else None, f"{dt} has no field {k}")
        if any(k in ("doctype", "name") for k in values):
            v.refuse(
                w,
                name if isinstance(name, str) else None,
                "values carries the record's fields; its name goes in name, and doctype beside it",
            )
        if name is None and not any(_plain_value(x) for x in values.values()):
            v.refuse(
                w,
                None,
                "a record with no name needs at least one plain value (text or a number) to be found by",
            )
        for k, x in values.items():
            if isinstance(x, str):
                v.no_script(w, name if isinstance(name, str) else k, x)


# ── flowskind: an automation flow in a package (v16 sites) ───────────────────
# When a record is made, changed, submitted or cancelled, the site does the flow's steps, later, in
# a background job, as the app's own user (``manifest_install.flow_values``). The four steps a
# package may carry, by the words the flow's form shows, with the keys each takes and the engine's
# own name for it (the installer writes that one).
FLOW_EVENT = "Custom Event"
FLOW_TRIGGERS = (
    "Doc Created",
    "Doc Updated",
    "Field Value Changed",
    "Doc Submitted",
    "Doc Cancelled",
    FLOW_EVENT,
)
# packageflows: the till's events a flow may start on, each with the record it is about:
# hooks.py ``automation_events``, raised after the commit by flow_events.py, so the match
# runs in that job and never inside the till's save. Held here because this file runs without a
# site (the kit's copy); test_packageflows pins it to the hook.
FLOW_EVENTS = {
    "sale.booked": "POS Invoice",
    "return.booked": "POS Invoice",
    "pos_closing_entry.on_submit": "POS Closing Entry",
}
FLOW_SET, FLOW_ADD = "Set Field Value", "Increment Field Value"
FLOW_MAKE, FLOW_TELL = "Create Document", "Send Notification"
FLOW_STEPS = {
    FLOW_SET: ("SetFieldValue", ("field", "value", "values")),
    FLOW_ADD: ("IncrementFieldValue", ("field", "amount")),
    FLOW_MAKE: ("CreateDocument", ("doctype", "values")),
    FLOW_TELL: ("SendNotification", ("channel", "recipients", "subject", "message")),
}
FLOW_WRITES = (FLOW_SET, FLOW_ADD)  # the two that save the record they aim at
FLOW_KEYS = {
    "name",
    "document_type",
    "trigger_type",
    "trigger_field",
    "from_value",
    "to_value",
    "custom_event",
    "filters",
    "actions",
}
FLOW_STEP_KEYS = {"action_type", "target", "target_doctype"}
# Python the engine evaluates inside the save (the flow's) or in the job (a step's), and the steps
# that need one
FLOW_CODE_KEYS = {"condition", "step_condition", "related_condition", "parent_step", "branch"}
FLOW_USER_KEYS = {"run_as", "automation_user"}
FLOW_REFUSED_STEPS = {
    "callwebhook": "a flow in a package calls no address: the webhooks kind is the door, with an "
    "address the consent shows and the thin body",
    "assigntouser": "a flow in a package assigns nobody: it would name a user of the shop, which "
    "a package cannot know; tell the record's owner (Send Notification to @owner)",
    "runscript": "a script step runs partner code inside the shop's site",
}
# our own retail task, by its code and by its words (``APPLY_PRICE``): an admin's own flow may
# pick it, a package's never
for _k in ("applyapprovedprice", "applytheapprovedprice"):
    FLOW_REFUSED_STEPS[_k] = (
        "the approved price is applied when a person approves: name the task on the approval "
        "step (workflows, tasks), never in a flow that runs by itself"
    )
FLOW_OPERATORS = ("=", "!=", ">", ">=", "<", "<=", "in", "not in", "like", "not like", "is")
FLOW_NUMBERS = ("Int", "Float", "Currency", "Percent")
FLOW_RECIPIENTS = ("@owner", "@assignees")
FLOW_CHANNELS = ("Email", "System")
# the one template a step's text may hold: a whole reference to a field of the record the step
# aims at (doc) or of the record that started the flow (trigger)
_FLOW_REFERENCE_RE = re.compile(r"\{\{\s*(doc|trigger)\.[a-z][a-z0-9_]*\s*\}\}")
_FLOW_TEMPLATE_RE = re.compile(r"\{\{|\}\}|\{%|%\}|\{#|#\}")
FLOW_TEMPLATE_REASON = (
    "a step's text is a template the site runs with a Server Script's globals (reads with no "
    "rights, writes, outside calls): it holds plain text and whole field references only, "
    "{{ doc.field }} for the record the step aims at and {{ trigger.field }} for the record "
    "that started the flow"
)


def _flow_text_ok(x) -> bool:
    """Plain text, or text whose only template marks are whole field references."""
    return not isinstance(x, str) or not _FLOW_TEMPLATE_RE.search(_FLOW_REFERENCE_RE.sub("", x))


def _flow_filters_ok(filters) -> bool:
    """A flow's filters as the form's builder stores them: rows ``[field, operator, value]``,
    ``"and"`` / ``"or"`` between them, a nested list for a group. Field matches only."""
    if not isinstance(filters, list):
        return False
    for x in filters:
        if x in ("and", "or"):
            continue
        if isinstance(x, list) and x and isinstance(x[0], list):
            if not _flow_filters_ok(x):
                return False
            continue
        if not (
            isinstance(x, list)
            and len(x) == 3
            and isinstance(x[0], str)
            and _FIELD_RE.match(x[0])
            and x[1] in FLOW_OPERATORS
            and all(_plain_value(y) for y in (x[2] if isinstance(x[2], list) else [x[2]]))
        ):
            return False
    return True


def flow_step_name(x) -> str:
    return re.sub(r"[^a-z]", "", str(x).lower())


def flow_targets(f: dict) -> dict:
    """``{link field: record type}`` for every record a flow's steps aim at besides the trigger."""
    return {
        s["target"]: s.get("target_doctype")
        for s in f.get("actions") or []
        if isinstance(s, dict) and isinstance(s.get("target"), str) and s["target"]
    }


def flow_rights(f: dict) -> dict:
    """``{record type: rights}`` the app's own user needs to run a flow, and no more: the engine
    asks read on the trigger and write on the record each step aims at (the trigger, unless the
    step names a link) before any step runs, and create to make a record. Never submit. The
    install gives its role exactly these (``manifest_install.grant_flow_rights``) and the consent
    names them."""
    out: dict = {}
    steps = [s for s in f.get("actions") or [] if isinstance(s, dict)]

    def give(dt, *rights):
        if isinstance(dt, str) and dt:
            out[dt] = sorted(set(out.get(dt, [])) | set(rights))

    give(f.get("document_type"), "read")
    for s in steps:
        if s.get("target"):
            give(s.get("target_doctype"), "read", "write")
        else:
            give(f.get("document_type"), "write")
        if s.get("action_type") == FLOW_MAKE:
            give(s.get("doctype"), "read", "write", "create")
    return out


def _automation_flows(v: _V):
    """flowskind: what a flow in a package may hold. It acts by itself, as the app's own user, so
    its refusals are the guard: field matches only, four steps, the app's own fields and record
    types, the record's own people, never the till's own records."""
    own_types = {
        d.get("name"): d
        for d in v.m.get("doctypes") or []
        if isinstance(d, dict) and isinstance(d.get("name"), str)
    }
    for i, f in enumerate(v.list_of("automation_flows")):
        w, name, dt = f"automation_flows[{i}]", f.get("name"), f.get("document_type")
        event = f.get("trigger_type") == FLOW_EVENT
        if (event or "custom_event" in f) and not (
            event
            and isinstance(f.get("custom_event"), str)
            and FLOW_EVENTS.get(f["custom_event"]) == dt
        ):
            v.refuse(
                w,
                name,
                "a flow on a till's event names its custom_event and, as document_type, the record "
                "that event is about: "
                + "; ".join(f"{k} on {x}" for k, x in FLOW_EVENTS.items())
                + " (trigger_type Custom Event; no other trigger takes custom_event)",
            )
            continue
        if not event and _within(dt, TILL_RECORDS):
            v.refuse(
                w,
                name,
                f"a flow on {dt}, one of the till's own records, is matched and queued inside "
                "the till's save, and an error there stops the sale: start the flow from a "
                "record the till does not write (a purchase order, a supplier, a record of the "
                "app's own)",
            )
            continue
        changed = f.get("trigger_type") == "Field Value Changed"
        if (
            f.get("trigger_type") not in FLOW_TRIGGERS
            or (changed and not isinstance(f.get("trigger_field"), str))
            # the site reads the two values only for a field's change, as plain text
            or any(
                k in f and not (changed and _plain_value(f[k])) for k in ("from_value", "to_value")
            )
        ):
            v.refuse(
                w,
                name,
                f"trigger_type is one of {', '.join(FLOW_TRIGGERS)}; Field Value Changed names "
                "its trigger_field, and it alone takes from_value and to_value, each a plain "
                "value (on any other trigger, match the value in filters)",
            )
        if set(f) & FLOW_CODE_KEYS or any(
            isinstance(s, dict)
            and (set(s) & FLOW_CODE_KEYS or s.get("step_type", "Action") != "Action")
            for s in f.get("actions") or []
        ):
            v.refuse(
                w,
                name,
                "a flow's conditions are field matches in filters ([field, operator, value]): "
                "condition, step_condition and related_condition are Python the site evaluates "
                "inside the shop's saves; an If needs one, and a Wait or a branch is not in a "
                "package",
            )
        if set(f) & FLOW_USER_KEYS:
            v.refuse(
                w,
                name,
                "a flow in a package always runs as the app's own user, with the app's own role "
                "(and the site's automatic Desk User role): leave run_as and automation_user out",
            )
        for k in sorted(set(f) - FLOW_KEYS - FLOW_CODE_KEYS - FLOW_USER_KEYS):
            v.refuse(
                w,
                name,
                "'enabled' is not read: the install switches the flow on, and the administrator "
                "switches it off on its record"
                if k == "enabled"
                else f"a flow carries {', '.join(sorted(FLOW_KEYS))}: '{k}' is not read",
            )
        if "filters" in f and not _flow_filters_ok(f["filters"]):
            v.refuse(
                w,
                name,
                "filters is a list of field matches, each [field, operator, value] with a plain "
                f"value and one of {', '.join(FLOW_OPERATORS)}, joined by 'and' or 'or'",
            )
        steps = f.get("actions")
        if not isinstance(steps, list) or any(not isinstance(s, dict) for s in steps):
            v.refuse(w, name, "actions is a list of steps, each an object with its action_type")
            continue
        for j, s in enumerate(steps):
            _flow_step(v, f"{w}.actions[{j}]", name, dt, s, own_types)  # dt: a till's event's too


def _flow_step(v: _V, w: str, name, dt, s: dict, own_types: dict):
    kind = s.get("action_type")
    if kind not in FLOW_STEPS:
        v.refuse(
            w,
            name,
            FLOW_REFUSED_STEPS.get(
                flow_step_name(kind),
                f"action_type is one of {', '.join(FLOW_STEPS)}: a flow in a package sets or "
                "adds to the app's own field, makes one of the app's own records, or tells the "
                "record's people",
            ),
        )
        return
    for k in sorted(
        set(s) - FLOW_STEP_KEYS - set(FLOW_STEPS[kind][1]) - FLOW_CODE_KEYS - {"step_type"}
    ):
        v.refuse(
            w,
            name,
            f"a {kind} step takes {', '.join(FLOW_STEPS[kind][1])}, and target with "
            f"target_doctype: '{k}' is not read",
        )
    aimed = dt
    targeted = kind != FLOW_TELL and ("target" in s or "target_doctype" in s)
    if targeted:
        aimed = s.get("target_doctype")
        if not (
            isinstance(s.get("target"), str)
            and _FIELD_RE.match(s["target"])
            and isinstance(aimed, str)
            and aimed
        ):
            v.refuse(
                w,
                name,
                "target names a Link field of the flow's record type, and target_doctype the "
                "record type that field links to: the step then acts on that linked record",
            )
            return
    # packageflows: a flow on a till's event aims at the till's record when a write step names no
    # target; making a record of the app's own, or telling the record's people, stays open
    if (targeted or kind in FLOW_WRITES) and _within(aimed, TILL_RECORDS):
        v.refuse(
            w,
            name,
            f"a step never aims at {aimed}, one of the till's own records: a save there "
            "from the background can meet the till's own save of the same record; keep the "
            "count on a record of the app's own that links to it (on a till's event, make "
            "one with a Create Document step)",
        )
        return
    texts = [s.get(k) for k in ("value", "subject", "message")]
    values = s.get("values")
    if (
        ("values" in s and not (isinstance(values, dict) and values))
        or not all(_plain_value(x) for x in [*(values or {}).values(), s.get("value", "")])
        or (kind == FLOW_SET and ("field" in s) != ("value" in s))
    ):
        v.refuse(
            w,
            name,
            "a step's values are plain (text or a number): value beside its field, or values "
            "as an object of field names and plain values",
        )
        return
    texts += list((values or {}).values())
    if not all(_flow_text_ok(x) for x in texts):
        v.refuse(w, name, FLOW_TEMPLATE_REASON)
    for x in texts:
        v.no_script(w, name, x)
    if kind in FLOW_WRITES:
        field = s.get("field") if isinstance(s.get("field"), str) else None
        fields = set(values or {}) | ({field} if field else set())
        own = _own_fields(v, aimed) - STD_FIELDS
        if not fields or fields - own or any((aimed, x) in v.results for x in fields):
            v.refuse(
                w,
                name,
                f"a {kind} step writes one of the app's own fields on {aimed} (a field the "
                "package adds there, or on its own record type): the step saves the record, so "
                "a standard field (a price, a status, a discount) would change a figure nobody "
                "chose",
            )
        elif kind == FLOW_ADD:
            types = {x.get("fieldname"): x.get("fieldtype") for x in _added_fields(v, aimed)}
            amount = s.get("amount")
            if (
                types.get(field) not in FLOW_NUMBERS
                or isinstance(amount, bool)
                or not isinstance(amount, (int, float))
            ):
                v.refuse(
                    w,
                    name,
                    "Increment Field Value adds amount, a number, to one of the app's own "
                    f"number fields ({', '.join(FLOW_NUMBERS)})",
                )
    elif kind == FLOW_MAKE:
        d = own_types.get(s["doctype"]) if isinstance(s.get("doctype"), str) else None
        fields = {x.get("fieldname") for x in (d or {}).get("fields") or [] if isinstance(x, dict)}
        if d is None or d.get("istable") or d.get("issingle") or set(values or {}) - fields:
            v.refuse(
                w,
                name,
                "Create Document makes one of the app's own record types (a list this package "
                "adds, never a table inside another record or a settings record), from values "
                "that name its own fields: a flow never makes one of the shop's records",
            )
    elif kind == FLOW_TELL:
        to = s.get("recipients")
        if (
            s.get("channel") not in FLOW_CHANNELS
            or not isinstance(to, list)
            or not to
            or any(x not in FLOW_RECIPIENTS for x in to)
            or "target" in s
        ):
            v.refuse(
                w,
                name,
                "Send Notification goes by Email or System (the in-app bell) to the owner "
                "(@owner) of the record that started the flow and the people it is assigned to "
                "(@assignees), with its own subject and message: never a named user, an address "
                "or an e-mail template, and it takes no target",
            )


def _desk_actions(v: _V):
    services = {
        s.get("key")
        for s in v.m.get("extension_subscriptions") or []
        if isinstance(s, dict) and s.get("point") == "desk_action"
    }
    for i, a in enumerate(v.list_of("desk_actions")):
        w, label = f"desk_actions[{i}]", a.get("label")
        if a.get("service") not in services:
            v.refuse(
                w,
                label,
                "service is the key of one of the manifest's own extension_subscriptions for the "
                "desk_action extension point (the installer makes the subscription first)",
            )
        _roles(v, w, label, a.get("roles"))


# ── the save rules' own lists: ONE home (save_rules binds the same names from here), so Check refuses
# what the install's save refuses, in its words, and the kit's copy of this file carries them ──
CONDITIONS_MAX = 3
DERIVED_TARGETS = ("Int", "Float", "Percent")
FORMULAS = ("scale", "days_until", "percent", "sum_rows", "count_rows", "days_between")
# a total of a table's rows, written on the record's own header
ROW_FORMULAS = ("sum_rows", "count_rows")
# the formulas that write only a field the shop added, on any record type: the totals of rows and
# days between two dates; v1's three keep v1's regime
SHOP_ONLY_FORMULAS = ROW_FORMULAS + ("days_between",)

# a derived value never writes a field a total is computed from (``docs/extending``
# Trap 5): any name holding one of these words, whatever its type
TOTALS_WORDS = (
    "amount",
    "rate",
    "total",
    "price",
    "discount",
    "tax",
    "qty",
    "margin",
    "conversion",
    "paid",
    "outstanding",
    "commission",
    "exchange",
    "incentive",
    "allocated",
    "change",
    "opening",  # Item.opening_stock books a valued opening entry
)

RULE_KEYS = {
    "rule_name",
    "record_type",
    "child_table",
    "kind",
    "field",
    "mode",
    "sequence",
    "message",
    "pattern_class",
    "pattern",
    "min_length",
    "max_length",
    "formula",
    "source",
    "source_b",
    "source_table",  # sum_rows / count_rows
    "factor",
    "offset",
    "decimals",
    "operator",
    "value",
    "bypass_roles",
    "conditions",
    "states",
    "locked_fields",
    "action",
    "scope_fields",
    # count_per_day: the field counted per, the day field, the cap
    "scope_field",
    "day_field",
    "cap",
    # threshold: judged only when new or changed; the limit and one role that may
    # pass it read from a settings record
    "judge_on_change",
    "value_from_type",
    "value_from_name",
    "value_field",
    "roles_field",
}


def _save_rules(v: _V):
    for i, r in enumerate(v.list_of("save_rules")):
        w, name = f"save_rules[{i}]", r.get("rule_name")
        _roles(v, w, name, r.get("bypass_roles"))
        v.no_script(
            f"{w}.message", name, r.get("message")
        )  # the product shows it as the refusal, unescaped
        if r.get("kind") == "required_when":
            _required_when(v, w, name, r)
        elif r.get("kind") == "derived":
            _derived_reach(v, w, name, r)


def _required_when(v: _V, w: str, name, r: dict):
    """S: the install's save refuses a required-when rule with no condition, or with too many."""
    c = r.get("conditions")
    if not isinstance(c, list) or not 1 <= len(c) <= CONDITIONS_MAX:
        v.refuse(w, name, f"Give 1 to {CONDITIONS_MAX} conditions.")


def _derived_reach(v: _V, w: str, name, r: dict):
    """A: the save's own words for a derived value written where it could reach money, in the save's
    order, decided from the manifest alone (``save_rules._validate_derived``). ⚠ Bound, stated: where
    the save refuses first for a reason only the site shows (a money record that is not a till sale,
    a ``custom_…`` field an app made, a field the site lacks, a field another installed package
    made) this passes, and the install refuses as before; where it refuses first in other words (a
    shop field named without ``custom_``, a total into a standard field whose name holds a totals
    word, ``sum_rows`` into a whole-number field; a derived value into a field named with a totals word)
    Check's words differ and both refuse. Check never
    refuses what the save accepts."""
    dt, field, formula = r.get("record_type"), r.get("field"), r.get("formula")
    if not (isinstance(dt, str) and isinstance(field, str)) or formula not in FORMULAS:
        return
    if formula in ROW_FORMULAS and r.get("child_table"):
        return
    made = {
        c.get("fieldname"): c.get("fieldtype")
        for c in v.m.get("custom_fields") or []
        if isinstance(c, dict)
    }
    own = field in made or field.startswith(v.fprefix)
    shops = own or field.startswith("custom_")
    if dt in v.own:
        # a package's own record type: its fields are not Custom Fields, so a total or days between
        # never writes one (the save reads them as not the shop's)
        if formula in SHOP_ONLY_FORMULAS and field not in made:
            v.refuse(w, name, _shop_only_words(formula, dt))
        return
    if not shops and (dt in TILL_SALE or formula in SHOP_ONLY_FORMULAS):
        return v.refuse(w, name, _shop_only_words(formula, dt))
    if any(word in field.lower() for word in TOTALS_WORDS) and (
        not own or made.get(field) in DERIVED_TARGETS
    ):
        v.refuse(
            w,
            name,
            f"A derived value cannot write {field}: a money field, or one a total is computed from.",
        )


def _shop_only_words(formula: str, dt: str) -> str:
    if formula in ROW_FORMULAS:
        return "A total of rows can only write a field the shop added."
    if formula in SHOP_ONLY_FORMULAS:
        return "Days between can only write a field the shop added."
    return f"On {dt}, a derived value can only write a field the shop added."


FISCAL_DT = "POS Invoice"
OUTSIDE_SERVICE = "Outside service"  # ivendnext_mpos fiscal_app_reader.OUTSIDE_SERVICE
# signature_field joins the result keys, optional like qr_field
RESULT_KEYS = ("status_field", "ref_field", "qr_field", "signature_field")
OPTIONAL_RESULT_KEYS = ("qr_field", "signature_field")
# the QR and seal fields hold text (fiscal_app_reader.MARK_TEXT_TYPES,
# less Code: FIELD_TYPES lets no manifest make a Code field)
MARK_TEXT_TYPES = ("Data", "Small Text", "Text", "Long Text")


def _result_fields(m) -> set:
    return {
        (FISCAL_DT, r.get(k))
        for r in m.get("fiscal_readers") or []
        if isinstance(r, dict)
        for k in RESULT_KEYS
        if r.get(k)
    }


def _fiscal_readers(v: _V):
    own = {
        c.get("fieldname"): c
        for c in v.m.get("custom_fields") or []
        if isinstance(c, dict) and c.get("dt") == FISCAL_DT
    }
    for i, r in enumerate(v.list_of("fiscal_readers")):
        w, role = f"fiscal_readers[{i}]", r.get("writer_role")
        level = r.get("writer_level")
        if not isinstance(level, int) or isinstance(level, bool) or not 1 <= level <= 9:
            v.refuse(
                w,
                role,
                "writer_level is the result fields' own permission level, 1 to 9 (at level 0 anyone who "
                "may edit a sale writes them)",
            )
            level = None
        for k in RESULT_KEYS:
            fn = r.get(k)
            if fn is None and k in OPTIONAL_RESULT_KEYS:
                continue
            if fn not in own:
                v.refuse(
                    w,
                    role,
                    f"{k} names the manifest's own field on {FISCAL_DT} (custom_fields): the installer "
                    "makes the result fields before the reader",
                )
            elif level is not None and own[fn].get("permlevel") != level:
                v.refuse(w, role, f"{k} '{fn}' must sit at writer_level {level} (its permlevel)")
            elif k in OPTIONAL_RESULT_KEYS and own[fn].get("fieldtype") not in MARK_TEXT_TYPES:
                v.refuse(
                    w,
                    role,
                    f"{k} '{fn}' is a field of type {own[fn].get('fieldtype')}: the receipt prints the QR and "
                    f"the seal from text, so the field is one of {', '.join(MARK_TEXT_TYPES)}",
                )


# ── the register books ───────────────────────────────────────────────────────
# A book is data the register door reads (ivendnext_mpos business_logic/register_book.py, which imports the
# column vocabulary below, so the checker and the door read one list). The door checks every name a book reads
# against the site when the book is saved; its refusal comes back word for word. Here: the shape.
REGISTER_LINE_COLUMNS = (
    "number",
    "book",
    "register_store",
    "warehouse",
    "item",
    "item_name",
    "item_class",
    "batch_no",
    "expiry_date",
    "direction",
    "kind",
    "qty",
    "uom",
    "balance",
    "movement_date",
    "movement_time",
    "period",
    "entered_at",
    "entry_date",
    "voucher_type",
    "voucher_no",
    "counterparty",
    "counterparty_address",
    "reference_no",
    "authority_no",
    "authority_issuer",
    "authority_issuer_licence",
    "authority_date",
    "dispenser",
    "dispenser_name",
    "dispenser_licence",
    "booked_late",
    "incomplete",
    "below_zero",
    "correction_of",
    "correction_of_number",
    "correction_note",
    "signed_by",
    "signed_by_name",
    "remarks",
)
REGISTER_DETAILS = tuple(f"detail_{i}" for i in range(1, 7))
REGISTER_COLUMNS = REGISTER_LINE_COLUMNS + REGISTER_DETAILS
# a date or time column routes only on "is set" / "is not set": the condition form compares a date as text
# for = and != and as the number 0 for > … <=, so any other comparison never or always holds
REGISTER_DATE_COLUMNS = (
    "expiry_date",
    "movement_date",
    "movement_time",
    "entered_at",
    "entry_date",
    "authority_date",
)
REGISTER_OPERATORS = ("=", "!=", ">", ">=", "<", "<=", "is set", "is not set")
REGISTER_CONDITIONS_MAX = 3
REGISTER_PERIOD_MONTHS = (1, 2, 3, 4, 6, 12)
# what a book is kept on: its printed pages · this system · the authority's own numbered
# book · the authority's own system, the shop's lines then a working register
REGISTER_MEDIA = ("printed_book", "system_of_record", "official_book", "regulator_system")
# what a print may show beside the line's own columns, worked out when it prints (never routed on,
# never required): the balance before a line
REGISTER_PRINT_COLUMNS = ("balance_before",)


def _translations(v: _V):
    for i, t in enumerate(v.list_of("translations")):
        words = t.get("words")
        for source, text in words.items() if isinstance(words, dict) else ():
            v.no_script(f"translations[{i}]", t.get("language"), source)
            v.no_script(f"translations[{i}]", t.get("language"), text)


def _flow_warnings(m: dict) -> list[dict]:
    """flowskind: a flow that installs and then does not do what its partner meant."""
    out = []
    flows = m.get("automation_flows")
    for i, f in enumerate(
        x for x in (flows if isinstance(flows, list) else []) if isinstance(x, dict)
    ):
        saves_trigger = any(
            isinstance(s, dict) and s.get("action_type") in FLOW_WRITES and not s.get("target")
            for s in f.get("actions") or []
        )
        if saves_trigger and f.get("trigger_type") == "Doc Updated":
            out.append(
                {
                    "what": "flow_starts_itself",
                    "where": f"automation_flows[{i}]",
                    "text": "this flow starts on Doc Updated and its step saves the same record, "
                    "so it starts itself again: three runs for one change (the site stops it "
                    "there and logs an error). Give it a filter its own step makes false, or "
                    "start it on Field Value Changed",
                }
            )
        if saves_trigger and f.get("trigger_type") in ("Doc Submitted", "Doc Cancelled"):
            out.append(
                {
                    "what": "flow_writes_a_submitted_record",
                    "where": f"automation_flows[{i}]",
                    "text": "this flow's step saves the record after it is submitted or "
                    "cancelled: a cancelled record cannot be saved, and a submitted one only "
                    "where the field is allow_on_submit and the app's own role has the submit "
                    "right (role_rights; the install gives it write, never submit)",
                }
            )
    return out


def warnings(m) -> list[dict]:
    """What installs but needs the shop before it works, each ``{what, where, text}``. The product refuses a fiscal
    reader at ENABLE, not at insert (its writer rule runs only on an enabled reader), so the kit names it here.
    """
    out = []
    if not isinstance(m, dict):
        return out
    out += [
        {"what": "unknown_kind", "where": k, "text": f"'{k}' is not a kind this product installs"}
        for k in m
        if k not in KINDS and k not in TOP_KEYS and k not in REFUSED_KINDS
    ]
    out += _flow_warnings(m)
    # print formats warn with or without fiscal readers
    pf = _print_format_warnings(m)
    if not isinstance(m.get("fiscal_readers"), list):
        return out + pf
    own = {
        c.get("fieldname"): c
        for c in m.get("custom_fields") or []
        if isinstance(c, dict) and c.get("dt") == FISCAL_DT
    }
    for i, r in enumerate(x for x in m["fiscal_readers"] if isinstance(x, dict)):
        w = f"fiscal_readers[{i}]"

        def warn(what, text):
            out.append({"what": what, "where": w, "text": text})

        level = r.get("writer_level")
        if level == 1:
            warn(
                "level_one",
                "Accounts Manager writes POS Invoice at level 1 on our test shop (the fiscal reader "
                "extension point reads that from iVendNext's own permission rows), so the shop could "
                "not switch this reader on there: use a level no other role writes",
            )
        for k in RESULT_KEYS:
            f = own.get(r.get(k))
            if not f:
                continue
            if not f.get("no_copy"):
                warn(
                    "no_copy",
                    f"{f['fieldname']} is not No Copy: the product refuses to switch the reader on (a copied "
                    "sale would carry another sale's result)",
                )
            if not f.get("allow_on_submit"):
                warn(
                    "allow_on_submit",
                    f"{f['fieldname']} is not allow-on-submit: the service cannot write it once the "
                    "sale is submitted, so no receipt is ever cleared",
                )
        if not r.get("writer_users"):
            warn(
                "no_writer_user",
                "no integration user: the shop gives the writer role to its service's user and lists "
                "that user in the reader's writer users",
            )
        warn(
            "level_zero",
            f"the writer role gets read and write at level {level} on POS Invoice only, and the "
            "integration users no API key: the service can reach nothing until the shop grants the role "
            "read, write and submit at level 0 (with them it can change any level-0 field a submitted "
            "sale still allows and submit a draft sale) and generates each user's API key",
        )
    return out + pf


def validate(m) -> list[dict]:
    """Every refusal, each ``{where, name, reason}``. An empty list means the manifest may be installed."""
    if not isinstance(m, dict):
        return [{"where": "", "name": None, "reason": "a manifest is a JSON object"}]
    v = _V(m)
    if not isinstance(m.get("prefix"), str) or not _PREFIX_RE.match(m["prefix"]):
        v.refuse(
            "prefix",
            m.get("prefix"),
            "the prefix is one to three upper-case words, e.g. 'PP BLN' (the app's own fields start with it)",
        )
    elif m["prefix"].split()[0] in RESERVED_PREFIX_WORDS:
        v.refuse(
            "prefix",
            m["prefix"],
            f"a prefix cannot start with {m['prefix'].split()[0]}: the system reads fields whose "
            "names start that way",
        )
    if (
        not isinstance(m.get("app"), str)
        or not _APP_RE.match(m["app"])
        or (v.prefix and m["app"] != app_for(v.prefix))
    ):
        v.refuse(
            "app",
            m.get("app"),
            "the app name is the prefix in lower case with underscores, e.g. 'pp_bln'",
        )
    if not isinstance(m.get("version"), str) or not _VERSION_RE.match(m["version"]):
        v.refuse(
            "version",
            m.get("version") if isinstance(m.get("version"), str) else None,
            VERSION_REASON,
        )
    for k in m:
        if k in REFUSED_KINDS:
            v.refuse(k, None, REFUSED_KINDS[k])
    if "allowed_urls" in m and (
        not isinstance(m["allowed_urls"], list)
        or any(not isinstance(u, str) or not _URL_RE.match(u) for u in m["allowed_urls"])
    ):
        v.refuse(
            "allowed_urls",
            None,
            "allowed_urls is a list of plain http(s) addresses: the consent shows the shop each one",
        )
    _keyed(v)
    v.list_of("needs")
    for check in (
        _doctypes,
        _custom_fields,
        _property_setters,
        _print_formats,
        _notifications,
        _workspaces,
        _sale_attributes,
        _webhooks,
        _reports,
        _number_cards,
        _dashboard_charts,
        _workflows,
        _naming_rules,
        _remote_keys,
        _extension_subscriptions,
        _desk_actions,
        _save_rules,
        _fiscal_readers,
        _translations,
        _app_user_rights,
        _planning_screens,
        _role_rights,
        _records,
        _automation_flows,
    ):
        check(v)
    return v.out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: validate.py <manifest.json>")
    manifest = json.load(open(sys.argv[1]))
    refusals = validate(manifest)
    for wn in [] if refusals else warnings(manifest):
        print(f"WARNING {wn['where']}: {wn['text']}")
    for r in refusals:
        print(f"REFUSED {r['where']}{' (' + r['name'] + ')' if r['name'] else ''}: {r['reason']}")
    print("VALID" if not refusals else f"{len(refusals)} refusal(s)")
    sys.exit(1 if refusals else 0)
