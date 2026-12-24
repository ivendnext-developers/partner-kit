// S86's page under node: a small stand-in for the browser, page.js loaded, a list of steps done one after another, and what
// the salesperson would see after each printed as JSON. Used by test_page.py; S80's harness is its model.
//   node page_harness.js '{"steps": [{"scan": "A"}], "answers": {"find": [{…}], "with": [{…}]}}'
"use strict";
const fs = require("fs");
const path = require("path");
const opts = JSON.parse(process.argv[2] || "{}");
const els = {}, focused = [], applied = [], heard = {};
function El(tag, id) {
  return { tag, id, hidden: false, children: [], className: "", dir: "", type: "", value: "", attrs: {}, handlers: {}, _text: "", src: "",
    get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); },
    set textContent(v) { this._text = String(v); this.children = []; },
    appendChild(c) { this.children.push(c); return c; },
    addEventListener(k, f) { (this.handlers[k] = this.handlers[k] || []).push(f); },
    setAttribute(k, v) { this.attrs[k] = v; },
    focus() { focused.push(this.id); }, blur() {}, offsetHeight: 99, select() { this.selected = true; },
    fire(k, ev) { (this.handlers[k] || []).forEach((f) => f(ev || { preventDefault() {} })); } };
}
["note", "found", "table", "missing"].forEach((id) => { els[id] = El("div", id); els[id].hidden = true; });
const $ = (id) => els[id] || (els[id] = El("div", id));
const body = El("body", "body");
global.document = { documentElement: { style: { setProperty(k, v) { applied.push(k + " " + v); } } }, getElementById: $, createElement: (t) => El(t), body, activeElement: body, addEventListener(k, f) { heard[k] = f; } };
global.location = { hash: "hash" in opts ? opts.hash : "#ctx=" + Buffer.from(JSON.stringify({ theme: { mode: "dark" }, store: "Ñandú" })).toString("base64url") + ".sig", pathname: "/cmp/" };
global.history = { replaceState(a, b, to) { global.location.hash = ""; global.location.to = to; } };
global.ivnKit = { applyTheme(t) { applied.push(t); } };
global.window = { ivnKit: global.ivnKit, addEventListener(k, f) { heard["window " + k] = f; } };
const answers = opts.answers || {}, sent = [], waiting = {};
global.fetch = (url, req) => {
  const verb = url.replace("/cmp/api/", ""), b = JSON.parse(req.body);
  sent.push(Object.assign({ verb }, b));
  let a = answers[verb];
  if (Array.isArray(a)) a = a.shift();
  if (a === "lost") return Promise.reject(new Error("no signal"));
  if (a && a.hold) return new Promise((done) => { waiting[a.hold] = () => done({ json: () => Promise.resolve(a.then) }); });
  return Promise.resolve({ json: () => Promise.resolve(a || (verb === "open" ? { state: "open", at: "chain.example.com" } : { state: "ok", columns: [] })) });
};
const settle = () => new Promise((r) => setTimeout(r, 8));
function all(el, tag, out) { out = out || []; el.children.forEach((c) => { if (c.tag === tag) out.push(c); all(c, tag, out); }); return out; }
function seen() {
  const rows = $("table").hidden ? [] : $("table").children;
  const cells = (tr) => tr.children.map((c) => c.textContent);
  const out = { note: $("note").hidden ? "" : $("note").textContent, box: $("box").value, focused: focused.slice(-1)[0], keyboard: $("box").inputMode, head: rows.length ? rows[1].children.map((th) => all(th, "span").filter((s) => s.className === "cmp-name")[0].textContent) : [],
    none: rows.length ? rows[1].children.map((th) => all(th, "span").some((s) => s.className === "cmp-none")) : [], rows: [], pick: $("found").hidden ? [] : all($("found"), "button").map((b) => b.children[0].textContent),
    help: $("found").hidden ? "" : $("found").children[0].textContent, missing: !$("missing").hidden, pictures: rows.length ? rows[0].children.map((th) => (all(th, "img")[0] || {}).src || "none") : [] };
  for (let i = 2; i < rows.length; i++) {
    if (rows[i].children[0].tag === "th") out.rows.push([rows[i].children[0].textContent, ...cells(rows[i + 1])]);
    else if (rows[i].children[0].className === "cmp-line") out.line = rows[i].children[0].textContent;
  }
  return out;
}
(async () => {
  eval(fs.readFileSync(path.join(__dirname, "..", "service", "page.js"), "utf8"));
  await settle();
  const after = [];
  for (const s of opts.steps || []) {
    if (s.scan != null) { $("box").value = s.scan; $("form").fire("submit"); }
    if (s.pick != null) all($("found"), "button")[s.pick].fire("click");
    if (s.off != null) all($("table").children[0].children[s.off], "button")[0].fire("click");
    if (s.type != null) $("box").value = s.type;
    if (s.press) $("form").fire("pointerdown");
    if (s.answer) waiting[s.answer]();
    if (s.broken != null) all($("table").children[0].children[s.broken], "img")[0].fire("error");
    if (s.tap) heard.click({ target: { closest: () => null } });
    if (!s.quick) await settle();
    after.push(seen());
  }
  process.stdout.write(JSON.stringify({ after, sent, applied, to: global.location.to, first: seen(), focused }));
})();
