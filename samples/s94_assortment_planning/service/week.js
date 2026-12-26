/* S94 — the view *By week* of the page *Open to buy*. budget.js makes it with its own small tools (P) and calls read, draw and clear. It works nothing out: every figure, every sum and every
   sentence comes from the server. Two tables: the categories and the stores of one week, or the last four, where a press on a category lists its stores and a press on a store its categories; and
   one category week by week. */
window.rngWeek = function (P) {
  "use strict";
  var $ = P.$, make = P.make, clear = P.clear, show = P.show, n = P.n, head = P.head, link = P.link, day = P.day, option = P.option;
  var NET = 0, UNITS = 1, WAS = 2, WAS_UNITS = 3, SAME = 4;      /* a cell, as the server lists it; then of a category: */
  var COST = 5, PLAN = 6, STOCK = 7, STOCK_UNITS = 8, CAME = 9, CAME_UNITS = 10, ALL_PLAN = 11, ALL_COST = 12;
  var ASKED = 5, SOLD = 6, HELD = 7, HELD_UNITS = 8, COMPARED = 9;      /* and of a store */
  var W = { data: null, by: "categories", at: null, trail: [], rows: null, open: {}, span: "-1", cat: "", from: null, to: null, job: 0 };

  function week(k) { return W.data.weeks.filter(function (w) { return w[0] === k; })[0]; }
  function called(k) { var w = week(k); return (k === 0 ? "This week, from " : "Week of ") + day(w[1]); }
  function span() { var s = W.data.span, four = s[0] !== s[1]; return four ? "The four weeks from " + day(week(s[0])[1]) + " to " + day(week(s[1])[2]) : "The week from " + day(week(s[0])[1]) + " to " + day(week(s[0])[2]); }
  function money() { return P.money() || "the company's money"; }
  function sub(td, words, cls) { if (words) td.appendChild(make("div", "rng-sub" + (cls ? " " + cls : ""), words)); return td; }
  function num(v, words, cls) { var td = make("td", "is-num" + (cls ? " " + cls : ""), v == null ? "–" : n(v)); return sub(td, words); }
  function moved(p) { return p == null ? "" : (p > 0 ? "+" : "") + p.toLocaleString("en-US", { maximumFractionDigits: 1 }) + "%"; }
  function change(p) { return make("td", "is-num" + (p != null && p < 0 ? " rng-otb-over" : ""), p == null ? "–" : moved(p)); }

  /* ── what is read ── */
  function about(more) { var b = { company: $("company").value, span: W.span, category: W.cat }; var days = W.from == null && kept(); if (W.from != null) { b.from_week = W.from; b.to_week = W.to; } else if (days) { b.from_day = days[0]; b.to_day = days[1]; } for (var k in more) b[k] = more[k]; return b; }
  function read(fresh, again) {      /* again: another week, category or season of what is on the screen: orders are not read anew */
    var job = ++W.job; P.reading(again ? "Working it out…" : "Reading sales, stock and orders. The first time in a day this can take a minute…");
    return P.post("otb_week", about(fresh ? { fresh: 1 } : again ? { again: 1 } : {})).then(function (a) {
      if (job !== W.job || !P.on()) return; P.done();
      if (a.state !== "ok") { P.note((a.why || "It could not be read. Try again.") + (W.data ? " The figures are those of the last reading." : ""), true); told(); return; }
      P.note(""); W.data = a; W.cat = a.category; W.from = a.season[0]; W.to = a.season[1]; draw(); toNow(); if (W.at) where();
    });
  }
  function told() { $("read").textContent = W.data ? "Sales and stock read " + P.when(W.data.sales_at) + "; orders " + P.when(W.data.read_at) + "." : ""; }
  function both(at) { return at.category != null && at.store != null; }
  function where() {      /* the stores of a category, the categories of a store, or, of the two together, the styles and sizes */
    var at = W.at, body = both(at) ? { category: at.category, store: at.store } : at.category != null ? { category: at.category } : { store: at.store, category: "" }; W.rows = null; drawWhere();
    P.post("otb_where", about(body)).then(function (a) {
      if (W.at !== at || !P.on()) return; if (a.state !== "ok") { P.note(a.why || "It could not be read. Try again.", true); W.at = null; drawWhere(); return; }
      W.rows = both(at) ? a.styles : at.category != null ? a.stores : a.rows; W.said = (a.said || "") + (a.late ? " " + a.late : ""); W.pace = a.pace; W.open = {}; drawWhere();
    });
  }
  function look(at) { $("q").value = ""; if (W.at) W.trail.push(W.at); W.at = at; if (at.category != null && at.category !== W.cat) { W.cat = at.category; W.rows = null; drawWhere(); read(false, true); } else where(); }      /* what she searched for was in the list she leaves */

  /* ── the categories and the stores of the weeks looked at ── */
  function asked(td, plan, got, words) {      /* against what the plan asks: behind in orange */
    if (plan == null) { td.textContent = "–"; return td; } var by = got - plan; td.textContent = Math.round(by) ? n(Math.abs(by)) + (by < 0 ? " behind" : " ahead") : "On it"; if (Math.round(by) < 0) td.className += " rng-otb-over"; return sub(td, words);
  }
  function worst(rows, asks) {      /* of those side by side, the one furthest behind the plan stands first, with what is under it; with no plan, the one that lost most on last year; one with nothing to compare last */
    var blocks = [], by = function (c) { if (c && asks) return c[ASKED] != null ? [0, c[SOLD] - c[ASKED]] : c[SAME] != null ? [1, c[NET] - c[WAS]] : [2, -c[NET]]; var some = c && c.length > ALL_PLAN, plan = c && (some ? c[ALL_PLAN] : c[PLAN]); return !c ? [3, 0] : plan != null ? [0, (some ? c[ALL_COST] : c[COST]) - plan] : c[SAME] != null ? [1, c[NET] - c[WAS]] : [2, -c[NET]]; };
    var least = rows.reduce(function (a, r) { return Math.min(a, r[1]); }, 99); rows.forEach(function (r) { if (r[1] === least || !blocks.length) blocks.push([]); blocks[blocks.length - 1].push(r); });
    return blocks.map(function (b, i) { return [by(asks ? asks[b[0][0]] : b[0][2]), i, b]; }).sort(function (a, b) { return a[0][0] - b[0][0] || a[0][1] - b[0][1] || a[1] - b[1]; }).reduce(function (a, x) { return a.concat([x[2][0]], x[2].length > 1 ? worst(x[2].slice(1), asks) : []); }, []);
  }
  function categories(rows) {
    var d = W.data, heads = clear($("week-heads")), body = clear($("week-rows")), foot = clear($("week-total")), plans = d.plans;
    head(heads, "Category"); head(heads, "Sales", true, "units"); head(heads, "Last year", true, "units"); head(heads, "Same stores", true, "on last year"); if (plans) head(heads, "Against the plan", true, "at cost"); head(heads, "Stock at the end", true, "at cost, units"); head(heads, "Arrived", true, "at cost, units");
    var plan = function (planned, cost) { return asked(make("td", "is-num"), planned, cost, planned == null ? "" : n(cost) + " of " + n(planned)); };
    var line = function (c, first, tr) { tr.appendChild(first); tr.appendChild(num(c[NET], n(c[UNITS]))); tr.appendChild(num(c[WAS], c[WAS_UNITS] == null ? "" : n(c[WAS_UNITS]))); tr.appendChild(change(c[SAME])); if (plans) { var some = c.length > ALL_PLAN, td = some ? plan(c[ALL_PLAN], c[ALL_COST]) : plan(c[PLAN], c[COST]); if (some && Math.round(c[ALL_COST]) !== Math.round(c[COST])) sub(td, "in what is planned"); tr.appendChild(td); } tr.appendChild(num(c[STOCK], n(c[STOCK_UNITS]))); tr.appendChild(num(c[CAME], n(c[CAME_UNITS]))); };
    rows.forEach(function (r) { if (!r[2]) return; var tr = make("tr"); line(r[2], P.name(r, function () { look({ category: r[0] }); }, "Show the stores of " + r[0]), tr); body.appendChild(mark(tr, r[0], r[2], r[1])); });
    if (!rows.some(function (r) { return r[2]; })) none(body, heads, $("q").value.trim() ? "No category here is called that." : "Nothing was sold, held or received in these weeks.");
    if (d.total) line(d.total, make("th", "", "All categories"), mark(foot, "All categories", d.total));
  }
  /* the table as a spreadsheet wants it: a figure a cell, in figures alone */
  function lines(trs) {      /* of these rows of the table; a category stands in under its department */
    if (W.at && both(W.at)) return [["Style: " + $("week-h").textContent.replace(", style by style", "") + ", " + when_(), "Sales", "Units", "Last year", "Units last year", "Against last year", "Units in stock now", "None left of"]].concat(trs.map(function (tr) { return tr.rngLine; }));
    var at = W.at, byStore = at ? at.category != null : W.by === "stores", costs = !byStore && !at, round = function (v) { return v == null ? "" : Math.round(v * 10) / 10; }, plans = trs.some(function (tr) { return tr.rngCell[costs ? PLAN : ASKED] != null; });
    var top = [(!at ? byStore ? "All stores" : "All categories" : byStore ? "Stores of " + at.category : "Categories at " + at.store) + ", " + when_(), "Sales", "Units", "Last year", "Units last year", costs ? "Same stores, %" : "Change, %"].concat(plans ? [costs ? "Planned, at cost" : "Asked by the plan", costs ? "Cost of sales" : "Sold of that", "Behind (-) or ahead"] : [], costs ? ["Stock at the end, at cost", "Units in stock", "Arrived, at cost", "Units arrived"] : ["Stock now, at cost", "Units in stock"]);
    return [top].concat(trs.map(function (tr) {
      var c = tr.rngCell, p = !costs ? [c[ASKED], c[SOLD]] : c.length > ALL_PLAN ? [c[ALL_PLAN], c[ALL_COST]] : [c[PLAN], c[COST]], none_ = p[0] == null, step = new Array(Math.max(0, (tr.rngDepth || 1) - 1) * 2 + 1).join(" ");
      return [step + (tr.rngName || "No store named")].concat([c[NET], c[UNITS], c[WAS], c[WAS_UNITS], c[SAME]].map(round), plans ? [round(p[0]), none_ ? "" : round(p[1]), none_ ? "" : round(p[1] - p[0])] : [], (costs ? [c[STOCK], c[STOCK_UNITS], c[CAME], c[CAME_UNITS]] : [c[HELD], c[HELD_UNITS]]).map(round));
    }));
  }
  function when_() { return span().replace("The week", "week").replace("The four", "four"); }      /* a table in a mail says of what it is, and of when */
  function mark(tr, name, cell, depth) { tr.rngName = name; tr.rngCell = cell; tr.rngDepth = depth; return tr; }      /* what a row says, for a copy */
  function trs() { return Array.prototype.filter.call($("week-rows").children, function (tr) { return tr.rngName != null; }); }
  function copyAll() {
    window.rngCopy(lines(trs().concat($("week-total").children.length ? [$("week-total")] : [])));      /* the total too, so that nobody adds a department to its own categories */
  }
  function copied(e) {      /* rows she selected herself land in their columns too */
    var s = window.getSelection && window.getSelection(); if (!s || !s.containsNode || !e.clipboardData) return; var some = trs().filter(function (tr) { return s.containsNode(tr, true); }); if (some.length < 2) return;
    e.clipboardData.setData("text/plain", lines(some).map(function (r) { return r.join("\t"); }).join("\n")); e.preventDefault();
  }
  function none(body, heads, words) { var tr = make("tr"), td = make("td", "ivn-muted", words); td.colSpan = heads.children.length; tr.appendChild(td); body.appendChild(tr); }
  function stores(rows) {
    var heads = clear($("week-heads")), body = clear($("week-rows")), plans = rows.some(function (r) { return r[1][ASKED] != null; }), q = $("q").value.trim().toLowerCase(); clear($("week-total"));
    head(heads, "Store"); head(heads, "Sales", true, "units"); head(heads, "Last year", true, "units"); head(heads, "Change", true); if (plans) head(heads, "Against the plan", true, "at selling price"); head(heads, "Stock now", true, "at cost, units");
    rows.forEach(function (r) {
      var c = r[1], tr = make("tr"), td = make("td", "rng-otb-name"), s = r[0] ? link(r[0], function () { look(W.at ? { store: r[0], category: W.at.category } : { store: r[0] }); }, W.at ? "Show the styles of " + W.at.category + " at " + r[0] : "Show the categories of " + r[0]) : make("span", "ivn-muted", "No store named on the invoice"); if (q && r[0].toLowerCase().indexOf(q) < 0) return;
      s.dir = "auto"; td.appendChild(s); compared(td, c); tr.appendChild(td); figures(tr, c, plans); body.appendChild(mark(tr, r[0], c));
    });
    if (!q && rows.length > 1) {      /* the chain at the same prices as its stores: what they sold, and what the plan asks of those it can ask */
      var all = rows.reduce(function (a, r) { r[1].forEach(function (v, i) { if (v != null && i !== SAME) a[i] = (a[i] || 0) + v; }); return a; }, []), of = W.at ? W.data.rows.filter(function (r) { return r[0] === W.at.category; })[0] : null, tr = $("week-total");
      /* the chain's change is of the stores that sold in both years */
      all[SAME] = W.at ? of && of[2] ? of[2][SAME] : null : W.data.total ? W.data.total[SAME] : null; if (all[ASKED] === undefined) all[ASKED] = null; mark(tr, "All stores", all).appendChild(make("th", "", "All stores")); figures(tr, all, plans); if (all[SAME] != null) sub(tr.children[3], "same stores");
    }
    if (!body.children.length) none(body, heads, q ? "No store is called that." : "Nothing was sold in these weeks, this year or last.");
  }
  function first(rows) { return (rows || []).some(function (r) { return r[1][ASKED] != null || r[1][SAME] != null; }) ? "The store furthest behind stands first." : "The store that sold most stands first."; }
  function compared(td, c) { var all = W.data.span[1] - W.data.span[0] + 1; if (!c[COMPARED]) sub(td, c[WAS] ? "Sold nothing in these weeks: not compared" : "No sales here in these weeks last year: not compared", "rng-out-sub"); else if (c[COMPARED] < all) sub(td, "Compared over " + c[COMPARED] + " of the " + all + " weeks: it sold nothing in the others, this year or last", "rng-out-sub"); }
  function figures(tr, c, plans) {
    tr.appendChild(num(c[NET], n(c[UNITS]))); tr.appendChild(num(c[WAS], n(c[WAS_UNITS]))); tr.appendChild(change(c[SAME]));
    if (plans) tr.appendChild(asked(make("td", "is-num"), c[ASKED], c[SOLD], c[ASKED] == null ? "" : n(c[SOLD]) + " of " + n(c[ASKED]) + " asked")); tr.appendChild(num(c[HELD], n(c[HELD_UNITS])));
  }
  function ofStore(rows) {      /* one store's categories: the first level, and what is opened */
    var heads = clear($("week-heads")), body = clear($("week-rows")), by = {}, plans = rows.some(function (r) { return r[2][ASKED] != null; }); clear($("week-total")); rows.forEach(function (r) { by[r[0]] = r; });
    head(heads, "Category"); head(heads, "Sales", true, "units"); head(heads, "Last year", true, "units"); head(heads, "Change", true); if (plans) head(heads, "Against the plan", true, "at selling price"); head(heads, "Stock now", true, "at cost, units");
    var cells = {}; rows.forEach(function (r) { cells[r[0]] = r[2]; });
    worst(P.listed(W.data.rows, function (r) { return !!by[r[0]] && by[r[0]][2][ASKED] != null; }), cells).forEach(function (r) { var x = by[r[0]]; if (!x) return; var tr = make("tr"), td = P.name(r, function () { look({ category: r[0], store: W.at.store }); }, "Show the styles of " + r[0] + " at " + W.at.store); if (!x[2][COMPARED]) compared(td, x[2]); tr.appendChild(td); figures(tr, x[2], plans); body.appendChild(mark(tr, r[0], x[2], r[1])); });
    if (!body.children.length) none(body, heads, $("q").value.trim() ? "No category here is called that." : "This store sold nothing in these weeks, this year or last.");
  }
  /* one category at one store: its styles, the one that lost most on last year first, and under each its sizes */
  function styles(rows) {
    var heads = clear($("week-heads")), body = clear($("week-rows")), foot = clear($("week-total")), q = $("q").value.trim().toLowerCase();
    head(heads, "Style"); head(heads, "Sales", true, "units"); head(heads, "Last year", true, "units"); head(heads, "Against last year", true); head(heads, "In stock now", true, "units"); head(heads, "None left of");
    var line = function (tr, first, words, c, out) {
      var by = c[0] - c[2]; tr.appendChild(first); tr.appendChild(num(c[0], n(c[1]))); tr.appendChild(num(c[2], n(c[3]))); tr.appendChild(make("td", "is-num" + (Math.round(by) < 0 ? " rng-otb-over" : ""), Math.round(by) ? n(Math.abs(by)) + (by < 0 ? " less" : " more") : "The same"));
      tr.appendChild(num(c[4])); var td = make("td", "rng-out-why" + (out ? " rng-otb-over" : ""), out); td.dir = "auto"; tr.appendChild(td); tr.rngLine = [words, c[0], c[1], c[2], c[3], by, c[4], out]; tr.rngName = words; return tr;
    };
    rows.forEach(function (r) {
      if (q && r[1].toLowerCase().indexOf(q) < 0) return; var td = make("td", "rng-otb-name"), on = !!W.open[r[0]], b, w; 
      if (r[4].length) { b = link(on ? "−" : "+", function () { W.open[r[0]] = !on; drawWhere(); }, (on ? "Close the sizes of " : "Show the sizes of ") + r[1]); b.className += " rng-otb-tick"; b.setAttribute("aria-expanded", on ? "true" : "false"); td.appendChild(b); }
      w = make("span", "", r[1]); w.dir = "auto"; td.appendChild(w); sub(td, r[5], "rng-out-sub"); body.appendChild(line(make("tr"), td, r[1], r[2], r[3]));
      if (on) r[4].forEach(function (s) { var x = make("td", "rng-otb-name rng-in-1", s[0]); x.dir = "auto"; body.appendChild(line(make("tr"), x, "  " + s[0], s[1], s[1][4] > 0 ? "" : "None left")); });
    });
    if (!body.children.length) none(body, heads, q ? "No style here is called that." : "None of it was sold or held here in these weeks, this year or last.");
    else if (!q) { var all = rows.reduce(function (a, r) { return a.map(function (v, i) { return v + r[2][i]; }); }, [0, 0, 0, 0, 0]); line(foot, make("th", "", "All styles"), "All styles", all, ""); }
  }
  function drawWhere() {
    var d = W.data; if (!d) return; var at = W.at, seen = at ? W.rows : d.stores, asks = (seen || []).some(function (r) { return r[r.length - 1][ASKED] != null; }), list = clear($("week-span"));
    list.appendChild(option("-1", "Last week, from " + day(week(-1)[1]))); list.appendChild(option("4", "The last four weeks")); for (var k = -2; k >= d.weeks[0][0]; k -= 1) list.appendChild(option(String(k), "Week of " + day(week(k)[1]))); list.value = W.span;
    $("by-categories").setAttribute("aria-pressed", !at && W.by === "categories" ? "true" : "false"); $("by-stores").setAttribute("aria-pressed", !at && W.by === "stores" ? "true" : "false");
    $("week-h").textContent = !at ? span() : both(at) ? at.category + " at " + at.store + ", style by style" : at.category != null ? at.category + ", store by store" : at.store + ", category by category"; show("week-back", !!at);
    var every = clear($("week-every")); if (at && both(at)) every.appendChild(link("See " + at.category + " in every store", function () { look({ category: at.category }); }));
    if (at && both(at) && W.rows) { $("week-how").textContent = span() + ". " + W.said + " Sales are at selling price, before tax, in " + money() + ". The style that lost most on last year stands first; press + for its sizes. Stock is as it is now."; styles(W.rows); return; }
    $("week-how").textContent = at && !W.rows ? "Reading…" : (at ? span() + ". " : "") + (at && at.category != null ? first(W.rows) + (W.pace != null ? " Of the stores that sold last year too, this plan asks for " + (Math.round((W.pace - 1) * 1000) ? moved((W.pace - 1) * 100) + " on last year" : "the same as last year") + ", so that is asked of each." : "") + " Press a store to see its styles and sizes."
      : at ? "The department furthest behind stands first. Press a category to see the styles and sizes behind it." : W.by === "stores" ? first(d.stores) + " Press one to see which of its categories it is." : (d.plans ? "The department furthest behind the plan stands first. " : "") + "Press a category to see its stores.") + " Sales are at selling price, before tax, in " + money() + (at || W.by === "stores" ? (asks ? ", and so is what the plan asks." : ".") : (d.plans ? "; the plan and the stock are at cost." : "; the stock is at cost.")) + (!d.plans && d.some_plan ? " Not all of these days have a plan, so nothing is set against one." : d.plans && !asks && (at || W.by === "stores") ? d.span[0] < -5 ? " What the plan asks of a store can be shown for the last five weeks." : "" : "");
    if (at && !W.rows) { clear($("week-heads")); clear($("week-rows")); clear($("week-total")); return; }
    if (at) { if (at.category != null) stores(W.rows); else ofStore(W.rows); } else if (W.by === "stores") stores(d.stores); else categories(worst(P.listed(d.rows, function (r) { return r[2] && r[2][PLAN] != null; })));
  }

  /* ── one category week by week ── */
  function drawSheet() {
    var d = W.data, heads = clear($("weeks-heads")), body = clear($("weeks-rows")), a = clear($("season-from")), b = clear($("season-to")), said = clear($("weeks-said")), plans = d.sheet.some(function (r) { return r[6] != null; });
    d.weeks.forEach(function (w) { if (w[0] <= 0) a.appendChild(option(String(w[0]), day(w[1]))); if (w[0] >= W.from) b.appendChild(option(String(w[0]), day(w[2]))); }); if (W.from > 0) a.appendChild(option(String(W.from), day(week(W.from)[1]))); a.value = String(W.from); b.value = String(W.to);
    $("weeks-h").textContent = d.category ? d.category + ", week by week" : "Week by week"; d.said.forEach(function (w) { var p = make("p", "", w); p.dir = "auto"; said.appendChild(p); });
    head(heads, "Week"); head(heads, "Sales", true, "units"); head(heads, "Last year", true, "units"); head(heads, "Cost of sales", true); if (plans) head(heads, "Planned", true, "at cost"); head(heads, "Stock at its end", true, "at cost, units"); head(heads, "Arrived", true, "at cost, units"); head(heads, "Still to come", true, "at cost, units");
    d.sheet.forEach(function (r) {
      var k = r[0], tr = make("tr", !k ? "is-now" : ""), td = make("td"); td.appendChild(k < 0 ? link(day(week(k)[1]), function () { W.span = String(k); top(); var card = $("week-card"); if (card.scrollIntoView) card.scrollIntoView(); read(false, true); }, "Show the stores and categories of the week of " + day(week(k)[1])) : make("span", "", day(week(k)[1]))); if (!k) sub(td, "this week so far"); tr.appendChild(td);
      [[1, 2], [3, 4], [5], [6], [7, 8], [9, 10], [11, 12]].forEach(function (c) { if (c[0] === 6 && !plans) return; var v = r[c[0]]; tr.appendChild(v == null ? make("td", "is-num", k > 0 && (c[0] === 1 || c[0] === 5 || c[0] === 7 || c[0] === 9) ? "" : k < 0 && c[0] === 11 ? "" : "–") : num(v, c[1] ? n(r[c[1]]) : "")); }); body.appendChild(tr);
    });
  }
  function toNow() {      /* a season of 26 weeks opens on the last three and this one */
    var rows = $("weeks-rows").children, box = $("weeks-rows").parentNode, at = W.data.sheet.map(function (r) { return r[0]; }).indexOf(-3); box = box && box.parentNode; if (box && at > 0) box.scrollTop = rows[at].offsetTop - rows[0].offsetTop;
  }
  function draw() { if (!W.data) return; show("week-card", true); show("weeks-card", !!W.data.category); show("week-since", !!W.data.since); $("week-since").textContent = W.data.since; told(); drawWhere(); if (W.data.category) drawSheet(); }
  function top(by) { W.by = by || W.by; W.at = null; W.trail = []; }
  function back() { $("q").value = ""; W.at = W.trail.pop() || null; if (W.at) where(); else drawWhere(); }      /* the list before, one press at a time */
  function kept() { try { return JSON.parse(window.localStorage.getItem("rng:season") || "null"); } catch (e) { return null; } }
  function season(from, to) {      /* hers until she picks another: its days are kept, since the weeks move on */
    W.from = from; W.to = Math.max(from, to); try { window.localStorage.setItem("rng:season", JSON.stringify([week(W.from)[1], week(W.to)[2]])); } catch (e) { /* a private window keeps nothing */ } read(false, true);
  }
  function clearAll() { W.data = null; top(); W.rows = null; W.cat = ""; }
  function wire() {
    $("week-span").addEventListener("change", function () { W.span = this.value; read(false, true); }); $("week-back").addEventListener("click", back);
    $("week-copy").addEventListener("click", copyAll); $("week-card").addEventListener("copy", copied);
    $("by-categories").addEventListener("click", function () { top("categories"); drawWhere(); }); $("by-stores").addEventListener("click", function () { top("stores"); drawWhere(); });
    $("season-from").addEventListener("change", function () { season(Number(this.value), W.to); }); $("season-to").addEventListener("change", function () { season(W.from, Number(this.value)); });
  }
  wire();
  return { read: read, draw: draw, clear: clearAll, has: function () { return !!W.data; } };
};
