// S94's page under node: a small stand-in for the browser, page.js loaded with its functions exposed, one case run and what the planner would see printed as
// JSON. Used by test_page_js.py; S80's harness is its model.      node page_harness.js '{"case": "tally", "grid": {...}}'
"use strict";
const fs = require("fs"), path = require("path"), opts = JSON.parse(fs.readFileSync(0, "utf8"));
const els = {}, sent = [], toasts = [];
function El(tag, id) {
  const classes = new Set();
  return { style: {}, tag, id, hidden: false, children: [], className: "", dir: "", type: "", value: "", disabled: false, checked: false, style: {}, attrs: {}, handlers: {}, _text: "", scrollTop: 0, clientHeight: 600,
    classList: { toggle(c, on) { on ? classes.add(c) : classes.delete(c); } },
    get textContent() { return this._text + this.children.map((c) => c.textContent || "").join(""); }, set textContent(v) { this._text = String(v); this.children = []; },
    get firstChild() { return this.children[0]; }, get lastChild() { return this.children[this.children.length - 1]; },
    appendChild(c) { this.children.push(c); c.parentNode = this; return c; }, removeChild(c) { this.children = this.children.filter((x) => x !== c); return c; }, blur() {}, select() {}, querySelectorAll(q) { return all(this, (e) => e.tag === q); }, addEventListener(k, f) { (this.handlers[k] = this.handlers[k] || []).push(f); },
    setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k] == null ? null : this.attrs[k]; }, focus() {}, click() { (this.handlers.click || []).forEach((f) => f({ target: this })); } };
}
const all = (e, test, out = []) => { (e.children || []).forEach((c) => { if (test(c)) out.push(c); all(c, test, out); }); return out; };
global.document = { body: { appendChild(c) { this.last = c; }, removeChild() {} }, execCommand() { global.clip = this.body.last.value; global.copies = (global.copies || 0) + 1; return true; }, getElementById: (id) => els[id] || (els[id] = El("div", id)), createElement: (t) => El(t), createTextNode: (s) => ({ textContent: s }), querySelectorAll: (q) => (q === "#m-clusters input" ? all(els["m-clusters"] || El("div"), (e) => e.tag === "input") : []) };
global.window = { location: { hash: "", search: "", pathname: "/rng/plan/" }, history: {}, addEventListener() {}, localStorage: { getItem: () => null, setItem() {} } };
global.ivnKit = { toast: (t) => toasts.push(t), openDialog: (d) => { d.open = true; }, closeDialog: (d) => { d.open = false; }, linkSearch() {}, applyTheme() {}, applyDir() {} };
const answers = Object.assign({ check: { state: "ok", ready: 1, look: [], budget: [], totals: "", first: "", starts_on: null, stops_on: null, reason: "", later: "" } }, opts.answers), at_once = { now: 0, most: 0 };
global.fetch = (url, req) => { const verb = url.replace("/rng/api/", ""), body = JSON.parse(req.body); sent.push([verb, body]); let a = answers[verb]; if (Array.isArray(a)) a = a.shift(); if (a && a.wait) { const w = a.wait; at_once.now += 1; return new Promise((r) => setTimeout(() => { at_once.now -= 1; r({ json: () => Promise.resolve(a && JSON.parse(JSON.stringify(a))) }); }, w)); } at_once.most = Math.max(at_once.most, at_once.now + 1); return a === "lost" ? Promise.reject(new Error("no answer")) : Promise.resolve({ json: () => Promise.resolve(a ? JSON.parse(JSON.stringify(a)) : { state: "slow", why: "nothing" }) }); };
(0, eval)(fs.readFileSync(path.join(__dirname, "..", "service", "copy.js"), "utf8"));
eval(fs.readFileSync(path.join(__dirname, "..", "service", "buy.js"), "utf8"));
let src = fs.readFileSync(path.join(__dirname, "..", "service", "page.js"), "utf8"); const tail = "  start();\n})();";
if (src.indexOf(tail) < 0) throw new Error("page.js's last lines moved: the harness cannot expose it");
eval(src.replace(tail, "  start();\n  global.P = { S, tally, rowsShown, cellPill, cellLines, standing, parse, drawGrid, drawStore, openCell, openStoreCell, suggest, makeRange, save, openMany, manyLines, chooseLike, remember, know, levels, load, paste, send, pickGroup, view, buy: buyView };\n})();"));
const { S } = P, $ = document.getElementById; Object.assign(S, { t: "t", plans: true, user: "dana@ace.example", group: "Shoes", day: "2027-02-12", usual: 7, lasts: 28, ahead: 2, days: 90 }, opts.state || {});
if (opts.grid) { S.grid = Object.assign({ from: "2026-08-03", to: "2027-01-31", stores: 40, unread: 0, left: 0, drafts: [], moved: [] }, opts.grid); S.clusters = S.grid.clusters.map((c) => c[0]); S.index = {}; S.grid.rows.forEach((r) => { S.index[r[0]] = r; }); }
if (opts.one) { S.one = Object.assign({ from: "2026-08-03", to: "2027-01-31", drafts: [], member: [], store: "Oak Street" }, opts.one); S.view = "store"; S.index = {}; S.one.rows.forEach((r) => { S.index[r[0]] = r; }); }
P.remember(opts.lines || [], true);
const buttons = (id) => $(id).children.filter((c) => c.tag === "button"), tick = () => new Promise((r) => setTimeout(r, 15)), out = {};
(async () => {
  const c = opts.case;
  if (c === "tally") { out.tally = P.tally(); out.rows = {}; for (const f of ["all", "in", "out", "new", "ending", "changed", ...Object.keys(out.tally)]) { S.filter = f; out.rows[f] = P.rowsShown().map((r) => r[0]); } }
  if (c === "cells") out.cells = S.grid.rows.map((r) => r[8].map((_x, k) => [P.cellPill(r, k)[0], ...P.cellLines(r, k)]));
  if (c === "worth") { $("cls").hidden = true; $("cls").value = S.cls; $("sort").value = S.sort; P.drawGrid(); out.rows = P.rowsShown().map((r) => r[0]); out.cell = P.cellLines(S.grid.rows[0], 0); out.hidden = $("cls").hidden; out.sort = S.sort; out.off = !!$("sort-value").disabled; }
  if (c === "again") { P.load(); await tick(); $("again").handlers.click[0](); for (let i = 0; i < 5; i++) await tick(); }
  if (c === "parse") out.parsed = P.parse(opts.text);
  if (c === "cell") { P.openCell(S.grid.rows[opts.row || 0], opts.at || 0); out.figs = $("c-figs").textContent; out.now = $("c-now").textContent; out.stores = $("c-stores").textContent; out.fields = ["from", "like", "stop", "last"].filter((f) => !$("c-" + f + "-f").hidden); out.buttons = buttons("c-foot").map((b) => b.textContent); out.help = [$("c-from-h").textContent, $("c-stop-h").textContent];
    if (opts.last) { $("c-last").value = opts.last; $("c-last").oninput(); out.stop = $("c-stop").value; }
    if (opts.press) { buttons("c-foot").find((b) => b.textContent === opts.press).click(); await tick(); } }
  if (c === "store") { P.drawStore(); out.know = S.one.rows.map((r) => P.know(r)); out.levels = S.one.rows.map((r) => P.levels(r)); out.cards = $("cards").textContent; out.bar = [$("store-change").hidden, $("store-lines").textContent]; }
  if (c === "first") { P.drawGrid(); out.first = [$("first").hidden, $("first").textContent]; P.suggest(); out.suggested = Object.keys(S.start).map((k) => JSON.parse(k).slice(0, 2)); if (opts.season) { $("s-from").value = opts.season[0]; $("s-last").value = opts.season[1]; $("s-from").handlers.change[0](); out.words = $("banner-words").textContent; out.bar = buttons("banner-do").map((b) => b.textContent); buttons("banner-do").pop().click(); } else P.makeRange(); await tick(); await tick(); }
  if (c === "many") { opts.sel.forEach((i) => { S.sel[i] = 1; }); P.openMany(opts.does); all($("m-clusters"), (e) => e.tag === "input").forEach((e) => { e.checked = opts.at.includes(+e.value); e.handlers.change[0](); }); out.last = !$("m-last-f").hidden; if (opts.last) { $("m-last").value = opts.last; $("m-last").handlers.input[0](); } out.count = $("m-count").textContent; out.lines = P.manyLines()[1]; out.off = P.manyLines()[2]; if (opts.go) { $("m-do").handlers.click[0](); await tick(); await tick(); } }
  if (c === "like") { P.chooseLike(S.grid.rows[opts.row || 0]); S.box.like = opts.like; buttons("c-foot").find((b) => b.textContent === "Use this item").click(); await tick(); }
  if (c === "two") { P.openCell(S.grid.rows[1], 0); buttons("c-foot").find((b) => b.textContent.startsWith("Add to")).click(); P.openCell(S.grid.rows[1], 1); buttons("c-foot").find((b) => b.textContent.startsWith("Add to")).click(); for (let i = 0; i < 4; i++) await tick(); }
  if (c === "heads") { P.drawGrid(); out.heads = $("heads").children.map((x) => x.textContent); out.strip = $("strip").children.map((x) => x.textContent); }
  if (c === "storecell") { P.openStoreCell(S.one.rows[0]); out.days = [$("c-from").value, $("c-last").value]; out.stores = $("c-stores").textContent; out.fields = ["from", "like", "stop", "last"].filter((f) => !$("c-" + f + "-f").hidden); out.buttons = buttons("c-foot").map((b) => b.textContent); out.know = P.know(S.one.rows[0]); (buttons("c-foot").find((b) => b.textContent === opts.press) || buttons("c-foot").pop()).click(); await tick(); }
  if (c === "stay") { P.suggest(); Object.keys(S.start).slice(0, 1).forEach((k) => delete S.start[k]); out.before = Object.keys(S.start).length; S.grid.clusters.push(["Kiosks", 2, 0]); S.grid.rows.forEach((r) => r[8].push([null, [4, 2, 1, 0, 0, 0, 0, 0]])); P.suggest(); out.suggested = Object.keys(S.start).map((k) => JSON.parse(k).slice(0, 2)); }
  if (c === "pick") { S.all = opts.all; S.tree = { Shoes: [1, 2] }; S.most = 8; P.pickGroup("Shoes", opts.first); out.shown = S.clusters; }
  const goes = async () => { if (!$("d-send").open) return; out.before = [$("n-body").textContent, $("n-word").value]; if (opts.word != null) $("n-word").value = opts.word; $("n-word").handlers.input[0].call($("n-word")); if (opts.back) { $("d-send").open = false; if (opts.back === 1) return; P.send(); await tick(); await tick(); out.again = $("n-word").value; } $("n-do").handlers.click[0](); for (let i = 0; i < 4; i++) await tick(); };      // what she reads before it is sent, and the press under it
  if (c === "send") { $("title").value = "Spring"; P.send(); await tick(); await tick(); await goes(); }
  if (c === "load") { if (opts.compare) { $("compare").value = opts.compare; S.picked = true; } P.load(); await tick(); await tick(); out.compare = [$("compare").value, $("from").value, $("to").value]; }
  if (c === "paste") { $("p-text").value = opts.text; P.paste(); for (let i = 0; i < 6; i++) await tick(); }
  if (c === "buy") {      // the view Buy: opened, then what opts.do says, one after the other: [what, …]
    S.view = "buy"; S.buyAt = opts.at || "Main street"; P.load(); for (let i = 0; i < 4; i++) await tick();
    const row = (i) => P.buy.state.parts[P.buy.state.rows[i].name], inputs = (e, type) => all(e, (x) => x.tag === "input" && (!type || x.type === type)), fire = (e, v) => { e.value = v; (e.handlers.change || []).forEach((f) => f.call(e)); };
    out.seen = [];
    for (const [what, i, v] of opts.do || []) {
      if (what === "type") fire(row(i).first.firstChild.rngQty, v);
      if (what === "dates") { $("compare").value = "pick"; $("from").value = i; $("to").value = v; $("use-dates").handlers.click[0](); }
      if (what === "way") fire(row(i).first.firstChild.rngWay, v);
      if (what === "away") S.buy = null;                       // another item group picked: its rows are not here yet
      if (what === "reload") P.load();
      if (what === "send") P.send();
      if (what === "made") { fire($("buy-attr"), v); out.kept = P.buy.shown().map((r) => r.name); }
      if (what === "open") P.buy.openLine(P.buy.state.rows[i]);
      if (what === "typecopy") { fire(row(i).first.firstChild.rngQty, v); $("buy-copy").handlers.click[0](); }
      if (what === "typesend") { fire(row(i).first.firstChild.rngQty, v); P.send(); }
      if (what === "levels") { $("buy-levels").checked = v; $("buy-levels").handlers.change[0].call($("buy-levels")); }
      if (what === "tick") { const t = all($("b-body"), (e) => e.id === i)[0]; t.checked = v; t.handlers.change[0](); }
      if (what === "press") all($("b-body"), (e) => e.id === i)[0].click();
      if (what === "box") fire(all($("b-body"), (e) => e.id === i)[0], v);
      if (what === "both") i.map((x) => all($("b-body"), (e) => e.id === x)[0]).forEach((e) => fire(e, v));
      for (let k = 0; k < 8; k++) await tick();
      if (/send/.test(what)) await goes();
      (out.packs = out.packs || []).push(all($("b-body"), (e) => /^b-pack-/.test(e.id || "")).map((e) => [e.id, e.value]));
      out.seen.push([P.buy.state.rows.map((r) => ["first", "sizes", "sum"].map((x) => P.buy.state.parts[r.name][x].textContent)), $("b-body").textContent, P.buy.state.rows.map((r) => (P.buy.state.parts[r.name].first.firstChild.rngQty || {}).value)]);
    }
    out.budget = $("buy-budget").hidden ? [] : $("buy-budget").children.map((x) => [x.textContent, x.className]); if (opts.copy) { $("buy-copy").handlers.click[0](); await tick(); } out.clip = global.clip; out.copies = global.copies;
    out.like = P.buy.state.rows.map((r) => P.buy.state.parts[r.name].like.textContent); out.typed = P.buy.state.rows.map((r) => { const l = P.buy.state.parts[r.name].first.firstChild; return l.rngQty ? [l.rngQty.value, l.rngWay.value] : null; });
    out.rows = P.buy.state.rows.map((r) => ["first", "sizes", "sum"].map((x) => P.buy.state.parts[r.name][x].textContent)); out.off = P.buy.state.rows.map((r) => (P.buy.state.parts[r.name].first.firstChild.rngQty || {}).disabled); out.foot = $("buy-foot").textContent; out.none = [$("buy-none").hidden, $("buy-none").textContent]; out.boxes = P.buy.state.rows.map((r) => { const q = P.buy.state.parts[r.name].first.firstChild.rngQty; return q ? q.value : null; });
  }
  if (c === "made") { P.load(); for (let i = 0; i < 3; i++) await tick(); out.list = $("attr").children.map((g) => (g.children.length ? [g.label, g.children.map((o) => o.textContent)] : g.textContent)); out.rows = {}; for (const v of ["", ...opts.pick]) { $("attr").value = v; $("attr").handlers.change[0].call($("attr")); out.rows[v] = P.rowsShown().map((r) => r[0]); } }
  if (c === "recount") { P.save([{ item: "runner 2", cluster: "Main street", store: "", does: "Add", seen: [null, []] }], []); for (let i = 0; i < 4; i++) await tick(); out.heads = $("heads").children.map((x) => x.textContent); }
  if (c === "own") { P.drawStore(); out.know = P.know(S.one.rows[0]); P.buy.one("TR2", "TR2", 0); for (let i = 0; i < 4; i++) await tick(); const boxes = all($("o-body"), (e) => e.tag === "input"); out.values = boxes.map((i) => i.value); out.body = $("o-body").textContent; if (opts.type) { boxes[boxes.length - 2].value = opts.type; $("o-do").onclick(); for (let i = 0; i < 4; i++) await tick(); } }
  out.sent = sent; out.together = at_once.most; out.said = [$("s-title").textContent, $("s-body").textContent]; out.note = $("note").textContent; out.toasts = toasts; out.mine = Object.values(S.mine).map((x) => x.name); out.change = S.change; out.panel = $("lines").textContent + $("warns").textContent;
  process.stdout.write(JSON.stringify(out));
})();
