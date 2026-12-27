// S94's page *Send to stores* under node: the browser's stand-in is page_harness.js's, cut to what this page uses. What opts.do says is done one after the other,
// and what the allocator would see is printed as JSON.      node deliver_harness.js '{"answers": {...}, "do": [["pick", "PR-1"], …]}'
"use strict";
const fs = require("fs"), path = require("path"), opts = JSON.parse(fs.readFileSync(0, "utf8"));
const els = {}, sent = [], page = {};
const all = (e, test, out = []) => { (e.children || []).forEach((c) => { if (test(c)) out.push(c); all(c, test, out); }); return out; };
function El(tag, id) {
  return { style: {}, tag, id, hidden: false, children: [], className: "", dir: "", type: "", value: "", disabled: false, checked: false, title: "", attrs: {}, handlers: {}, _text: "", scrollTop: 0,
    get textContent() { return this._text + this.children.map((c) => c.textContent || "").join(this.tag === "tr" ? "|" : ""); }, set textContent(v) { const at = document.activeElement; if (at && all(this, (e) => e === at).length) document.activeElement = null; this._text = String(v); this.children = []; }      /* a box taken off the page loses the cursor */,
    get firstChild() { return this.children[0]; }, get lastChild() { return this.children[this.children.length - 1]; }, get nextSibling() { const s = this.parentNode.children; return s[s.indexOf(this) + 1]; },
    appendChild(c) { this.children.push(c); c.parentNode = this; return c; }, addEventListener(k, f) { (this.handlers[k] = this.handlers[k] || []).push(f); },
    querySelector() { return all(this, (e) => e.tag === "input" && !e.disabled)[0] || null; }, setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k] == null ? null : this.attrs[k]; },
    focus() { document.activeElement = this; }, select() {}, blur() { document.activeElement = null; } };
}
const every = (test) => Object.values(els).flatMap((e) => all(e, test));
global.document = { body: { appendChild(c) { this.last = c; }, removeChild() {} }, execCommand() { global.clip = this.body.last.value; global.copies = (global.copies || 0) + 1; return true; }, activeElement: null, getElementById: (id) => els[id] || (els[id] = El("div", id)), createElement: (t) => El(t), querySelectorAll: (q) => (q === "input" ? every((e) => e.tag === "input") : []) };
global.window = { location: { hash: "#ctx=a.b", search: "", pathname: "/rng/deliver/" }, history: {}, localStorage: { getItem: () => null, setItem() {} } };
global.ivnKit = { openDialog: (d) => { d.open = true; }, closeDialog() {}, toast(w) { page.toast = w; }, applyTheme() {}, applyDir() {} };
const answers = opts.answers || {}, at_once = { now: 0, most: 0 };
global.fetch = (url, req) => { const verb = url.replace("/rng/api/", ""); sent.push([verb, JSON.parse(req.body)]); let a = answers[verb]; if (Array.isArray(a)) a = a.length > 1 ? a.shift() : a[0]; const done = { json: () => Promise.resolve(a || { state: "slow", why: "nothing" }) }; at_once.now += 1; at_once.most = Math.max(at_once.most, at_once.now); return new Promise((r) => setTimeout(() => { at_once.now -= 1; r(done); }, (a && a.wait) || 0)); };
const $ = document.getElementById; ["new", "told", "items-card", "stores-card", "goods-box", "one", "who-card", "rest-f", "due", "goods-none"].forEach((x) => { $(x).hidden = true; });
["copy.js", "deliver.js"].forEach((f) => { (0, eval)(fs.readFileSync(path.join(__dirname, "..", "service", f), "utf8")); });
const fire = (e, k, v) => { if (v !== undefined) e.value = v; (e.handlers[k] || []).forEach((f) => f.call(e, { target: e, key: "Enter", preventDefault() {} })); }, rest = () => new Promise((r) => setTimeout(r, opts.rest || 40));
const byLabel = (label) => every((e) => e.tag === "input" && e.attrs["aria-label"] === label)[0];
(async () => {
  await rest();
  for (const [what, a, b] of opts.do || []) {
    if (what === "choose") fire($(a), "change", b);
    if (what === "click") fire($(a), "click");
    if (what === "row") fire(all($("items"), (e) => e.tag === "button" && e.textContent === a)[0], "click");
    if (what === "type") { const i = byLabel(a); i.focus(); fire(i, "change", b); }
    if (what === "quick") { for (const [l, v] of a) { const i = byLabel(l); i.focus(); fire(i, "change", v); } }      // typed one after the other, faster than an answer
    if (what === "half") { const i = byLabel(a[0]); i.focus(); fire(i, "change", a[1]); const j = byLabel(b[0]); j.focus(); j.value = b[1]; }      // one saved, the next half typed
    if (what === "typecopy") { const i = byLabel(a); i.focus(); fire(i, "change", b); fire($("who-copy"), "click"); }
    if (what === "typesend") { const i = byLabel(a); i.focus(); fire(i, "change", b); fire($("send"), "click"); }
    if (what === "press") fire(every((e) => e.tag === "button" && e.attrs["aria-label"] === a)[0], "click");
    if (what === "tick") { const i = byLabel(a); i.checked = b; fire(i, "change"); }
    if (what === "enter") { const i = byLabel(a); i.focus(); fire(i, "keydown"); }
    await rest();
  }
  const rows = (id) => $(id).children.map((r) => r.children.map((c) => { const i = all(c, (e) => e.tag === "input")[0]; return i ? (i.type === "checkbox" ? i.checked : i.value) : c.textContent; }));
  const at = document.activeElement;
  Object.assign(page, { who: $("who-card").hidden ? null : [$("who-said").children.map((c) => c.textContent), rows("who")], rest: $("rest-f").hidden ? null : [$("rest-l").textContent, $("rest").value], restSays: $("rest-h").textContent, due: $("due").hidden ? "" : $("due").textContent, receipts: $("receipt").children.map((c) => c.textContent), still: $("still").hidden ? [] : $("still").children.map((c) => c.textContent), clip: global.clip, copies: global.copies, none: $("goods-none").hidden ? "" : $("goods-none").textContent, one: all($("one"), (e) => e.tag === "input").map((i) => (i.type === "checkbox" ? i.checked : i.value)), half: all($("stores"), (e) => e.type === "checkbox").map((i) => !!i.indeterminate), items_foot: $("items-foot").textContent, sent, together: at_once.most, note: $("note").hidden ? "" : $("note").textContent, goods: rows("goods"), count: $("goods-count").textContent, make: !$("make").disabled, items: rows("items"), heads: $("store-heads").children.map((c) => c.textContent), stores: rows("stores"), foot: $("stores-foot").textContent, stays: $("stays").textContent, title: $("stores-h").textContent,
    told: $("told").textContent, said: [$("s-title").textContent, $("s-body").textContent], send: !$("send").hidden && !$("send").disabled, off: all($("stores"), (e) => e.tag === "input").every((e) => e.disabled), at: at && at.attrs ? [at.attrs["aria-label"], at.value] : null, which: $("which").children.map((g) => (g.children.length ? [g.label, g.children.map((o) => o.textContent)] : g.textContent)), fresh: !$("new").hidden });
  process.stdout.write(JSON.stringify(page));
})();
