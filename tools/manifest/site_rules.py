"""What the shop's INSTALL stops on that its checker (``validate.py``, a byte-equal copy of the shop's own) passes.

The install screen runs ``validate.py`` first; then the installer saves each record, and iVendNext's own save rules stop the
install, which takes back what it had made. The stops below are worth knowing before you send the app, so ``ivn check`` says
them first, in the words the install would use:

1. **A feed registration's description holds at most 140 characters.** The shop's Registered Application keeps its description
   in a field of 140 characters: *"'Application Description' ... will get truncated, as max characters allowed is 140"*.
2. **A record type's name holds at most 61 characters.** iVendNext keeps a table for each: *"Doctype name is limited to 61
   characters"*. A long app name with a sample's long names can reach it.
3. **A field of your record type is never both hidden and required with no default.** Nobody could fill it in Desk:
   *"Field ⟨label⟩ in row ⟨n⟩ cannot be hidden and mandatory without default"* (POS build 2.1.0.798, APPF run 27). Show it read
   only instead, or give it a default.
4. **A notification's subject holds at most 140 characters,** as written (a Jinja branch counts in full): *"'Subject' (...)
   will get truncated, as max characters allowed is 140"* (APPFV item 9, 15 Dec).
5. **A list mark never goes on a record type with a workflow** (or one that is submitted): the workflow already shows each
   row's state. *"A submitted record's label says what can be done with it; a mark goes on a record type without one."*
   (the POS app's ``list_mark.py`` ``validate_mark``; APPF item 10, 16 Dec).
6. **A record type takes at most five list marks:** *"⟨record type⟩ already has 5 marks."* (the POS app's ``list_mark.py``
   ``MARKS_MAX``, release 26.12.0; APPF item 16c, 19 Dec: a sixth mark stops an install and an update).
7. **A field that links to any record type names the field that says which one.** The ``options`` of a *Dynamic Link* name
   another field of the same record type: a Link to *DocType*, or a Select. *"Options 'Dynamic Link' type of field must point
   to another Link Field with options as 'DocType'"* (iVendFramework's own check when a record type is saved, the same on
   versions 15 and 16; met at an install on 30 Oct and 16 Dec).

    python3 tools/manifest/site_rules.py samples/s33_click_and_collect/manifest.json    # exit 0 = none; 1 = refused

Copied from no file: each was run against the installer on our test bench at POS build 2.1.0.679, and each stopped the install in
those words. A defect here is a defect there: report it with the Kit defect form (feedback/README.md). ``tools/check/check.py`` and
``tools/selfcheck/selfcheck.py`` run it after ``validate.py``. Retire a rule when the shop's install no longer stops on it, or
when ``validate.py`` refuses it itself: at POS build 2.1.0.798 two left this list because the shop's checker refuses them in
the install's words: a till service's label of 1 to 40 characters, and a call in a notification's condition, subject or message.
"""

from __future__ import annotations

import json
import sys

DESCRIPTION_MAX = 140    # Registered Application's description field
NAME_MAX = 61            # a record type's name
SUBJECT_MAX = 140        # Notification's subject field
MARKS_MAX = 5            # list marks on one record type


def _rows(m, kind):
    rows = m.get(kind)
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def refusals(m: dict) -> list[dict]:
    """The install's stops ``validate.validate`` does not make: ``[{"where", "name", "reason"}]``."""
    if not isinstance(m, dict):
        return []
    out = []
    for i, d in enumerate(_rows(m, "doctypes")):
        name = d.get("name")
        if isinstance(name, str) and len(name) > NAME_MAX:
            out.append({"where": f"doctypes[{i}]", "name": name,
                        "reason": f"Doctype name is limited to {NAME_MAX} characters ({len(name)}): use a shorter app name"})
        for j, f in enumerate(_rows(d, "fields")):
            if f.get("hidden") and f.get("reqd") and f.get("default") in (None, ""):
                out.append({"where": f"doctypes[{i}].fields[{j}]", "name": f.get("fieldname"),
                            "reason": f"Field {f.get('label') or f.get('fieldname')} in row {j + 1} cannot be hidden and "
                                      "mandatory without default: show it read only, or give it a default"})
            if f.get("fieldtype") == "Dynamic Link":
                to = next((x for x in _rows(d, "fields") if x.get("fieldname") == f.get("options")), {})
                if to.get("fieldtype") != "Select" and (to.get("fieldtype"), to.get("options")) != ("Link", "DocType"):
                    out.append({"where": f"doctypes[{i}].fields[{j}]", "name": f.get("fieldname"),
                                "reason": "Options 'Dynamic Link' type of field must point to another Link Field with options as "
                                          "'DocType': its options name a field of this record type, a Link to DocType or a Select"})
    for i, r in enumerate(_rows(m, "registered_applications")):
        d = r.get("description")
        if isinstance(d, str) and len(d) > DESCRIPTION_MAX:
            out.append({"where": f"registered_applications[{i}]", "name": r.get("name"),
                        "reason": f"the description is {len(d)} characters; the shop keeps at most {DESCRIPTION_MAX} "
                                  "(CharacterLengthExceededError at install)"})
    for i, n in enumerate(_rows(m, "notifications")):
        sub = n.get("subject")
        if isinstance(sub, str) and len(sub) > SUBJECT_MAX:
            out.append({"where": f"notifications[{i}]", "name": n.get("name"),
                        "reason": f"the subject is {len(sub)} characters as written; the shop keeps at most {SUBJECT_MAX} "
                                  "(it will get truncated, and the install stops): shorten it, a Jinja branch counted in full"})
    flowed = {w.get("document_type") for w in _rows(m, "workflows") if w.get("is_active", 1) not in (0, "0", False)}
    for i, mk in enumerate(_rows(m, "list_marks")):
        if mk.get("record_type") in flowed:
            out.append({"where": f"list_marks[{i}]", "name": mk.get("label"),
                        "reason": "A submitted record's label says what can be done with it; a mark goes on a record type "
                                  "without one: this record type has a workflow, which shows each row's state already"})
    seen: dict = {}
    for i, mk in enumerate(_rows(m, "list_marks")):
        seen[mk.get("record_type")] = seen.get(mk.get("record_type"), 0) + 1
        if seen[mk.get("record_type")] == MARKS_MAX + 1:
            out.append({"where": f"list_marks[{i}]", "name": mk.get("label"),
                        "reason": f"{mk.get('record_type')} already has {MARKS_MAX} marks: a record type takes at most "
                                  f"{MARKS_MAX}, so leave one state without a mark"})
    return out


if __name__ == "__main__":
    bad = refusals(json.load(open(sys.argv[1])))
    for r in bad:
        print(f"REFUSED {r['where']} ({r['name']}): {r['reason']}")
    sys.exit(1 if bad else 0)
