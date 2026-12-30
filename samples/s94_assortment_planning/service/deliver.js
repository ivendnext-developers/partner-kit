/* S94 — the page *Send to stores*. It holds no secret: Desk opens it with a signed context in the address's fragment (#ctx=…), sent once
   to the page's own server, which answers with a session kept in memory. It works nothing out: every split and every sum comes from the
   server. What is typed is saved at once on the allocation, a record in iVendNext, so nothing is lost when the page is closed. */
(function () {
  "use strict";
  var STORE = 0, TICKED = 1, WEEK = 2, HAS = 3, COMING = 4, MOST = 5, GETS = 6, TYPED = 7, ENDS = 8, NOTE = 9;      /* a store's line, as the server lists it */
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var $ = function (id) { return document.getElementById(id); };
  var S = { t: null, who: 0, doc: null, items: [], stores: {}, open: [], at: "", size: "", from: "receipt", goods: [], sel: {}, job: 0, saving: Promise.resolve(), waits: 0, busy: false };

  /* ── small things ── */
  function make(tag, cls, words) { var e = document.createElement(tag); if (cls) e.className = cls; if (words != null) e.textContent = String(words); return e; }
  function put(el) { el.textContent = ""; for (var i = 1; i < arguments.length; i++) if (arguments[i]) el.appendChild(arguments[i]); return el; }
  function show(id, on) { $(id).hidden = !on; }
  function n(v) { return Number(v || 0).toLocaleString("en-US", { maximumFractionDigits: 1 }); }
  function many(k, one, more) { return n(k) + " " + (k === 1 ? one : more || one + "s"); }
  function said(iso) { if (!iso) return ""; var p = iso.split("-"); return +p[2] + " " + MONTHS[+p[1] - 1] + " " + p[0]; }
  function option(value, words) { var o = make("option", "", words); o.value = value; return o; }
  function note(words, bad) { $("note").textContent = words || ""; show("note", !!words); $("note").className = (bad ? "ivn-banner" : "rng-info") + " rng-note"; }
  function heads(id, list) { var tr = put($(id)); list.forEach(function (h) { var th = make("th", h[1] ? "is-num" : "", h[0]); th.scope = "col"; if (h[2]) th.title = h[2]; tr.appendChild(th); }); }
  function sum(list, f) { return Math.round(list.reduce(function (a, x) { return a + (f(x) || 0); }, 0) * 1000) / 1000; }
  function post(verb, body) {
    body.t = S.t;
    return fetch("/rng/api/" + verb, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), credentials: "omit", cache: "no-store" })
      .then(function (r) { return r.json(); }).catch(function () { return { state: "slow", why: "The app did not answer. Check the connection and try again." }; });
  }
  function inTurn(go) { S.waits += 1; S.saving = S.saving.then(go).then(function () { S.waits -= 1; }); return S.saving; }      /* one press after the other: each is on what the last one left */
  function tell(title, parts) {
    $("s-title").textContent = title; var b = put($("s-body"));
    parts.filter(Boolean).forEach(function (p) { if (Array.isArray(p)) { var ul = make("ul", "rng-list"); p.forEach(function (x) { var li = make("li", "", x); li.dir = "auto"; ul.appendChild(li); }); b.appendChild(ul); } else { var x = make("p", "", p); x.dir = "auto"; b.appendChild(x); } });
    ivnKit.openDialog($("d-said")); $("d-said").scrollTop = 0; b.scrollTop = 0;
  }

  /* ── cases: an item sent in whole cases is shown and typed in cases ── */
  function unit(x) { return x.in_cases && x.case_size > 1 ? x.case_size : 1; }
  function cases(k, v, u) { return k === "least" ? Math.ceil(v / u) : Math.floor(v / u); }      /* as the split counts them: a least up to whole cases, a most down */
  function unitOf(list) { var u = unit(list[0]); return list.every(function (x) { return unit(x) === u; }) ? u : 1; }

  /* ── a new one: what to send ── */
  function start() {
    S.doc = null; S.goods = []; S.sel = {}; S.nothing = {}; ["title-f", "by-f", "again", "send", "told", "items-card", "stores-card", "goods-box", "who-card"].forEach(function (x) { show(x, false); }); show("new", true); still(); show("by-f", true); $("by").disabled = false; $("which").value = "";
    pickFrom(S.from);
  }
  function still() {      /* what is not carried out yet, on the page and not only in its list: she asked what is still to go out, and it looked empty */
    var box_ = put($("still")), open = S.open.filter(function (o) { return !o[3] || !/Carried out/.test(o[4] || "") || /the rest on/.test(o[4]); }); show("still", open.length > 0); if (!open.length) return; box_.appendChild(make("b", "", "Not carried out yet"));
    open.slice(0, 8).forEach(function (o) { var p = make("p"), b = make("button", "ivn-btn rng-link", o[1]); b.type = "button"; b.dir = "auto"; b.addEventListener("click", function () { S.stores = {}; show("new", false); note("Opening…"); load(o[0]); }); p.appendChild(b); p.appendChild(make("span", "ivn-muted", ": " + (o[3] ? o[4] || "being drafted" : "not sent yet"))); box_.appendChild(p); });
    if (open.length > 8) box_.appendChild(make("p", "ivn-muted", n(open.length - 8) + " more under Goods to send."));
  }
  function pickFrom(how) {
    S.from = how; $("from-receipt").setAttribute("aria-pressed", how === "receipt" ? "true" : "false"); $("from-here").setAttribute("aria-pressed", how === "receipt" ? "false" : "true");
    show("receipt-f", how === "receipt"); show("group-f", how !== "receipt"); show("goods-box", false);
    if (how === "receipt") receipts(); else if ($("group").value) goods();
  }
  function receipts() {
    var job = ++S.job, sel = put($("receipt")); sel.appendChild(option("", "Reading the receipts")); sel.disabled = true;
    post("out_receipts", { warehouse: $("place").value }).then(function (a) {
      if (job !== S.job) return; put(sel); if (a.state !== "ok") { note(a.why || "The receipts could not be read. Try again.", true); return; }
      put($("due")); (a.due || []).forEach(function (w) { var p = make("p", "", w); p.dir = "auto"; $("due").appendChild(p); }); show("due", !!(a.due || []).length); sel.disabled = !a.receipts.length; sel.appendChild(option("", a.receipts.length ? "Pick a receipt" : "None in the last 30 days: choose What is there now"));
      a.receipts.forEach(function (r) { sel.appendChild(option(r[0], said(r[1]) + (r[5] ? ", " + r[5] : "") + ", " + r[0] + ": " + many(r[2], "line") + ", " + many(r[3], "unit") + (r[4] ? ", some sent out already" + (r[6] ? ", the rest on " + r[6] : "") : ""))); });
    });
  }
  function goods() {
    var job = ++S.job, receipt = S.from === "receipt" ? $("receipt").value : "", group = S.from === "receipt" ? "" : $("group").value; show("goods-box", false); if (!receipt && !group) { note(""); return; }
    note("Reading what can be sent.");
    post("out_goods", { warehouse: $("place").value, receipt: receipt, group: group }).then(function (a) {
      if (job !== S.job) return; if (a.state !== "ok") { note(a.why || "It could not be read. Try again.", true); return; }
      note(a.goods.length ? "" : receipt ? "Nothing of this receipt is left to send." : "Nothing of this item group can be sent from here: none is in stock, or all of it is asked for.");
      var none = a.none || []; $("goods-none").textContent = none.length ? "Nothing to send of " + none.slice(0, 12).map(function (x) { return x[0] + " (in the range of " + many(x[1], "store") + ")"; }).join(", ") + (none.length > 12 ? " and " + n(none.length - 12) + " more" : "") + ": none is in stock here, or all of it is asked for." : ""; show("goods-none", none.length > 0);
      S.goods = a.goods; S.most = a.most; S.sel = {}; $("goods-q").value = ""; if (receipt) a.goods.forEach(function (g, i) { if (g[5] > 0 && g[6]) S.sel[i] = 1; });
      show("goods-box", a.goods.length > 0); drawGoods();
    });
  }
  function drawGoods() {
    var q = $("goods-q").value.trim().toLowerCase(), box = put($("goods")), receipt = S.from === "receipt", all = make("input");
    heads("goods-heads", [[""], ["Item"], ["Sizes", 1], [receipt ? "Left of the receipt" : "In stock, not promised", 1], ["Can be sent", 1, "What is there, less what customers' orders and other stores have asked for"], ["Stores", 1, "The stores that have it in their range"]]);
    all.type = "checkbox"; all.setAttribute("aria-label", "Tick every item shown"); $("goods-heads").firstChild.appendChild(all);
    var rows = S.goods.map(function (g, i) { return [g, i]; }).filter(function (r) { return !q || (r[0][2] + " " + r[0][1] + " " + r[0][0]).toLowerCase().indexOf(q) >= 0; }), may = rows.filter(function (r) { return r[0][5] > 0 && r[0][6]; });
    all.checked = may.length > 0 && may.every(function (r) { return S.sel[r[1]]; }); all.addEventListener("change", function () { may.forEach(function (r) { if (all.checked) S.sel[r[1]] = 1; else delete S.sel[r[1]]; }); drawGoods(); });
    rows.forEach(function (r) {
      var g = r[0], tr = make("tr"), td = make("td"), i = make("input"), a = make("td", "", g[2] + (g[1] ? ", " + g[1] : "")); i.type = "checkbox"; i.checked = !!S.sel[r[1]]; i.disabled = !(g[5] > 0 && g[6]); i.setAttribute("aria-label", "Send " + a.textContent); a.dir = "auto";
      i.addEventListener("change", function () { if (i.checked) S.sel[r[1]] = 1; else delete S.sel[r[1]]; count(); }); td.appendChild(i); tr.appendChild(td);
      if (g[7]) a.appendChild(make("div", "rng-sub", "None to send of " + g[7]));
      if (!g[6]) a.appendChild(make("div", "rng-sub", "In no store's range: add it under Range plan first")); else if (!(g[5] > 0)) a.appendChild(make("div", "rng-sub", "None can be sent: it is asked for already, or gone"));
      tr.appendChild(a); [g[3].length, g[4], g[5], g[6]].forEach(function (v) { tr.appendChild(make("td", "is-num", n(v))); }); box.appendChild(tr);
    });
    count();
  }
  function picked() { return Object.keys(S.sel).map(function (i) { return S.goods[i]; }); }
  function count() {
    var p = picked(), sizes = sum(p, function (g) { return g[3].length; }), over = sizes > S.most;
    $("goods-count").textContent = !p.length ? "Tick what to send." : over ? "That is " + n(sizes) + " items, each size one. Send at most " + n(S.most) + " at once." : many(p.length, "item") + " ticked, " + many(sum(p, function (g) { return g[5]; }), "unit"); $("make").disabled = !p.length || over;
  }
  function begin() {
    $("make").disabled = true; note("Writing it down.");
    post("out_new", { warehouse: $("place").value, receipt: S.from === "receipt" ? $("receipt").value : "", group: $("group").value, share_by: $("by").value, items: picked().reduce(function (a, g) { return a.concat(g[3]); }, []) }).then(function (a) {
      if (a.state !== "ok") { $("make").disabled = false; note(a.why || "It was not saved. Try again.", true); return; }
      work(a.name);
    });
  }

  /* ── worked out: the page asks until it is done ── */
  function work(name, by) {
    var since = "", job = ++S.job; S.busy = true; show("new", false); if (S.doc) draw(); ["again", "send"].forEach(function (b) { $(b).disabled = true; });      /* nothing is typed while it is split again */
    (function next() {
      post("out_work", { name: name, since: since, share_by: by || "" }).then(function (a) {
        if (job !== S.job) return;
        if (a.state !== "ok") { S.busy = false; load(name, function () { note((a.why || "It could not be worked out.") + " Press Work it out.", true); }); return; }
        since = a.since; if (a.done) { S.busy = false; load(name); return; }
        note(a.stores[0] < a.stores[1] ? "Reading what the stores sell: " + n(a.stores[0]) + " of " + many(a.stores[1], "store") + "." : "Splitting the goods: " + n(a.items[0]) + " of " + many(a.items[1], "item") + "."); next();
      });
    })();
    note("Reading what the stores sell.");
  }
  function load(name, then) {
    var job = ++S.job;
    post("out_show", { name: name }).then(function (a) {
      if (job !== S.job) return; if (a.state !== "ok") { if (S.doc) draw(); note(a.why || "It could not be opened. Try again.", true); return; }
      note(""); if (!S.doc || S.doc.name !== a.doc.name) S.nothing = {}; S.doc = a.doc; S.items = a.items; show("who-card", false); S.open = a.open; S.stores = {}; list(); var gs = groups(); if (!gs.some(function (g) { return g.key === S.at; })) { S.at = gs.length ? gs[0].key : ""; S.size = ""; }
      draw(); if (then) then();
    });
  }
  function list() {
    var sel = put($("which")); sel.appendChild(option("", "New: pick the goods")); var drafts = make("optgroup"), out = make("optgroup"); drafts.label = "Not sent yet"; out.label = "Sent to the warehouse";
    S.open.forEach(function (o) { (o[3] ? out : drafts).appendChild(option(o[0], o[1] + (o[3] ? o[4] ? " (" + o[4] + ")" : "" : o[2] === "Draft" ? "" : " (" + o[2] + ")"))); }); [drafts, out].forEach(function (g) { if (g.children.length) sel.appendChild(g); });
    if (S.doc && !S.open.some(function (o) { return o[0] === S.doc.name; })) sel.appendChild(option(S.doc.name, S.doc.allocation_title)); sel.value = S.doc ? S.doc.name : "";
  }

  /* ── its items: a style's sizes of one color are one row ── */
  function groups() {
    var out = [], by = {};
    S.items.forEach(function (x) { var k = JSON.stringify([x.style, (x.color || "").toLowerCase()]); if (!by[k]) { by[k] = { key: k, items: [] }; out.push(by[k]); } by[k].items.push(x); }); return out;
  }
  function here() { return groups().filter(function (g) { return g.key === S.at; })[0]; }
  function named(g) { var x = g.items[0], name = x.item_name || x.item; if (g.items.length === 1 && !x.size) return name; return x.style === x.item ? name : (x.style_name || x.style) + (x.color ? ", " + x.color : ""); }
  function category(g) { return g && g.items[0].item_group || ""; }
  function can() { return !!S.doc && !!S.doc.draft && !S.busy; }
  function same(g, k) { var v = g.items[0][k]; return g.items.every(function (x) { return x[k] === v; }) ? v : null; }
  function box(value, label, press, off, hint) {      /* a number that is saved when it is left; Enter goes to the box under it */
    var i = make("input", "ivn-input rng-out-box"); i.type = "number"; i.min = "0"; i.step = "any"; i.value = value == null ? "" : String(value); i.placeholder = hint || ""; i.disabled = !!off; i.setAttribute("aria-label", label); i.setAttribute("inputmode", "numeric"); i.rngWas = i.value; window.rngTyped(i);
    var go = function () { if (i.value === i.rngWas || S.drawing) return; i.rngWas = i.value; press(i.value === "" ? null : Math.max(0, Number(i.value) || 0)); }; i.addEventListener("change", go); i.addEventListener("blur", go);      /* once, also when the page was drawn again meanwhile */
    i.addEventListener("keydown", function (e) { if (e.key !== "Enter") return; e.preventDefault(); var td = i.parentNode, tr = td.parentNode, at = Array.prototype.indexOf.call(tr.children, td), to = tr.nextSibling && tr.nextSibling.children[at]; to = to && to.querySelector("input:not([disabled])"); if (to) { to.focus(); to.select(); } else i.blur(); });
    return i;
  }
  function drawItems() {
    var off = !can(), body = put($("items")), gs = groups();
    heads("item-heads", [["Item"], ["Can be sent", 1, "What is there, less what customers' orders and other stores have asked for"], ["Send now, %", 1], ["Least a store", 1, "Of each size"], ["Most a store", 1, "Of each size. Empty: no most"], ["Goes to stores", 1], ["What stays, and why"]]);
    gs.forEach(function (g) {
      var tr = make("tr", g.key === S.at ? "is-on" : ""), td = make("td"), b = make("button", "ivn-btn rng-link", named(g)), u = unitOf(g.items), names = g.items.map(function (x) { return x.name; }), show_ = function (f) { return n(sum(g.items, f) / u); }, cell = function (x) { var d = make("td", "is-num"); d.appendChild(x); tr.appendChild(d); };
      b.type = "button"; b.dir = "auto"; b.setAttribute("aria-pressed", g.key === S.at ? "true" : "false"); b.addEventListener("click", function () { S.at = g.key; S.size = ""; draw(); var on = $("items").children[gs.indexOf(g)]; if (on) on.firstChild.firstChild.focus(); }); td.appendChild(b); td.appendChild(make("div", "rng-sub", [g.items.length > 1 ? many(g.items.length, "size") : "", u > 1 ? "in cases of " + n(u) : ""].filter(Boolean).join(", "))); tr.appendChild(td);
      tr.appendChild(make("td", "is-num", show_(function (x) { return x.may; }))); 
      cell(box(same(g, "send_typed") === 0 ? same(g, "send_percent") : null, "Send now of " + named(g) + ", percent", function (v) { set(names, { send_percent: v == null ? 100 : Math.min(100, v) }); }, off, g.items.some(function (x) { return x.send_typed; }) ? "typed" : "varies"));
      ["least", "most"].forEach(function (k) { var v = same(g, k); cell(box(v == null ? null : v ? cases(k, v, u) : null, (k === "least" ? "Least a store of " : "Most a store of ") + named(g), function (q) { var s = {}; s[k] = (q || 0) * u; set(names, s); }, off, v == null ? "varies" : "")); });
      tr.appendChild(make("td", "is-num", show_(function (x) { return x.goes_out; })));
      var why = make("td", "rng-out-why"), wrong = g.items.filter(function (x) { return x.wrong; }), words = {}, stay = sum(g.items, function (x) { return Math.max(0, x.may - x.goes_out); });
      if (g.items.length > 1 && stay > 0 && !wrong.length) why.appendChild(make("div", "rng-sub rng-out-sub", n(stay) + " of " + n(sum(g.items, function (x) { return x.may; })) + " stay at the warehouse."));
      g.items.forEach(function (x) { var w = x.wrong || (g.items.length > 1 ? (x.stays || "").replace(/ ?[^.]* held back\.$/, "") : x.stays); if (w) (words[w] = words[w] || []).push(x.size); });      /* a style's sizes: what is held back is said once */
      Object.keys(words).slice(0, 3).forEach(function (w) { var p = make("div", wrong.length ? "rng-warn rng-why" : "rng-sub rng-out-sub", (g.items.length > 1 && words[w].length < g.items.length ? words[w].join(", ") + ": " : "") + w); p.dir = "auto"; why.appendChild(p); }); if (Object.keys(words).length > 3) why.appendChild(make("div", "rng-sub", "More under its sizes.")); tr.appendChild(why); body.appendChild(tr);
    });
    show("all-f", gs.length > 1 && !off); if (gs.length > 1) { var every = S.items.every(function (x) { return !x.send_typed && x.send_percent === S.items[0].send_percent; }), b_ = box(every ? S.items[0].send_percent : null, "Send now of everything, percent", function (v) { everything({ send_percent: v == null ? 100 : Math.min(100, v) }); }, off, "varies"); b_.id = "all-percent"; put($("all-box")).appendChild(b_); }
    $("items-foot").textContent = many(gs.length, "item") + ". " + many(sum(S.items, function (x) { return x.goes_out; }), "unit") + " to stores, of " + n(sum(S.items, function (x) { return x.may; })) + " that can be sent." + (S.doc.read_on ? " Sales and stock read on " + said(S.doc.read_on) + "." + (S.doc.draft ? S.doc.read_on < S.today ? " Press Work it out again to count what the stores sold and asked for since: what you typed stands." : " The warehouse's stock is read again when you send it." : "") : "");
  }

  /* ── what each store gets of all of it, and why one gets nothing: read before it is sent ── */
  function who() {
    var d = S.doc, job = ++S.who; S.whose = null; if (!d || !d.worked || !S.items.length) { show("who-card", false); return; }
    setTimeout(function () { if (job === S.who) askWho(d, job); }, 300);      /* once, after the last of what she types */
  }
  function askWho(d, job) {
    post("out_who", { name: d.name }).then(function (a) {
      if (job !== S.who || S.doc !== d) return; if (a.state !== "ok") { show("who-card", false); return; }
      var box_ = put($("who-said")), body = put($("who")), some = a.rows.filter(function (r) { return r[1]; }); show("who-card", true);
      box_.appendChild(make("p", "", many(some.length, "store") + (some.length === 1 ? " gets " : " get ") + many(sum(some, function (r) { return r[1]; }), "unit") + (d.draft ? "." : ", as it was sent."))); a.said.forEach(function (w) { var p = make("p", "", w); p.dir = "auto"; box_.appendChild(p); });
      heads("who-heads", [["Store"], ["Gets in all", 1], ["Has of these", 1], ["Coming", 1], ["Why nothing"]]);
      a.rows.forEach(function (r) { var tr = make("tr"); tr.appendChild(storeCell(r[0])); [r[1], r[2], r[3]].forEach(function (v) { tr.appendChild(make("td", "is-num", n(v))); }); tr.appendChild(make("td", "ivn-muted", r[4])); body.appendChild(tr); });
      S.whose = a.rows;
    });
  }
  function copyWho() { if (!S.whose) { window.rngWait(); return; }
    var d = S.doc, held = heldBack(); window.rngCopy([[S.doc.allocation_title, "Gets in all", "Has of these", "Coming", "Why nothing"]].concat(S.whose, [["All stores"].concat([1, 2, 3].map(function (k) { return sum(S.whose, function (r) { return r[k]; }); }))], held > 0 ? [["Stays at the warehouse" + (d.rest_on ? ", to go out on " + said(d.rest_on) : ""), held]] : [])); }
  function copyList() {      /* what the warehouse picks by: a line for each store, item, color and size */
    if (!S.whose) { window.rngWait(); return; } var d = S.doc, whose = S.whose, give = function () { window.rngCopy([["Store", "Item", "Color", "Size", "Code", "Units"]].concat(S.picks[1], [["All stores", null, null, null, null, sum(S.picks[1], function (r) { return r[5]; })], [null], [d.allocation_title + ", from " + d.warehouse]])); };
    if (S.picks && S.picks[0] === whose) { give(); return; }      /* read already, for this split */
    post("out_picks", { name: d.name }).then(function (a) { if (S.whose !== whose) { window.rngWait(); return; } if (a.state !== "ok") { ivnKit.toast(a.why || "The list could not be read. Press it again.", { kind: "error" }); return; } S.picks = [whose, a.list]; give(); });
  }
  function heldBack() { return sum(S.items, function (x) { return Math.max(0, x.may - x.goes_out); }); }

  /* ── the day what is held back goes out: a note of hers, on the delivery ── */
  function drawRest(back) {
    var d = S.doc, held = heldBack(), on = !d.canceled && (d.rest_on || held > 0 && !!d.worked || d.sent && d.receipt); show("rest-f", !!on); if (!on) return;
    $("rest-h").textContent = "It stays on this delivery. " + (d.rest_on && d.rest_on <= S.today ? "It is due now. No mail goes for a day picked on the day itself." : "Early on that day planners and readers get a mail, once you have sent this delivery, and this page says so.") + " You may leave it empty.";
    var i = $("rest"); if (back || document.activeElement !== i) i.value = d.rest_on || ""; $("rest-l").textContent = d.draft && held ? "The " + n(held) + " that stay go out on" : "What stays goes out on";
  }
  function setRest(v) {
    var d = S.doc, name = d.name; if (v === (d.rest_on || "") || v && v < "2000") return;      /* a year half typed */
    if (v && v < S.today) { note(said(v) + " has gone by. Pick the day the rest is to go out.", true); drawRest(true); return; }      /* the slip of every January: nobody would ever be told */ note("");
    inTurn(function () { return post("out_set", { name: name, items: [], rest_on: v }).then(function (a) { if (a.state !== "ok") { note(a.why || "The day was not saved. Pick it again.", true); return; } d.rest_on = v; if (S.doc === d) { told(); drawRest(); } }); });
  }

  /* ── the stores of the item picked ── */
  function drawStores() {
    var g = here(); show("stores-card", !!g); if (!g) return; var missing = g.items.filter(function (x) { return !S.stores[x.name]; }).map(function (x) { return x.name; });
    $("stores-h").textContent = named(g) + ": its stores"; var sel = put($("size")); show("size-f", g.items.length > 1); sel.appendChild(option("", "All its sizes")); g.items.forEach(function (x) { sel.appendChild(option(x.name, "Size " + (x.size || x.item))); }); sel.value = S.size;
    if (missing.length) {
      put($("stores")); put($("store-heads")); show("one", false); $("stays").textContent = "Reading its stores."; var job = S.job;
      post("out_stores", { name: S.doc.name, items: missing }).then(function (a) { if (job !== S.job) return; if (a.state !== "ok") { $("stays").textContent = a.why || "Its stores could not be read. Press the item again."; return; } for (var k in a.stores) S.stores[k] = a.stores[k]; if (here() === g || here() && here().key === g.key) drawStores(); }); return;
    }
    var x = S.size ? g.items.filter(function (i) { return i.name === S.size; })[0] : g.items.length === 1 ? g.items[0] : null; $("stays").textContent = x ? x.wrong || x.stays || "" : ""; $("stays").className = "rng-foot" + (x && x.wrong ? " rng-warn" : "");
    if (x) oneSize(g, x); else allSizes(g);
  }
  function tickBox(store, on, names, some) { var i = make("input"); i.type = "checkbox"; i.checked = on; i.indeterminate = !!some; i.disabled = !can(); i.setAttribute("aria-label", "Send to " + store); i.addEventListener("change", function () { delete S.nothing[store]; set(names, null, { store: store, ticked: i.checked ? 1 : 0 }); }); return i; }
  function everything(put_, store) { for (var i = 0; i < S.items.length; i += 60) set(S.items.slice(i, i + 60).map(function (x) { return x.name; }), put_, store); }      /* some items a call, one call after the other */
  function nothing(td, store, off) {      /* a tick is one item's: a store that is shut wants nothing of the whole delivery */
    if (!off || !can() || groups().length < 2) return; if (S.nothing[store]) { if (td.textContent) td.appendChild(make("br")); td.appendChild(make("b", "", "It gets nothing of this delivery")); return; } var b = make("button", "ivn-btn rng-link", "Send it nothing of this delivery"); b.type = "button"; b.setAttribute("aria-label", "Send " + store + " nothing of this delivery");
    b.addEventListener("click", function () { S.nothing[store] = 1; everything(null, { store: store, ticked: 0 }); ivnKit.toast(store + " is off every item of this delivery."); }); if (td.textContent) td.appendChild(make("br")); td.appendChild(b);
  }
  function gets(x, line) {      /* what a store gets, typed over where a person wants; emptied, it is the split's again */
    var u = unit(x), i = box(line[TICKED] ? line[GETS] / u : null, line[STORE] + " gets" + (x.size ? ", size " + x.size : ""), function (v) { delete S.nothing[line[STORE]]; set([x.name], null, { store: line[STORE], gets: v == null ? null : v * u }); }, !can()); if (line[TYPED]) { i.className += " is-typed"; i.title = "Typed. Empty it to go back to the split."; } return i;
  }
  function storeCell(name) { var td = make("td", "", name); td.dir = "auto"; return td; }
  function oneSize(g, x) {
    var u = unit(x), box_ = put($("one")), off = !can(), body = put($("stores")), field = function (label, control) { var d = make("div", "ivn-field"), l = make("label", "ivn-label", label); control.id = "o-" + label.toLowerCase().replace(/[^a-z]+/g, "-"); l.htmlFor = control.id; d.appendChild(l); d.appendChild(control); box_.appendChild(d); }, turn = function (k, times) { return function (v) { var s = {}; s[k] = (v || 0) * times; set([x.name], s); }; };
    show("one", true); field("Send now", box(Math.floor(x.send_now / u), "Send now", turn("send_now", u), off)); if (g.items.length > 1) { field("Least a store", box(x.least ? cases("least", x.least, u) : null, "Least a store", turn("least", u), off)); field("Most a store", box(x.most ? cases("most", x.most, u) : null, "Most a store", turn("most", u), off)); }
    if (x.case_size > 1) { var l = make("label", "rng-tick"), i = make("input"); i.type = "checkbox"; i.checked = !!x.in_cases; i.disabled = off; i.addEventListener("change", function () { set([x.name], { in_cases: i.checked ? 1 : 0 }); }); l.appendChild(i); l.appendChild(make("span", "", "In whole cases of " + n(x.case_size))); box_.appendChild(l); }
    heads("store-heads", [["Send"], ["Store"], ["Sells a week", 1, S.doc.share_by === "This category's weekly sales" ? "From now on, of " + (category(g) || "the category") : "From now on, of this item, its sizes together"], ["Has", 1], ["Coming", 1, "On order, asked for or on its way"], ["Gets", 1], ["Ends with", 1], ["What to know"]]);
    S.stores[x.name].forEach(function (s) {
      var tr = make("tr"), td = make("td"), g_ = make("td", "is-num"); td.appendChild(tickBox(s[STORE], !!s[TICKED], [x.name])); tr.appendChild(td); tr.appendChild(storeCell(s[STORE])); [s[WEEK], s[HAS] / u, s[COMING] / u].forEach(function (v) { tr.appendChild(make("td", "is-num", n(v))); }); g_.appendChild(gets(x, s)); tr.appendChild(g_);
      tr.appendChild(make("td", "is-num", n(s[ENDS] / u))); tr.appendChild(make("td", "ivn-muted", [s[NOTE], s[MOST] ? "Its maximum is " + n(s[MOST] / u) : ""].filter(Boolean).join(". "))); nothing(tr.lastChild, s[STORE], !s[TICKED]); body.appendChild(tr);
    });
    foot(S.stores[x.name].length, u);
  }
  function allSizes(g) {
    var body = put($("stores")), by = {}, order = [], names = g.items.map(function (x) { return x.name; }), week = S.doc.share_by === "This category's weekly sales" ? "From now on, of " + (category(g) || "the category") : "From now on, of this item, its sizes together"; show("one", false);
    g.items.forEach(function (x) { S.stores[x.name].forEach(function (s) { if (!by[s[STORE]]) { by[s[STORE]] = {}; order.push(s[STORE]); } by[s[STORE]][x.name] = s; }); }); order.sort();
    heads("store-heads", [["Send"], ["Store"], ["Sells a week", 1, week]].concat(g.items.map(function (x) { return [x.size || x.item, 1]; }), [["In all", 1], ["What to know"]]));
    order.forEach(function (name) {
      var mine = by[name], list = names.map(function (k) { return mine[k]; }).filter(Boolean), tr = make("tr"), td = make("td"), notes = {}; var on = list.filter(function (s) { return s[TICKED]; }).length; td.appendChild(tickBox(name, on === list.length, names, on > 0 && on < list.length)); tr.appendChild(td); tr.appendChild(storeCell(name)); tr.appendChild(make("td", "is-num", n(list[0][WEEK])));
      g.items.forEach(function (x) { var c = make("td", "is-num"), s = mine[x.name]; if (s) { c.appendChild(gets(x, s)); c.appendChild(make("div", "rng-sub", "has " + n((s[HAS] + s[COMING]) / unit(x)))); if (s[NOTE]) notes[s[NOTE]] = 1; } else c.textContent = "–"; tr.appendChild(c); });
      tr.appendChild(make("td", "is-num", n(sum(list, function (s) { return s[GETS]; })))); tr.appendChild(make("td", "ivn-muted", Object.keys(notes).join(". "))); nothing(tr.lastChild, name, !on); body.appendChild(tr);
    });
    foot(order.length, 1, true);
  }
  function foot(stores, u, all) { $("stores-foot").textContent = !stores ? "No store has it in its range today. Add it under Range plan, then press Work it out again." : (S.doc.share_by === "This category's weekly sales" ? "Shared by what each store sells of " + (category(here()) || "the category") + ", its item group. " : "Shared by what each store sold of it in the last four weeks. ") + (all ? "Has counts what is coming too. " : "") + (u > 1 ? "Counted in cases of " + n(u) + ". " : "") + (can() ? "Type over what a store gets; empty the box to go back to the split." : ""); }

  /* ── what is typed ── */
  function set(names, put_, store) {
    var name = S.doc.name; note(""); S.whose = null;      /* the table is of the split before, until it is read again */
    inTurn(function () {
      if (!S.doc || S.doc.name !== name) return; var b = { name: name, items: names, set: put_ || {} }; for (var k in store || {}) b[k] = store[k];
      return post("out_set", b).then(function (a) {
        if (!S.doc || S.doc.name !== name) return; if (a.state !== "ok") { S.nothing = {}; S.held = (a.why || "It was not saved.") + " The page shows what is saved: look, and type it again."; note(S.held, true); load(name, function () { note(S.held || a.why, true); }); return; }
        var by = {}; a.items.forEach(function (x) { by[x.name] = x; }); S.items = S.items.map(function (x) { return by[x.name] || x; }); for (var i in a.stores) S.stores[i] = a.stores[i]; if (a.said) { note(a.said); S.held = a.said; }
        if (S.waits <= 1) { redraw(); who(); }      /* more was typed meanwhile: drawn once, after the last */
      });
    });
  }
  function redraw() {      /* the box she is in stays hers: found again by its label, with what is half typed in it */
    var at = document.activeElement, label = at && at.getAttribute && at.getAttribute("aria-label"), half = at && at.rngWas != null && at.value !== at.rngWas ? at.value : null, top = Array.prototype.map.call(document.querySelectorAll(".rng-by-box"), function (b) { return b.scrollTop; }); S.drawing = true; drawItems(); drawRest(); drawStores(); S.drawing = false;
    Array.prototype.forEach.call(document.querySelectorAll(".rng-by-box"), function (b, i) { b.scrollTop = top[i]; });
    if (!label || document.activeElement === at) return; var to = Array.prototype.filter.call(document.querySelectorAll("input"), function (i) { return i.getAttribute("aria-label") === label; })[0]; if (!to) return; to.focus(); if (half != null) to.value = half; else if (to.type === "number") to.select();
  }

  /* ── the whole page ── */
  function draw() {
    var d = S.doc; show("new", !d); show("title-f", !!d); show("by-f", true); $("by").disabled = !!d && !can(); if (!d) return; $("by").value = d.share_by; $("title").value = d.allocation_title; $("title").disabled = !can();
    show("again", !!d.draft); $("again").disabled = !can(); $("again").textContent = d.worked ? "Work it out again" : "Work it out"; show("send", !!d.draft); $("send").disabled = !can() || !d.worked; show("items-card", S.items.length > 0); told(); drawItems(); drawRest(); drawStores(); who();
  }
  function told() {
    var d = S.doc, box_ = put($("told")); box_.appendChild(make("p", "", "From " + d.warehouse + (d.receipt ? ", receipt " + d.receipt : "") + "." + (d.draft ? "" : d.drafted ? " " + d.how_far : d.sent ? " Its transfers are being drafted, usually within five minutes." : d.state === "Canceled" ? " It was canceled." : " It stands at " + d.state + ": the next step is under Actions, on the record, under Store allocation in the menu.") + (d.rest_on && (!d.draft || heldBack() > 0) ? " What stays at the warehouse goes out on " + said(d.rest_on) + "." : "")));
    (d.shared_again + "\n" + d.needs_look).split("\n").filter(Boolean).forEach(function (w) { var p = make("p", "rng-warn", w); p.dir = "auto"; box_.appendChild(p); });
    if (d.draft) box_.appendChild(make("p", "ivn-help", "Not needed? Open it under Store allocation, in the menu, and take Cancel under Actions."));
    if (d.transfers.length) {
      var t = make("table", "rng-by"), h = make("tr"), b = make("div", "rng-by-box"); [["Store"], ["Transfer"], ["Drafted", 1], ["Moved", 1], ["What became of it"]].forEach(function (x) { h.appendChild(make("th", x[1] ? "is-num" : "", x[0])); }); t.appendChild(h);
      d.transfers.slice().sort(function (a, b) { return (b[4] === "Drafted") - (a[4] === "Drafted"); }).forEach(function (r) { var tr = make("tr"); tr.appendChild(storeCell(r[0])); tr.appendChild(make("td", "", r[1])); tr.appendChild(make("td", "is-num", n(r[2]))); tr.appendChild(make("td", "is-num", r[3] ? n(r[3]) : "")); tr.appendChild(make("td", "", r[4])); t.appendChild(tr); }); b.appendChild(t); box_.appendChild(b);
      box_.appendChild(make("p", "ivn-help", "The warehouse submits each transfer, under Stock Entry. To cancel, open this under Store allocation, in the menu, and take Cancel under Actions: the drafts go."));
    }
    show("told", true);
  }
  function send() {
    var name = S.doc.name; $("send").disabled = $("again").disabled = true; $("send").textContent = "Reading the stock again…"; S.held = "";
    S.saving.then(function () {
      if (S.held) { $("send").textContent = "Send to the warehouse"; draw(); note(S.held + " Nothing was sent: look, then press again.", true); return null; }      /* a figure typed just now was not saved, or not as typed */
      return post("out_send", { name: name, title: $("title").value.trim() }); }).then(function (a) {
      if (!a) return; $("send").textContent = "Send to the warehouse"; load(name, a.state === "ok" ? null : function () { note(a.why || "It was not sent. Try again.", true); });
      if (a.state === "ok") tell(a.sent ? "Sent to the warehouse" : a.waits ? "It waits for the next step" : "Not sent yet", [a.said, a.look.length ? a.look : null, a.sent ? "Nothing leaves the warehouse until somebody there submits its transfers." : ""]);
    });
  }

  function opened(a) {
    if (a.state !== "ok") { note(a.why || (a.state === "late" ? "This page was open for a long time. Open Send to stores again." : "Open Send to stores in iVendNext Desk, on Planning."), a.state !== "late"); return; }
    if (a.theme) ivnKit.applyTheme(a.theme); ivnKit.applyDir(a.lang); if (a.elsewhere) { note(a.elsewhere); return; }
    S.t = a.t; S.today = a.today; S.open = a.open; a.warehouses.forEach(function (w) { $("place").appendChild(option(w[0], w[0] + (w[1] ? " (a store)" : ""))); });
    var kept = ""; try { kept = window.localStorage.getItem("rng:place") || ""; } catch (e) { kept = ""; } if (a.warehouses.some(function (w) { return w[0] === kept; })) $("place").value = kept;
    $("group").appendChild(option("", "Pick an item group")); a.groups.forEach(function (g) { $("group").appendChild(option(g[0], new Array(g[1] + 1).join("\u00a0\u00a0") + g[0])); });
    show("pickers", true); list(); start();
  }
  function wire() {
    var hash = window.location.hash || "", ctx = hash.indexOf("#ctx=") === 0 ? hash.slice(5) : ""; if (window.history.replaceState) window.history.replaceState(null, "", window.location.pathname);
    $("which").addEventListener("change", function () { S.stores = {}; if (this.value) { show("new", false); note("Opening…"); load(this.value); } else { S.job += 1; note(""); start(); } });
    $("place").addEventListener("change", function () { try { window.localStorage.setItem("rng:place", this.value); } catch (e) { /* a private window keeps nothing */ } pickFrom(S.from); });
    $("from-receipt").addEventListener("click", function () { pickFrom("receipt"); }); $("from-here").addEventListener("click", function () { pickFrom("here"); });
    $("receipt").addEventListener("change", goods); $("group").addEventListener("change", goods); $("goods-q").addEventListener("input", drawGoods); $("make").addEventListener("click", begin);
    $("title").addEventListener("change", function () { var name = S.doc.name, t = this.value.trim(); if (t) inTurn(function () { return post("out_set", { name: name, items: [], title: t }).then(function (a) { if (a.state !== "ok") note(a.why || "The name was not saved. Type it again.", true); else if (S.doc && S.doc.name === name) { S.doc.allocation_title = t; S.open.forEach(function (o) { if (o[0] === name) o[1] = t; }); list(); } }); }); });
    $("rest").addEventListener("change", function () { setRest(this.value); }); $("who-copy").addEventListener("click", copyWho); $("who-list").addEventListener("click", copyList); $("by").addEventListener("change", function () { if (S.doc) again(); }); $("again").addEventListener("click", again); $("send").addEventListener("click", send); $("size").addEventListener("change", function () { S.size = this.value; drawStores(); });
    if (!ctx) { note("Open Send to stores in iVendNext Desk, on Planning."); return; }
    note("Opening…"); post("open", { ctx: ctx }).then(function (a) { note(""); opened(a); });
  }
  function again() { var by = $("by").value; S.saving.then(function () { work(S.doc.name, by); }); }
  wire();
})();
