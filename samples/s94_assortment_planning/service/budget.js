/* S94 — the page *Open to buy*. It holds no secret: Desk opens it with a signed context in the address's fragment (#ctx=…), sent once to the page's own
   server, which answers with a session kept in memory. It works nothing out: every figure and every sum comes from the server. A budget is saved as it is typed.
   Three views: *Open to buy*; *Make the budget*, where planned sales are filled or typed and the planned intake that follows is used as the budget; and *By week*, in week.js. */
(function () {
  "use strict";
  var BUDGET = 0, ARRIVED = 1, COMES = 2, LATE = 3, OPEN = 4, PLANNED = 5, AFTER = 6, INNER = 7, STANDS = 8, WAS_FIRST = 9, STILL = 10;      /* a cell, as the server lists it */
  var P = { LAST: 0, SALES: 1, START: 2, WEEKS: 3, ENDS: 4, INTAKE: 5, BOUGHT: 6, SOLD: 7, BUDGET: 8, FIRST: 9, INNER: 10, INNER_IN: 11, WHY: 12, AHEAD: 13 };      /* a cell of the plan */
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var CARDS = ["season-card", "month-card", "make-card", "sheet-card", "week-card", "weeks-card"], week;      /* week: the view By week, in week.js */
  var $ = function (id) { return document.getElementById(id); };
  var S = { t: null, plans: false, data: null, shown: {}, at: "", job: 0, waits: 0, saving: Promise.resolve(), drawing: false, money: {}, view: "open", plan: null, cat: "", scope: "" };

  /* ── small things ── */
  function make(tag, cls, words) { var e = document.createElement(tag); if (cls) e.className = cls; if (words != null) e.textContent = String(words); return e; }
  function clear(el) { el.textContent = ""; return el; }
  function show(id, on) { $(id).hidden = !on; }
  function n(v) { return (Math.round(v || 0) || 0).toLocaleString("en-US"); }
  function exact(v) { return Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 }); }      /* a budget as it was typed, cents and all */
  function day(iso) { if (!iso) return ""; var p = iso.split("-"); return +p[2] + " " + MONTHS[+p[1] - 1] + " " + p[0]; }
  function option(value, words) { var o = make("option", "", words); o.value = value; return o; }
  function note(words, bad) { $("note").textContent = words || ""; show("note", !!words); $("note").className = (bad ? "ivn-banner" : "rng-info") + " rng-note"; }
  function head(tr, words, num, sub) { var th = make("th", num ? "is-num" : ""); th.scope = "col"; if (typeof words === "string") th.textContent = words; else th.appendChild(words); if (sub) th.appendChild(make("small", "", sub)); tr.appendChild(th); }
  function link(words, press, label) { var b = make("button", "ivn-btn rng-link", words); b.type = "button"; if (label) b.setAttribute("aria-label", label); b.addEventListener("click", press); return b; }
  function post(verb, body) {
    body.t = S.t;
    return fetch("/rng/api/" + verb, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), credentials: "omit", cache: "no-store" })
      .then(function (r) { return r.json(); }).catch(function () { return { state: "slow", why: "The app did not answer. Check the connection and try again." }; });
  }
  function about(more) { var b = { company: $("company").value, from: $("from").value, months: Number($("count").value) }; for (var k in more) b[k] = more[k]; return b; }

  /* ── what is read ── */
  function read(fresh) {
    if (S.view === "week") { week.read(fresh === true); return; }
    var job = ++S.job, make = S.view === "make"; $("read").textContent = make ? "Reading a year of sales. The first time in a day this can take a minute…" : "Reading orders and receipts…"; $("again").disabled = true;
    S.saving = S.saving.then(function () { return post(make ? "otb_plan" : "otb_read", about(make && fresh === true ? { fresh: 1 } : {})); }).then(function (a) {
      if (job !== S.job) return; $("again").disabled = false;
      if (a.state !== "ok") { note((a.why || "It could not be read. Try again.") + (shown() ? " The figures are those of the last reading." : ""), true); told(); return; }      /* the last good figures stay, with their own time */
      note(""); S.whose = $("company").value; if (make) { S.plan = a; redraw(); return; }
      S.data = a; if (!a.months.some(function (m) { return m[0] === S.at; })) S.at = (a.months.filter(function (m) { return m[2] === 0; })[0] || a.months[0])[0]; redraw();      /* what is being typed meanwhile stays */
    });
  }
  function shown() { return S.view === "make" ? S.plan : S.data; }
  function when(at) { return day(at.slice(0, 10)) + ", " + at.slice(11); }
  function told() { var a = shown(); $("read").textContent = !a ? "" : S.view === "make" ? "Sales and stock read " + when(a.sales_at) + "; orders " + when(a.read_at) + "." : "Orders and receipts read " + when(a.read_at) + "."; }

  /* ── which categories stand on the screen: the first level; what a person opened; what has a budget, with the categories it is in; what is searched for ── */
  function listed(rows, has_) {      /* rows, has_: another view's own, and which of them it has something for */
    var make = S.view === "make", q = $("q").value.trim().toLowerCase(), up = [], out = [], keep = {}, alive = {}; rows = rows || shown().rows;
    rows.forEach(function (r, i) {
      up.length = r[1]; r.up = up.slice(); up[r[1]] = i; r.kids = i + 1 < rows.length && rows[i + 1][1] > r[1];
      var has = has_ ? has_(r) : r[2].some(function (c) { return c && (make ? c[P.SALES] != null || c[P.BUDGET] != null : c[BUDGET] != null); }), parent = r.up[r.up.length - 1];
      r.found = !q || r[0].toLowerCase().indexOf(q) >= 0; if (q ? r.found : has || r[1] === 1 || r[1] > 1 && S.shown[rows[parent][0]] && keep[parent]) { keep[i] = 1; if (has || q) r.up.forEach(function (p) { if (rows[p][1] > 0) keep[p] = 1; }); }
      if (has) [i].concat(r.up).forEach(function (p) { alive[p] = 1; });
    });
    rows.forEach(function (r, i) { r.more = 0; var parent = r.up[r.up.length - 1]; if (parent != null && !alive[i]) rows[parent].more = 1; });      /* one that stands open by itself has nothing to open */
    rows.forEach(function (r, i) { if (keep[i]) out.push(r); }); return out;
  }
  function name(r, press, label) {
    var td = make("td", "rng-otb-name rng-in-" + Math.min(4, Math.max(0, r[1] - 1))), t = S.shown[r[0]];
    if (r.kids && r.more && r[1] > 0) { var b = link(t ? "−" : "+", function () { S.shown[r[0]] = !t; draw(); }, (t ? "Close " : "Open ") + r[0]); b.className += " rng-otb-tick"; b.setAttribute("aria-expanded", t ? "true" : "false"); td.appendChild(b); }
    if (press) { var w = link(r[0], press, label); w.dir = "auto"; td.appendChild(w); return td; }
    if (S.view === "make") { var c = link(r[0], function () { S.cat = r[0]; draw(); var card = $("sheet-card"); if (card.scrollIntoView) card.scrollIntoView({ block: "nearest" }); }, "Show " + r[0] + " month by month"); c.dir = "auto"; c.setAttribute("aria-pressed", r[0] === S.cat ? "true" : "false"); td.appendChild(c); return td; }
    var s = make("span", "", r[0]); s.dir = "auto"; td.appendChild(s); return td;
  }

  /* ── the season: a budget in each cell, and under it what is open ── */
  function box(r, m, i, rows, at) {
    var c = r[2][i], was = c && c[BUDGET] != null ? c[BUDGET] : "";
    return typed("Budget of " + r[0] + ", " + m[1], was, function (words) { save({ cells: [[r[0], m[0], words, was]] }); }, function (by) { return rows[at + by] && "Budget of " + rows[at + by][0] + ", " + m[1]; }, function (block) { save({ paste: pasted(block, rows, at, i) }); });
  }
  function pasted(block, rows, at, i) { return { rows: block, categories: rows.slice(at).map(function (x) { return x[0]; }), months: shown().months.slice(i).map(function (x) { return x[0]; }) }; }
  function typed(label, was, give, next, paste) {      /* a box: what is typed in it is given once; the arrows and Enter go to the one above or below; a block from a spreadsheet is taken whole */
    var b = make("input", "ivn-input rng-otb-in"); b.type = "text"; b.setAttribute("inputmode", "decimal"); b.setAttribute("aria-label", label); b.value = was === "" ? "" : exact(was); b.rngWas = b.value; b.autocomplete = "off";
    var go = function () { if (S.drawing || b.value.trim() === b.rngWas) return; b.rngWas = b.value; give(b.value.trim()); };
    b.addEventListener("change", go); b.addEventListener("blur", go);
    b.addEventListener("focus", function () { b.select(); b.rngNew = true; }); b.addEventListener("mouseup", function (e) { if (b.rngNew) e.preventDefault(); b.rngNew = false; });      /* what she types takes the place of what is there: 1500 over a 0 became 15000 */
    b.addEventListener("keydown", function (e) { if (e.key !== "Enter" && e.key !== "ArrowDown" && e.key !== "ArrowUp") return; e.preventDefault(); var to = next && boxOf(next(e.key === "ArrowUp" ? -1 : 1)); if (to) { to.focus(); to.select(); } else if (e.key === "Enter") b.blur(); });
    if (paste) b.addEventListener("paste", function (e) {
      var words = e.clipboardData && e.clipboardData.getData("text"); if (!words || !/[\t\n]/.test(words.replace(/\r?\n$/, ""))) return;      /* one figure goes into its box as typed */
      e.preventDefault(); paste(words.replace(/\r/g, "").replace(/\n$/, "").split("\n").map(function (x) { return x.split("\t"); }));
    });
    return b;
  }
  function boxOf(label) { return label ? Array.prototype.filter.call(document.querySelectorAll("input"), function (i) { return i.getAttribute("aria-label") === label; })[0] : null; }
  function under(c) {
    if (!c) return null; if (c[BUDGET] != null) {
      var d = make("div", "rng-sub" + (/ over$/.test(c[STANDS]) && !/left over$/.test(c[STANDS]) ? " rng-otb-over" : ""), c[STANDS]); if (!Math.round(c[PLANNED])) return d;      /* a buy that is approved and not ordered yet is spent all the same */
      var two = make("div"); two.appendChild(d); two.appendChild(make("div", "rng-sub" + (Math.round(c[AFTER]) < 0 ? " rng-otb-over" : ""), Math.round(c[AFTER]) < 0 ? n(-c[AFTER]) + " over with what is planned" : n(c[AFTER]) + " after what is planned")); return two;
    }
    var bought = c[ARRIVED] + c[COMES] + c[LATE]; return Math.round(bought) ? make("div", "rng-sub", n(bought) + " bought") : null;
  }
  function drawSeason(rows) {
    var d = S.data, heads = clear($("season-heads")), body = clear($("season")), foot = clear($("season-total")); head(heads, "Category");
    d.months.forEach(function (m) { var b = link(m[1], function () { S.at = m[0]; draw(); }, "Show " + m[1] + " figure by figure"); b.setAttribute("aria-pressed", m[0] === S.at ? "true" : "false"); head(heads, b, true, m[2] < 0 ? "is over" : m[2] === 0 ? "this month" : ""); }); head(heads, "All " + d.months.length + " months", true);
    rows.forEach(function (r, at) {
      var tr = make("tr"); tr.appendChild(name(r));
      d.months.forEach(function (m, i) { var td = make("td", "is-num" + (m[0] === S.at ? " is-at" : "")), c = r[2][i], u = under(c); if (S.plans) td.appendChild(box(r, m, i, rows, at)); else td.appendChild(make("div", "", c && c[BUDGET] != null ? exact(c[BUDGET]) : "–")); if (u) td.appendChild(u); tr.appendChild(td); });
      var sum = make("td", "is-num", r[3] == null ? "" : n(r[3])); if (r[3] != null && !r[2].some(function (c) { return c && c[BUDGET] != null; })) sum.appendChild(make("div", "rng-sub", "under it")); tr.appendChild(sum); body.appendChild(tr);
    });
    foot.appendChild(make("th", "", "All budgets")); d.totals.forEach(function (c, i) { var td = make("td", "is-num"), over = d.months[i][2] < 0; if (c) { td.appendChild(make("b", "", n(c[BUDGET]))); td.appendChild(make("div", "rng-sub" + (Math.round(c[OPEN]) < 0 ? " rng-otb-over" : ""), Math.round(c[OPEN]) < 0 ? n(-c[OPEN]) + " over" : n(c[OPEN]) + (over ? " left over" : " open"))); if (apart(c)) td.appendChild(make("div", "rng-sub rng-otb-why", n(c[STILL]) + " can still be bought")); } foot.appendChild(td); });
    foot.appendChild(make("td", "is-num", n(d.totals.reduce(function (a, c) { return a + (c ? c[BUDGET] : 0); }, 0))));
    $("how-to").textContent = (S.plans ? d.first ? "Type a budget in its cell, or paste a block from a spreadsheet, with its category names and its months. Empty a cell to take its budget away." : "Type the budget of a category for a month, or copy a block from your spreadsheet, with its category names and its months, and paste it here." : d.first ? "Budgets are typed by a planner or an approver." : "No budget is typed yet.") + " In " + (S.money[$("company").value] || "the company's money") + ", at cost.";
    var o = clear($("older")); show("older", !!d.older);
    if (d.older) { o.appendChild(document.createTextNode((d.older[0] === 1 ? "1 older order" : n(d.older[0]) + " older orders") + ", " + n(d.older[1]) + " still to come on " + (d.older[0] === 1 ? "it, is" : "them, are") + " not counted" + (d.first ? ", since " + (d.older[0] === 1 ? "it was" : "they were") + " due before your first budget" : "") + ". Close " + (d.older[0] === 1 ? "it if its" : "those whose") + " goods will not come. ")); o.appendChild(link("See " + (d.older[0] === 1 ? "it" : "them"), function () { lines("older", "", S.at, "Older orders, not counted"); })); }
  }

  function apart(c) { return c && c[STILL] != null && Math.round(c[STILL]) !== Math.round(c[OPEN]); }      /* a category bought over hides what the others have open */
  function whole(c) { return c ? c[BUDGET] != null ? c[BUDGET] : c[INNER] : null; }
  function copySeason() {      /* what she takes to the meeting: the budget, categories down and months across, added up; and under it what is open of it */
    var d = S.data, rows = listed(), money = S.money[$("company").value] || "", names = d.months.map(function (m) { return m[1]; }), all = "All " + d.months.length + " months", sum = function (list, now) { var some = list.filter(function (v, i) { return v != null && (!now || d.months[i][2] >= 0); }); return some.length ? some.reduce(function (a, b) { return a + b; }, 0) : null; };
    var called = function (r) { return new Array(Math.max(0, r[1] - 1) * 2 + 1).join(" ") + r[0]; }, line = function (words, list, now) { return [words].concat(list, [sum(list, now)]); }, has = rows.filter(function (r) { return r[3] != null; });
    var out = [["Budget, at cost" + (money ? ", " + money : "")].concat(names, [all])].concat(has.map(function (r) { return line(called(r), r[2].map(whole)); }), [line("All budgets", d.totals.map(function (c) { return c ? c[BUDGET] : null; }))]);
    var open = has.filter(function (r) { return r[2].some(function (c) { return c && c[AFTER] != null; }); });
    if (open.length) out = out.concat([[]], [["Open to buy, after what is planned (minus: over)"].concat(names, ["From this month on"])], open.map(function (r) { return line(called(r), r[2].map(function (c) { return c ? c[AFTER] : null; }), true); }), [line("All budgets", d.totals.map(function (c) { return c ? c[AFTER] : null; }), true), line("Can still be bought", d.totals.map(function (c) { return c ? c[STILL] : null; }), true)]);      /* what a month that is over left cannot be spent: it is in no sum */
    window.rngCopy(out);
  }
  function copyMonth() { window.rngCopy([[$("month-h").textContent].concat(S.cols.map(function (c) { return c[0]; }))].concat(S.rows.map(function (r) { return [new Array(Math.max(0, r[1] - 1) * 2 + 1).join(" ") + r[0]].concat(S.cols.map(function (k) { return r[2][S.i][k[1]]; })); }), S.data.totals[S.i] ? [["All budgets"].concat(S.cols.map(function (k) { return S.data.totals[S.i][k[1]]; }))] : [])); }

  /* ── one month, figure by figure ── */
  function drawMonth(rows) {
    var d = S.data, i = d.months.map(function (m) { return m[0]; }).indexOf(S.at), m = d.months[i], over = m[2] < 0, now = m[2] === 0, heads = clear($("month-heads")), body = clear($("month")), foot = clear($("month-total"));
    $("month-h").textContent = m[1]; var cols = [["Budget", BUDGET], ["Arrived", ARRIVED, "arrived"]]; if (!over) cols.push(["Still to come", COMES, "to_come"]); if (now) cols.push(["Late", LATE, "late"]); cols.push([over ? "Left over" : "Open", OPEN]); if (!over) cols.push(["Planned", PLANNED, "planned"], ["Open after what is planned", AFTER]);
    head(heads, "Category"); cols.forEach(function (c) { head(heads, c[0], true); });
    var any = rows.filter(function (r) { return r[2][i]; }); S.cols = cols; S.rows = any; S.i = i;      /* as it is copied */
    any.forEach(function (r) {
      var c = r[2][i], tr = make("tr"), td = name(r); if (c[WAS_FIRST] != null) td.appendChild(moved(c)); if (c[INNER] != null && c[BUDGET] != null) td.appendChild(make("div", "rng-sub rng-out-sub", "Counts the categories under it too; their own budgets add to " + n(c[INNER]) + ".")); else if (c[BUDGET] == null) td.appendChild(make("div", "rng-sub rng-out-sub", c[INNER] != null ? "No budget of its own; those under it add to " + n(c[INNER]) + "." : "No budget: not in the total.")); tr.appendChild(td);
      cols.forEach(function (k) {
        var v = c[k[1]], x = make("td", "is-num" + (k[1] === OPEN && v != null && Math.round(v) < 0 ? " rng-otb-over" : ""));
        if (v == null) x.textContent = "–"; else if (k[2] && Math.round(v)) x.appendChild(link(n(v), function () { lines(k[2], r[0], m[0], k[0] + ": " + r[0] + ", " + m[1]); }, k[0] + " of " + r[0] + ": " + n(v))); else x.textContent = n(v); tr.appendChild(x);
      }); body.appendChild(tr);
    });
    if (!any.length) { var e = make("tr"), t = make("td", "ivn-muted", "Nothing is budgeted, bought or planned for this month."); t.colSpan = cols.length + 1; e.appendChild(t); body.appendChild(e); }
    var total = d.totals[i]; show("month-total", !!total); if (total) { foot.appendChild(make("th", "", "All budgets")); cols.forEach(function (k) { var td = make("td", "is-num" + (k[1] === OPEN && Math.round(total[OPEN]) < 0 ? " rng-otb-over" : ""), n(total[k[1]])); if (k[1] === OPEN && apart(total)) td.appendChild(make("div", "rng-sub rng-otb-why", n(total[STILL]) + " can still be bought")); foot.appendChild(td); }); }
  }
  function moved(c) { var by = c[BUDGET] - c[WAS_FIRST]; return make("div", "rng-sub rng-out-sub", "First budget " + n(c[WAS_FIRST]) + ": " + n(Math.abs(by)) + (by < 0 ? " less" : " more") + " since."); }

  /* ── the budget made: planned sales in each cell, last year above what is to come in; and one category as a planner's sheet has it, month by month ── */
  function drawMake(rows) {
    var d = S.plan, heads = clear($("make-heads")), body = clear($("make")), foot = clear($("make-total")), scope = clear($("scope")); head(heads, "Planned sales, at cost"); d.months.forEach(function (m) { head(heads, m[1], true, m[2] ? "" : "this month"); });
    if (!rows.some(function (r) { return r[0] === S.cat; })) S.cat = rows.length ? rows[0][0] : "";
    var found = rows.filter(function (r) { return r.found; }).length; scope.appendChild(option("", found === 1 ? "The category shown" : "The " + n(found) + ($("q").value.trim() ? " categories found" : " categories shown"))); if (S.scope && S.scope.indexOf(UNDER) !== 0 && !rows.some(function (r) { return r[0] === S.scope; })) scope.appendChild(option(S.scope, S.scope)); rows.forEach(function (r) { scope.appendChild(option(r[0], r[0])); if (r[1] > 0 && beneath(r[0]).length) scope.appendChild(option(UNDER + r[0], r[0] + ": each category under it")); }); if (S.scope.indexOf(UNDER) === 0 && !rows.some(function (r) { return UNDER + r[0] === S.scope; })) S.scope = ""; scope.value = S.scope;
    rows.forEach(function (r, at) {
      var tr = make("tr"); tr.appendChild(name(r));
      d.months.forEach(function (m, i) {
        var c = r[2][i] || [], td = make("td", "is-num"), was = c[P.SALES] != null ? c[P.SALES] : "", label = function (x) { return "Planned sales of " + x[0] + ", " + m[1]; };
        if (S.plans) td.appendChild(typed(label(r), was, function (words) { save({ cells: [[r[0], m[0], "sales", words, was]] }); }, function (by) { return rows[at + by] && label(rows[at + by]); }, function (block) { save({ paste: pasted(block, rows, at, i) }); })); else td.appendChild(make("div", "", was === "" ? "–" : exact(was)));
        if (c[P.INNER] != null && c[P.SALES] != null && Math.abs(c[P.INNER] - c[P.SALES]) > Math.max(20, c[P.SALES] / 1000)) td.appendChild(make("div", "rng-sub", "under it " + n(c[P.INNER])));      /* each is a whole amount: a few apart is their rounding */
        if (c[P.LAST] != null) td.appendChild(make("div", "rng-sub", "last year " + n(c[P.LAST])));
        if (c[P.INTAKE] != null) td.appendChild(make("div", "rng-sub", n(c[P.INTAKE]) + " to come in")); tr.appendChild(td);
      }); body.appendChild(tr);
    });
    foot.appendChild(make("th", "", "All planned sales")); d.totals.forEach(function (t) { var td = make("td", "is-num"); if (t) { td.appendChild(make("b", "", n(t[0]))); if (t[1] != null) td.appendChild(make("div", "rng-sub", n(t[1]) + " to come in")); } foot.appendChild(td); });
    var o = $("make-older"); show("make-older", !!d.older); if (d.older) o.textContent = (d.older[0] === 1 ? "1 order" : n(d.older[0]) + " orders") + " more than two months overdue, with " + n(d.older[1]) + " still to come, " + (d.older[0] === 1 ? "is" : "are") + " not counted. Close " + (d.older[0] === 1 ? "it if its" : "those whose") + " goods will not come.";
    show("since", !!d.since); $("since").textContent = d.since; show("make-bar", S.plans);
    $("make-how").textContent = (S.plans ? "Fill planned sales from the same months last year, or type them, or paste a block from a spreadsheet. With no percentage, Fill sets the weeks alone; -100 plans nothing. What is to come in follows from them, your stock and the weeks to end with." : "Planned sales are typed by a planner or an approver.") + " In " + (S.money[$("company").value] || "the company's money") + ", at cost.";
  }
  function drawSheet(rows) {
    var d = S.plan, r = rows.filter(function (x) { return x[0] === S.cat; })[0], heads = clear($("sheet-heads")), body = clear($("sheet")); show("sheet-card", !!r); if (!r) return;
    $("sheet-h").textContent = r[0] + ", month by month"; head(heads, ""); d.months.forEach(function (m) { head(heads, m[1], true, m[2] ? "" : "this month"); });
    var some = r[2].some(function (c) { return c && (c[P.SALES] != null || c[P.WEEKS] != null); });
    var line = function (words, draw, cls) { var tr = make("tr", cls || ""), td = make("td", "", words); tr.appendChild(td); d.months.forEach(function (m, i) { var x = make("td", "is-num"), c = r[2][i] || []; draw(x, c, m, i); tr.appendChild(x); }); body.appendChild(tr); return tr; };
    var plain = function (k) { return function (td, c, m) { td.textContent = c[k] == null ? "–" : n(c[k]); }; };
    var block = function (cells, i) { save({ paste: pasted(cells, [r], 0, i) }); };
    var asked = function (what, k, words) { return function (td, c, m, i) { if (k === P.WEEKS && !m[2]) { td.textContent = "–"; return; } var was = c[k] != null ? c[k] : ""; if (S.plans) td.appendChild(typed(words + ", " + m[1], was, function (w) { save({ cells: [[r[0], m[0], what, w, was]] }); }, null, k === P.SALES && function (cells) { block(cells, i); })); else td.textContent = was === "" ? "–" : exact(was); }; };
    line("Last year, the same month", plain(P.LAST));
    line("Planned sales", function (td, c, m, i) { asked("sales", P.SALES, "Planned sales")(td, c, m, i); if (!m[2] && c[P.SOLD]) td.appendChild(make("div", "rng-sub", n(c[P.SOLD]) + " sold so far")); });
    line("Weeks of stock to end with", asked("weeks", P.WEEKS, "Weeks of stock to end with"));
    line("Stock to end with", function (td, c) { td.textContent = c[P.ENDS] == null ? "–" : n(c[P.ENDS]); if (c[P.AHEAD]) td.appendChild(make("div", "rng-sub rng-otb-why", c[P.AHEAD])); }); line("Less the stock at the start", plain(P.START));
    line("Planned intake", function (td, c, m) { td.textContent = c[P.INTAKE] == null ? "–" : n(c[P.INTAKE]); if (some && c[P.WHY] && (m[2] || c[P.SALES] == null)) td.appendChild(make("div", "rng-sub rng-otb-why", c[P.WHY])); }, "is-sum");
    line("Arrived or on order already", plain(P.BOUGHT));
    line("Budget", function (td, c, m) {
      td.appendChild(make("div", "", c[P.BUDGET] == null ? "–" : exact(c[P.BUDGET]))); if (c[P.INTAKE] == null || c[P.INTAKE] === c[P.BUDGET]) return;
      if (S.plans) td.appendChild(link("Use " + n(c[P.INTAKE]), function () { take([r[0]], [m[0]]); }, "Use " + n(c[P.INTAKE]) + " as the budget of " + r[0] + ", " + m[1]));
      if (c[P.BUDGET] != null) td.appendChild(make("div", "rng-sub rng-otb-why", n(Math.abs(c[P.BUDGET] - c[P.INTAKE])) + (c[P.BUDGET] > c[P.INTAKE] ? " more" : " less") + " than the planned intake. The next month does not count that."));
    });
    if (r[2].some(function (c) { return c && c[P.FIRST] != null; })) line("First budget", function (td, c) { td.textContent = c[P.FIRST] != null ? n(c[P.FIRST]) : c[P.BUDGET] != null ? n(c[P.BUDGET]) : "–"; });
    if (r[2].some(function (c) { return c && c[P.INNER] != null; })) { line("Planned sales of the categories under it", plain(P.INNER)); line("Planned intake of the categories under it", plain(P.INNER_IN)); }
  }
  var UNDER = "each under: ";      /* a department's own line, or its categories one by one: a department planned as one hides one category's need behind another's spare stock */
  function beneath(name_) { var rows = S.plan ? S.plan.rows : [], i = rows.map(function (r) { return r[0]; }).indexOf(name_), out = []; for (var k = i + 1; i >= 0 && k < rows.length && rows[k][1] > rows[i][1]; k += 1) if (rows[k][1] === rows[i][1] + 1) out.push(rows[k][0]); return out; }
  function scoped() { return S.scope.indexOf(UNDER) === 0 ? beneath(S.scope.slice(UNDER.length)) : S.scope ? [S.scope] : listed().filter(function (r) { return r.found; }).map(function (r) { return r[0]; }); }      /* what a search found, and not the categories it stands in */
  function fill() { save({ fill: { categories: scoped(), percent: $("percent").value.trim(), weeks: $("weeks").value.trim() } }); }
  function take(names, months) {      /* the planned intake as it stands on the screen: what she read is what is set. A figure still on its way is worked in first */
    S.saving = S.saving.then(function () {
      if (S.view !== "make" || !S.plan) return; var rows = S.plan.rows.filter(function (r) { return names.indexOf(r[0]) >= 0; }), cells = [], any = false;
      rows.forEach(function (r) { S.plan.months.forEach(function (m, i) { var c = r[2][i]; if (!c || c[P.INTAKE] == null || months && months.indexOf(m[0]) < 0) return; any = true; if (c[P.INTAKE] !== c[P.BUDGET]) cells.push([r[0], m[0], String(c[P.INTAKE]), c[P.BUDGET] != null ? c[P.BUDGET] : ""]); }); });
      if (!cells.length) { note(any ? "Every planned intake here is the budget already." : "There is no planned intake here yet: give planned sales, and the weeks of stock to end with, from this month on."); return; }
      var over = cells.filter(function (c) { return c[3] !== ""; }).length; if (months || !over) { save({ budgets: cells }); return; }
      var at = S.plan.months.filter(function (m) { return cells.some(function (c) { return c[1] === m[0]; }); });
      S.taking = { budgets: cells }; $("t-words").textContent = "This sets " + (cells.length === 1 ? "1 budget" : n(cells.length) + " budgets") + (at.length > 1 ? ", from " + at[0][1] + " to " + at[at.length - 1][1] : ", for " + at[0][1]) + ". " + (over === 1 ? "1 takes" : n(over) + " take") + " the place of a budget that is there."; ivnKit.openDialog($("d-take"));
    });
  }
  function draw() { if (S.view === "week") { week.draw(); return; } if (S.view === "make") { if (!S.plan) return; var some = listed(); show("make-card", true); told(); drawMake(some); drawSheet(some); return; } if (!S.data) return; var rows = listed(); show("season-card", true); show("month-card", true); told(); drawSeason(rows); drawMonth(rows); }

  /* ── what was typed, filled or taken ── */
  function whose_(cells) { var of = (cells || []).map(function (c) { return c[0]; }).filter(function (g, i, all) { return all.indexOf(g) === i; }); return !of.length ? "" : of.length === 1 ? " for " + of[0] : ", of " + n(of.length) + " categories"; }      /* a list left on one department sets its budgets alone, and says so */
  function save(what) {
    var make = S.view === "make", sent = about(what), whose = sent.company; S.waits += 1; note(what.paste ? "Setting what you pasted." : what.fill ? "Filling." : what.budgets ? "Setting the budgets." : "");      /* for the company it was typed for, whatever is picked meanwhile */
    S.saving = S.saving.then(function () {
      var now = make ? S.plan : S.data;
      if (what.cells && now && S.whose === whose) what.cells.forEach(function (c) { var r = now.rows.filter(function (x) { return x[0] === c[0]; })[0], i = now.months.map(function (m) { return m[0]; }).indexOf(c[1]), k = r && i >= 0 && r[2][i], at = make ? (c[2] === "weeks" ? P.WEEKS : P.SALES) : BUDGET; if (r && i >= 0) c[c.length - 1] = k && k[at] != null ? k[at] : ""; });      /* against what the last answer said */
      return post(make ? "otb_plan_set" : "otb_set", sent);
    }).then(function (a) {
      S.waits -= 1; if (whose !== $("company").value || make !== (S.view === "make")) { if (a.state !== "ok" || a.said.length) note(whose + ": " + (a.why || a.said.join(" ")), true); return; }
      if (a.state !== "ok") { S.wrong = (a.why || "It was not saved. Try again.") + (a.state === "late" || what.fill ? "" : " The page shows what is saved."); if (!S.waits) { redraw(); note(S.wrong, true); S.wrong = ""; } return; }
      if (make) S.plan = a; else S.data = a; if (a.said.length) S.wrong = (S.wrong ? S.wrong + " " : "") + a.said.join(" ");
      if (S.waits) return;      /* more was typed meanwhile: drawn once, after the last */
      if (what.fill) $("percent").value = "";      /* pressed again for the weeks alone, it writes over no sales she corrected; the weeks stand for the next department */
      redraw(); var many = a.set !== 1, took = (what.budgets || []).filter(function (c) { return c[3] !== ""; }).length; note([what.fill ? "Filled: " + n(a.set) + (many ? " cells." : " cell.") : what.paste || what.budgets ? (many ? n(a.set) : "1") + (make && what.paste ? many ? " months are" : " month is" : many ? " budgets are" : " budget is") + " set" + whose_(what.budgets) + "." : "", took ? (took === 1 ? "1 took" : n(took) + " took") + " the place of a budget that was there." : "", S.wrong].filter(Boolean).join(" "), !!S.wrong && !what.fill); S.wrong = "";
    });
  }
  function redraw() {      /* the box a person is in stays theirs: found again by its label, with what is half typed in it */
    var at = document.activeElement, label = at && at.getAttribute && at.getAttribute("aria-label"), half = at && at.rngWas != null && at.value.trim() !== at.rngWas ? at.value : null, boxes = document.querySelectorAll(".rng-otb-box"), top = Array.prototype.map.call(boxes, function (b) { return [b.scrollTop, b.scrollLeft]; });
    S.drawing = true; draw(); S.drawing = false; Array.prototype.forEach.call(boxes, function (b, i) { b.scrollTop = top[i][0]; b.scrollLeft = top[i][1]; });
    if (!label || document.activeElement === at) return; var to = Array.prototype.filter.call(document.querySelectorAll("input"), function (i) { return i.getAttribute("aria-label") === label; })[0]; if (!to) return; to.focus(); if (half != null) to.value = half; else to.select();
  }

  /* ── what is behind a figure ── */
  function lines(what, category, month, title) {
    $("l-title").textContent = title; $("l-note").textContent = "Reading…"; clear($("l-heads")); clear($("l-lines")); ivnKit.openDialog($("d-lines")); var job = S.look = {};
    post("otb_lines", { company: $("company").value, category: category, month: month, what: what }).then(function (a) {
      if (job !== S.look) return; if (a.state !== "ok") { $("l-note").textContent = a.why || "It could not be read. Try again."; return; }
      var papers = what === "arrived", buys = what === "planned", list = clear($("l-lines")), heads = clear($("l-heads"));
      $("l-note").textContent = !a.lines.length ? "Nothing is there any more: press Read again." : (a.more ? "The first " + n(a.lines.length) + " of " + n(a.lines.length + a.more) + ". " : "") + n(a.all) + (papers ? " in all. Find a receipt by its number in the search of iVendNext." : buys ? " in all. A draft is submitted, and then ordered, under Material Request." : (what === "late" ? " late" : " still to come") + ". " + (category ? "Press an order to see its items and sizes. " : "") + "To give up on one, close it under Purchase Order in iVendNext.");
      if (!a.lines.length) return; (papers ? [["Receipt or invoice"], ["Booked in"], ["Amount", 1]] : buys ? [["Request"], ["Range change"], ["Needed by"], ["Units", 1], ["At cost", 1], ["Where it stands"]] : [["Order"], ["Supplier"], ["Due"], ["Still to come", 1], [""]]).forEach(function (h) { head(heads, h[0], h[1]); });
      a.lines.forEach(function (x) {
        var tr = make("tr"), row = papers ? [x[0], day(x[1]), n(x[2])] : buys ? [x[0] || "–", x[1], day(x[2]), n(x[4]), x[7] ? n(x[5]) + " *" : n(x[5]), x[6] + (x[7] ? ". * " + (x[7] === 1 ? "One item has" : n(x[7]) + " items have") + " no buying price, and " + (x[7] === 1 ? "is" : "are") + " not counted" : "")] : [x[0], x[1], day(x[2]), n(x[5]), [x[4] ? "Late" : "", x[3] ? "On hold" : ""].filter(Boolean).join(", ")];
        row.forEach(function (v, i) { if (!papers && !buys && i === 0 && category) { var o = make("td"); o.appendChild(link(v, function () { order(x[0], category, month, title, what); }, "What is still to come on " + v)); tr.appendChild(o); return; } var td = make("td", (papers ? i === 2 : buys ? i === 3 || i === 4 : i === 3) ? "is-num" : "", v); td.dir = "auto"; tr.appendChild(td); }); list.appendChild(tr);
      });
    });
  }

  function order(name_, category, month, title, what) {      /* which boots are late */
    $("l-title").textContent = name_ + ": " + category; $("l-note").textContent = "Reading…"; clear($("l-heads")); clear($("l-lines")); var job = S.look = {};
    post("otb_lines", { company: $("company").value, category: category, month: month, order: name_ }).then(function (a) {
      if (job !== S.look) return; var back = link("Back to the list", function () { lines(what, category, month, title); }); if (a.state !== "ok") { $("l-note").textContent = a.why || "It could not be read. Try again."; $("l-note").appendChild(back); return; }
      $("l-note").textContent = n(a.units) + " units still to come on this order, " + n(a.all) + " at cost. " + (a.more ? "The first " + n(a.lines.length) + " of " + n(a.lines.length + a.more) + " lines. " : ""); $("l-note").appendChild(back);
      [["Item"], ["Size"], ["Due"], ["Units", 1], ["At cost", 1]].forEach(function (h) { head($("l-heads"), h[0], h[1]); });
      a.lines.forEach(function (x) { var tr = make("tr"); [x[0], x[1], day(x[2]), n(x[3]), n(x[4])].forEach(function (v, i) { var td = make("td", i > 2 ? "is-num" : "", v); td.dir = "auto"; tr.appendChild(td); }); $("l-lines").appendChild(tr); });
    });
  }

  function opened(a) {
    if (a.state !== "ok") { note(a.why || (a.state === "late" ? "This page was open for a long time. Open it again from the menu." : "Open this page from the menu in iVendNext Desk."), a.state !== "late"); return; }
    if (a.theme) ivnKit.applyTheme(a.theme); ivnKit.applyDir(a.lang); if (a.elsewhere) { note(a.elsewhere); return; }
    S.t = a.t; S.plans = a.plans; S.month = a.month; a.companies.forEach(function (c) { S.money[c[0]] = c[1]; $("company").appendChild(option(c[0], c[0])); }); show("company-f", a.companies.length > 1);
    var kept = ""; try { kept = window.localStorage.getItem("rng:company") || ""; } catch (e) { kept = ""; } $("company").value = a.companies.some(function (c) { return c[0] === kept; }) ? kept : a.companies[0][0];
    a.months.forEach(function (m) { $("from").appendChild(option(m[0], m[1])); }); var now = a.months.map(function (m) { return m[0]; }).indexOf(a.month); $("from").value = a.months[Math.max(0, now - 1)][0]; $("count").value = "6";
    show("views", !a.week); show("pickers", true); if (a.week) { $("page-h").textContent = "Last week"; see("week"); } else read();      /* Last week, in the menu, is the view By week alone */
  }
  function see(view) {
    if (view === S.view) return; S.view = view; S.data = S.plan = null; ++S.job; ["open", "make", "week"].forEach(function (v) { $("see-" + v).setAttribute("aria-pressed", v === view ? "true" : "false"); }); CARDS.forEach(function (c) { show(c, false); }); show("from-f", view !== "week"); show("count-f", view !== "week");
    if (view === "make" && $("from").value < S.month) $("from").value = S.month; read();      /* a month that is over is not planned */
  }
  week = window.rngWeek({ $: $, make: make, clear: clear, show: show, n: n, head: head, link: link, day: day, option: option, post: post, name: name, listed: listed, note: note, toast: function (w) { ivnKit.toast(w); }, when: when, on: function () { return S.view === "week"; }, money: function () { return S.money[$("company").value]; },
    reading: function (words) { $("read").textContent = words; $("again").disabled = true; }, done: function () { $("again").disabled = false; } });
  function wire() {
    var hash = window.location.hash || "", ctx = hash.indexOf("#ctx=") === 0 ? hash.slice(5) : ""; if (window.history.replaceState) window.history.replaceState(null, "", window.location.pathname);
    $("company").addEventListener("change", function () { try { window.localStorage.setItem("rng:company", this.value); } catch (e) { /* a private window keeps nothing */ } S.data = null; S.plan = null; week.clear(); CARDS.forEach(function (c) { show(c, false); }); read(); });
    $("from").addEventListener("change", function () { read(); }); $("count").addEventListener("change", function () { read(); }); $("again").addEventListener("click", function () { read(true); }); $("see-open").addEventListener("click", function () { see("open"); }); $("see-make").addEventListener("click", function () { see("make"); }); $("see-week").addEventListener("click", function () { see("week"); });
    $("scope").addEventListener("change", function () { S.scope = this.value; if (S.scope) { S.cat = S.scope.indexOf(UNDER) === 0 ? S.scope.slice(UNDER.length) : S.scope; draw(); } }); $("fill").addEventListener("click", fill); [["season-copy", copySeason], ["month-copy", copyMonth]].forEach(function (x) { $(x[0]).addEventListener("click", function () { if (S.waits) S.saving.then(x[1]); else x[1](); }); });      /* what she typed a moment ago is in it */ $("take").addEventListener("click", function () { take(scoped()); }); $("take-yes").addEventListener("click", function () { var cells = S.taking; S.taking = null; if (cells) save(cells); }); $("q").addEventListener("input", draw);
    if (!ctx) { note("Open this page from the menu in iVendNext Desk."); return; }
    note("Opening…"); post("open", { ctx: ctx }).then(function (a) { note(""); opened(a); });
  }
  wire();
})();
