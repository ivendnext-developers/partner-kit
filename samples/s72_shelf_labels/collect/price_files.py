#!/usr/bin/env python3
"""Collect a store's price files from iVendNext into a folder, for its scales or its electronic shelf labels.

Python 3.9 or later, nothing to install. Put it beside its settings file, price_files.json (price_files.example.json shows
one), and let the computer run it every hour:

    py price_files.py           # Windows (Task Scheduler)
    python3 price_files.py      # Linux, macOS (cron)

Each file it collects is written as <store>-<kind>.csv, whole, in one step: a scale system never reads half a file. It ends
with an error, and says why, when a file cannot be collected, holds no rows (the file in the folder is left as it is, so a
scale is never emptied) or has not been made anew for 26 hours. Let your scheduler tell somebody about an error.
"""
import csv
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STALE_S = 26 * 3600
LEFT = " The file in the folder is left as it is. Open the store's Price file in iVendNext Desk and read Left out."


def rows(conf, fields, filters):
    query = urllib.parse.urlencode({"fields": json.dumps(fields), "filters": json.dumps(filters), "limit_page_length": 0})
    ask = urllib.request.Request(f"{conf['site'].rstrip('/')}/api/resource/{urllib.parse.quote(conf['record'])}?{query}",
                                 headers={"Authorization": f"token {conf['api_key']}:{conf['api_secret']}"})
    with urllib.request.urlopen(ask, timeout=120) as answer:
        return json.loads(answer.read())["data"]


def why_not(e):
    code = getattr(e, "code", None)
    if code in (401, 403):
        return "iVendNext refused the key. Check api_key and api_secret, and that their user has the role Price file reader."
    if code == 404:
        return "iVendNext has no such record. Check site and record in the settings file."
    return f"iVendNext did not answer: {e}"


def replace(path, text):
    with open(path + ".part", "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(path + ".part", path)                     # in one step, over the old file too


def collect(conf, want, found, seen, now):
    """Collect one file; what is wrong with it, or ""."""
    if not found:
        return ("there is no such price file. Check the store's name, the kind (Scales or Shelf labels), and that the file is ticked on "
                "the store's warehouse.")
    if found["left_out"]:
        print(f"{want['store']}, {want['kind']}: left out\n  " + found["left_out"].replace("\n", "\n  "))
    if not int(found["item_rows"] or 0):
        return "the price file holds no rows." + LEFT
    if found["made_at"] != seen.get("made_at"):
        fresh = rows(conf, ["made_at", "item_rows", "price_file"], [["name", "=", found["name"]]])[0]
        count = len(list(csv.reader(io.StringIO(fresh["price_file"] or "", newline="")))) - 1
        if count < 1 or count != int(fresh["item_rows"]):
            return "the price file did not arrive whole." + LEFT
        name = re.sub(r'[<>:"/\\|?*]', "_", f"{want['store']}-{want['kind']}.csv")
        replace(os.path.join(conf["folder"], name), fresh["price_file"])
        seen.update(made_at=fresh["made_at"], moved=now)
    return ""


def main(settings=os.path.join(HERE, "price_files.json"), now=None):
    for out in (sys.stdout, sys.stderr):                 # a log on Windows cannot hold every name: never lose a file to it
        if hasattr(out, "reconfigure"):
            out.reconfigure(errors="backslashreplace")
    now = now or time.time()
    try:
        with open(settings, encoding="utf-8-sig") as f:
            conf = json.load(f)
    except (OSError, ValueError) as e:
        print(f"The settings file cannot be read: {e}. Write folders with /, as in C:/scales.", file=sys.stderr)
        return 1
    kept, wrong, seen = settings + ".seen", 0, {}        # when this computer last saw each file made anew, by its own clock
    if os.path.exists(kept):
        with open(kept, encoding="utf-8") as f:
            seen = json.load(f)
    try:
        there = {(r["store"], r["kind"]): r for r in rows(conf, ["name", "store", "kind", "made_at", "item_rows", "left_out"], [])}
    except (OSError, ValueError, KeyError) as e:         # OSError holds an answer of 401, 403 or 404 too
        there = None
        print(why_not(e), file=sys.stderr)
    for want in conf["files"]:
        mine = seen.setdefault(f"{want['store']}|{want['kind']}", {"moved": now})
        try:
            why = "not collected." if there is None else collect(conf, want, there.get((want["store"], want["kind"])), mine, now)
        except (OSError, ValueError, KeyError, IndexError) as e:
            why = f"not collected: {e}"
        if now - mine["moved"] > STALE_S:                # each file by itself: a fresh one never hides one that stopped
            why = (f"{why} It has not been made anew for {int((now - mine['moved']) // 3600)} hours. Open the store's Price file in "
                   "iVendNext Desk: Made at and Left out say more.").strip()
        if why:
            wrong += 1
            print(f"{want['store']}, {want['kind']}: {why}", file=sys.stderr)
    replace(kept, json.dumps(seen, indent=1))
    return 1 if wrong or there is None else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
