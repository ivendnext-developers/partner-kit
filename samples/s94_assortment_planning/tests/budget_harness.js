// S94's page *Open to buy* under node: deliver_harness.js's stand-in for a browser. What opts.do says is done one after the other, and what a buyer would see is printed as JSON.
//   node budget_harness.js < '{"answers": {...}, "do": [["type", "Budget of Shoes, February 2027", "5,000"], …]}'
"use strict";
const fs = require("fs"), path = require("path"), opts = JSON.parse(fs.readFileSync(0, "utf8"));
const els = {}, sent = [], page = {}, at_once = { now: 0, most: 0 };
const all = (e, test, out = []) => { (e.children || []).forEach((c) => { if (test(c)) out.push(c); all(c, test, out); }); return out; };
function El(tag, id) {
  return { tag, id, hidden: false, children: [], className: "", dir: "", type: "", value: "", disabled: false, attrs: {}, style: {}, handlers: {}, _text: "", scrollTop: 0, scrollLeft: 0,
    get textContent() { const inner = this.children.map((c) => c.textContent || "").join(this.tag === "tr" ? "|" : " "); return this._text && inner ? this._text + " " + inner : this._text + inner; }, set textContent(v) { const at = document.activeElement; if (at && all(this, (e) => e === at).length) { document.activeElement = null; (at.handlers.blur || []).forEach((f) => f.call(at, { target: at })); }      /* as Chrome does with a box taken off the page */ this._text = String(v); this.children = []; },
    appendChild(c) { this.children.push(c); c.parentNode = this; return c; }, addEventListener(k, f) { (this.handlers[k] = this.handlers[k] || []).push(f); }, setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k] == null ? null : this.attrs[k]; },
    focus() { document.activeElement = this; }, select() { this.selected = true; }, blur() { document.activeElement = null; } };
}
const every = (test) => Object.values(els).flatMap((e) => all(e, test));
global.document = { activeElement: null, getElementById: (id) => els[id] || (els[id] = El("div", id)), body: Object.assign(El("body"), { removeChild(c) { this.children = this.children.filter((x) => x !== c); } }), execCommand: () => { const box = document.body.children.slice(-1)[0]; page.clip = box && box.value; return true; }, createElement: (t) => El(t), createTextNode: (t) => { const e = El("#text"); e._text = t; return e; }, querySelectorAll: (q) => (q === "input" ? every((e) => e.tag === "input") : []) };
global.window = { getSelection: () => ({ containsNode: (tr) => (opts.selected || []).includes(tr.rngName) }), location: { hash: "#ctx=a.b", search: "", pathname: "/rng/otb/" }, history: {}, localStorage: { getItem: (k) => (k === "rng:season" ? opts.season || null : opts.kept || null), setItem(k, v) { (page.stored = page.stored || []).push([k, v]); } } };
global.ivnKit = { toast(w) { page.toast = w; }, openDialog: (d) => { d.open = true; }, applyTheme() {}, applyDir() {} };
const answers = opts.answers || {};
global.fetch = (url, req) => { const verb = url.replace("/rng/api/", ""); sent.push([verb, JSON.parse(req.body)]); let a = answers[verb]; if (Array.isArray(a)) a = a.length > 1 ? a.shift() : a[0]; at_once.now += 1; at_once.most = Math.max(at_once.most, at_once.now); return new Promise((r) => setTimeout(() => { at_once.now -= 1; r({ json: () => Promise.resolve(a || { state: "slow", why: "nothing" }) }); }, (a && a.wait) || 0)); };
const $ = document.getElementById; ["views", "pickers", "company-f", "season-card", "month-card", "older", "make-card", "sheet-card", "since", "make-older", "week-card", "weeks-card", "week-since", "week-back"].forEach((x) => { $(x).hidden = true; });
["copy.js", "week.js", "budget.js"].forEach((f) => { (0, eval)(fs.readFileSync(path.join(__dirname, "..", "service", f), "utf8")); });
const fire = (e, k, more) => (e.handlers[k] || []).forEach((f) => f.call(e, { target: e, preventDefault() { page.prevented = (page.prevented || 0) + 1; }, ...more })), rest = () => new Promise((r) => setTimeout(r, opts.rest || 30));
const box = (label) => every((e) => e.tag === "input" && e.attrs["aria-label"] === label)[0], press = (label) => every((e) => e.tag === "button" && (e.attrs["aria-label"] === label || e.textContent === label))[0];
(async () => {
  await rest();
  for (const [what, a, b] of opts.do || []) {
    if (what === "choose") { $(a).value = b; fire($(a), "change"); }
    if (what === "find") { $("q").value = a; fire($("q"), "input"); }
    if (what === "press") fire(press(a), "click");
    if (what === "click") fire($(a), "click");
    if (what === "fill") { $("percent").value = a; $("weeks").value = b; fire($("fill"), "click"); }
    if (what === "typed_then") { const i = box(a); i.focus(); i.value = b[0]; fire(i, "change"); fire(b[1] === "Copy the season" ? $("season-copy") : press(b[1]), "click"); }      // typed, and the button at once
    if (what === "again") fire($("again"), "click");
    if (what === "type") { const i = box(a); i.focus(); i.value = b; fire(i, "change"); fire(i, "blur"); }
    if (what === "quick") for (const [l, v] of a) { const i = box(l); i.focus(); i.value = v; fire(i, "change"); }      // typed one after the other, faster than an answer
    if (what === "half") { const i = box(a[0]); i.value = a[1]; fire(i, "change"); const j = box(b[0]); j.focus(); j.value = b[1]; }      // one saved, the next half typed
    if (what === "during") { fire($("again"), "click"); const i = box(a); i.focus(); i.value = b; await rest(); }      // half typed while the page is reading
    if (what === "switch") { for (const [l, v] of a) { const i = box(l); i.focus(); i.value = v; fire(i, "change"); } $("company").value = b; fire($("company"), "change"); }      // and on to the other company at once
    if (what === "key") { const i = box(a); i.focus(); fire(i, "keydown", { key: b }); }
    if (what === "focused") { const i = box(a); i.selected = false; fire(i, "focus"); const was = page.prevented || 0; fire(i, "mouseup"); page.focused = [i.selected, (page.prevented || 0) - was]; }
    if (what === "copy") { page.copied = {}; fire($("week-card"), "copy", { clipboardData: { setData: (k, v) => { page.copied[k] = v; } } }); }
    if (what === "paste") fire(box(a), "paste", { clipboardData: { getData: () => b } });
    await rest();
  }
  const rows = (id) => $(id).children.map((r) => r.children.map((c) => { const i = all(c, (e) => e.tag === "input")[0]; return i ? [i.value, ...c.children.slice(1).map((x) => x.textContent)] : c.textContent; }));
  const at = document.activeElement, line = (id) => $(id).children.map((c) => c.textContent);
  Object.assign(page, { sent, boxes: [$("percent").value, $("weeks").value], asked: $("d-take").open ? $("t-words").textContent : "", together: at_once.most, note: $("note").hidden ? "" : $("note").textContent, bad: $("note").className.includes("banner"), read: $("read").textContent, how: $("how-to").textContent, company: $("company-f").hidden ? null : $("company").value, from: $("from").value,
    heads: line("season-heads"), season: rows("season"), total: line("season-total"), older: $("older").hidden ? "" : $("older").textContent, over: every((e) => /rng-otb-over/.test(e.className)).length, month: [$("month-h").textContent, line("month-heads"), rows("month"), $("month-total").hidden ? null : line("month-total")],
    lines: [$("l-title").textContent, $("l-note").textContent, line("l-heads"), rows("l-lines")], at: at && at.attrs ? [at.attrs["aria-label"], at.value] : null, shown: !$("season-card").hidden, views: !$("views").hidden, name: $("page-h").textContent,
    making: $("make-card").hidden ? null : { heads: line("make-heads"), rows: rows("make"), total: line("make-total"), since: $("since").hidden ? "" : $("since").textContent, bar: !$("make-bar").hidden, how: $("make-how").textContent, older: $("make-older").hidden ? "" : $("make-older").textContent, scope: line("scope") }, week: $("week-card").hidden ? null : { title: $("week-h").textContent, how: $("week-how").textContent, heads: line("week-heads"), rows: rows("week-rows"), total: line("week-total"), since: $("week-since").hidden ? "" : $("week-since").textContent, span: $("week-span").value, back: !$("week-back").hidden },
    weeks: $("weeks-card").hidden ? null : { title: $("weeks-h").textContent, said: line("weeks-said"), heads: line("weeks-heads"), rows: rows("weeks-rows"), season: [$("season-from").value, $("season-to").value] }, sheet: $("sheet-card").hidden ? null : [$("sheet-h").textContent, line("sheet-heads"), rows("sheet")] });
  process.stdout.write(JSON.stringify(page));
})();
