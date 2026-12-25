/* S94 — the page *Open to buy*. It holds no secret: Desk opens it with a signed context in the address's fragment (#ctx=…), sent once to the page's own
   server, which answers with a session kept in memory. It works nothing out: every figure and every sum comes from the server. A budget is saved as it is typed. */
(function () {
  "use strict";
  var BUDGET = 0, ARRIVED = 1, COMES = 2, LATE = 3, OPEN = 4, PLANNED = 5, AFTER = 6, INNER = 7, STANDS = 8;      /* a cell, as the server lists it */
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var $ = function (id) { return document.getElementById(id); };
  var S = { t: null, plans: false, data: null, shown: {}, at: "", job: 0, waits: 0, saving: Promise.resolve(), drawing: false, money: {} };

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
  function read() {
    var job = ++S.job; $("read").textContent = "Reading orders and receipts…"; $("again").disabled = true;
    S.saving = S.saving.then(function () { return post("otb_read", about({})); }).then(function (a) {
      if (job !== S.job) return; $("again").disabled = false;
      if (a.state !== "ok") { note((a.why || "It could not be read. Try again.") + (S.data ? " The figures are those of the last reading." : ""), true); told(); return; }      /* the last good figures stay, with their own time */
      note(""); S.data = a; S.whose = $("company").value; if (!a.months.some(function (m) { return m[0] === S.at; })) S.at = (a.months.filter(function (m) { return m[2] === 0; })[0] || a.months[0])[0]; redraw();      /* what is being typed meanwhile stays */
    });
  }
  function told() { $("read").textContent = S.data ? "Orders and receipts read " + day(S.data.read_at.slice(0, 10)) + ", " + S.data.read_at.slice(11) + "." : ""; }

  /* ── which categories stand on the screen: the first level; what a person opened; what has a budget, with the categories it is in; what is searched for ── */
  function listed() {
    var rows = S.data.rows, q = $("q").value.trim().toLowerCase(), up = [], out = [], keep = {};
    rows.forEach(function (r, i) {
      up.length = r[1]; r.up = up.slice(); up[r[1]] = i; r.kids = i + 1 < rows.length && rows[i + 1][1] > r[1];
      var has = r[2].some(function (c) { return c && c[BUDGET] != null; }), parent = r.up[r.up.length - 1];
      if (q ? r[0].toLowerCase().indexOf(q) >= 0 : has || r[1] === 1 || r[1] > 1 && S.shown[rows[parent][0]] && keep[parent]) { keep[i] = 1; if (has || q) r.up.forEach(function (p) { if (rows[p][1] > 0) keep[p] = 1; }); }
    });
    rows.forEach(function (r, i) { if (keep[i]) out.push(r); }); return out;
  }
  function name(r) {
    var td = make("td", "rng-otb-name rng-in-" + Math.min(4, Math.max(0, r[1] - 1))), t = S.shown[r[0]];
    if (r.kids && r[1] > 0) { var b = link(t ? "−" : "+", function () { S.shown[r[0]] = !t; draw(); }, (t ? "Close " : "Open ") + r[0]); b.className += " rng-otb-tick"; b.setAttribute("aria-expanded", t ? "true" : "false"); td.appendChild(b); }
    var s = make("span", "", r[0]); s.dir = "auto"; td.appendChild(s); return td;
  }

  /* ── the season: a budget in each cell, and under it what is open ── */
  function box(r, m, i, rows, at) {
    var c = r[2][i], b = make("input", "ivn-input rng-otb-in"), was = c && c[BUDGET] != null ? c[BUDGET] : ""; b.type = "text"; b.setAttribute("inputmode", "decimal"); b.setAttribute("aria-label", "Budget of " + r[0] + ", " + m[1]); b.value = was === "" ? "" : exact(was); b.rngWas = b.value; b.autocomplete = "off";
    var go = function () { if (S.drawing || b.value.trim() === b.rngWas) return; var words = b.value.trim(); b.rngWas = b.value; save({ cells: [[r[0], m[0], words, was]] }); };
    b.addEventListener("change", go); b.addEventListener("blur", go);
    b.addEventListener("keydown", function (e) { if (e.key !== "Enter" && e.key !== "ArrowDown" && e.key !== "ArrowUp") return; e.preventDefault(); var to = boxOf(rows[at + (e.key === "ArrowUp" ? -1 : 1)], m); if (to) { to.focus(); to.select(); } else if (e.key === "Enter") b.blur(); });
    b.addEventListener("paste", function (e) {
      var words = e.clipboardData && e.clipboardData.getData("text"); if (!words || !/[\t\n]/.test(words.replace(/\r?\n$/, ""))) return;      /* one figure goes into its box as typed */
      e.preventDefault(); save({ paste: { rows: words.replace(/\r/g, "").replace(/\n$/, "").split("\n").map(function (x) { return x.split("\t"); }), categories: rows.slice(at).map(function (x) { return x[0]; }), months: S.data.months.slice(i).map(function (x) { return x[0]; }) } });
    });
    return b;
  }
  function boxOf(r, m) { return r ? Array.prototype.filter.call(document.querySelectorAll("input"), function (i) { return i.getAttribute("aria-label") === "Budget of " + r[0] + ", " + m[1]; })[0] : null; }
  function under(c) {
    if (!c) return null; if (c[BUDGET] != null) return make("div", "rng-sub" + (/ over$/.test(c[STANDS]) && !/left over$/.test(c[STANDS]) ? " rng-otb-over" : ""), c[STANDS]);
    var bought = c[ARRIVED] + c[COMES] + c[LATE]; return Math.round(bought) ? make("div", "rng-sub", n(bought) + " bought") : null;
  }
  function drawSeason(rows) {
    var d = S.data, heads = clear($("season-heads")), body = clear($("season")), foot = clear($("season-total")); head(heads, "Category");
    d.months.forEach(function (m) { var b = link(m[1], function () { S.at = m[0]; draw(); }, "Show " + m[1] + " figure by figure"); b.setAttribute("aria-pressed", m[0] === S.at ? "true" : "false"); head(heads, b, true, m[2] < 0 ? "is over" : m[2] === 0 ? "this month" : ""); });
    rows.forEach(function (r, at) {
      var tr = make("tr"); tr.appendChild(name(r));
      d.months.forEach(function (m, i) { var td = make("td", "is-num" + (m[0] === S.at ? " is-at" : "")), c = r[2][i], u = under(c); if (S.plans) td.appendChild(box(r, m, i, rows, at)); else td.appendChild(make("div", "", c && c[BUDGET] != null ? exact(c[BUDGET]) : "–")); if (u) td.appendChild(u); tr.appendChild(td); });
      body.appendChild(tr);
    });
    foot.appendChild(make("th", "", "All budgets")); d.totals.forEach(function (c, i) { var td = make("td", "is-num"), over = d.months[i][2] < 0; if (c) { td.appendChild(make("b", "", n(c[BUDGET]))); td.appendChild(make("div", "rng-sub" + (Math.round(c[OPEN]) < 0 ? " rng-otb-over" : ""), Math.round(c[OPEN]) < 0 ? n(-c[OPEN]) + " over" : n(c[OPEN]) + (over ? " left over" : " open"))); } foot.appendChild(td); });
    $("how-to").textContent = (S.plans ? d.first ? "Type a budget in its cell, or paste a block from a spreadsheet: categories down, months across. Empty a cell to take its budget away." : "Type the budget of a category for a month, paste a block from your spreadsheet (categories down, months across), or import a file under Category budget, in the menu." : d.first ? "Budgets are typed by a planner or an approver." : "No budget is typed yet.") + " In " + (S.money[$("company").value] || "the company's money") + ", at cost.";
    var o = clear($("older")); show("older", !!d.older);
    if (d.older) { o.appendChild(document.createTextNode((d.older[0] === 1 ? "1 older order" : n(d.older[0]) + " older orders") + ", " + n(d.older[1]) + " still to come on " + (d.older[0] === 1 ? "it, is" : "them, are") + " not counted" + (d.first ? ", since " + (d.older[0] === 1 ? "it was" : "they were") + " due before your first budget" : "") + ". Close " + (d.older[0] === 1 ? "it, or it stays" : "them, or they stay") + " out. ")); o.appendChild(link("See " + (d.older[0] === 1 ? "it" : "them"), function () { lines("older", "", S.at, "Older orders, not counted"); })); }
  }

  /* ── one month, figure by figure ── */
  function drawMonth(rows) {
    var d = S.data, i = d.months.map(function (m) { return m[0]; }).indexOf(S.at), m = d.months[i], over = m[2] < 0, now = m[2] === 0, heads = clear($("month-heads")), body = clear($("month")), foot = clear($("month-total"));
    $("month-h").textContent = m[1]; var cols = [["Budget", BUDGET], ["Arrived", ARRIVED, "arrived"]]; if (!over) cols.push(["Still to come", COMES, "to_come"]); if (now) cols.push(["Late", LATE, "late"]); cols.push([over ? "Left over" : "Open", OPEN]); if (!over) cols.push(["Planned", PLANNED, "planned"], ["Open after what is planned", AFTER]);
    head(heads, "Category"); cols.forEach(function (c) { head(heads, c[0], true); });
    var any = rows.filter(function (r) { return r[2][i]; });
    any.forEach(function (r) {
      var c = r[2][i], tr = make("tr"), td = name(r); if (c[INNER] != null && c[BUDGET] != null) td.appendChild(make("div", "rng-sub rng-out-sub", "Counts the categories under it too; their own budgets add to " + n(c[INNER]) + ".")); else if (c[BUDGET] == null) td.appendChild(make("div", "rng-sub rng-out-sub", c[INNER] != null ? "No budget of its own; those under it add to " + n(c[INNER]) + "." : "No budget: not in the total.")); tr.appendChild(td);
      cols.forEach(function (k) {
        var v = c[k[1]], x = make("td", "is-num" + (k[1] === OPEN && v != null && Math.round(v) < 0 ? " rng-otb-over" : ""));
        if (v == null) x.textContent = "–"; else if (k[2] && Math.round(v)) x.appendChild(link(n(v), function () { lines(k[2], r[0], m[0], k[0] + ": " + r[0] + ", " + m[1]); }, k[0] + " of " + r[0] + ": " + n(v))); else x.textContent = n(v); tr.appendChild(x);
      }); body.appendChild(tr);
    });
    if (!any.length) { var e = make("tr"), t = make("td", "ivn-muted", "Nothing is budgeted, bought or planned for this month."); t.colSpan = cols.length + 1; e.appendChild(t); body.appendChild(e); }
    var total = d.totals[i]; show("month-total", !!total); if (total) { foot.appendChild(make("th", "", "All budgets")); cols.forEach(function (k) { foot.appendChild(make("td", "is-num" + (k[1] === OPEN && Math.round(total[OPEN]) < 0 ? " rng-otb-over" : ""), n(total[k[1]]))); }); }
  }
  function draw() { if (!S.data) return; var rows = listed(); show("season-card", true); show("month-card", true); told(); drawSeason(rows); drawMonth(rows); }

  /* ── a budget typed ── */
  function save(what) {
    var sent = about(what), whose = sent.company; S.waits += 1; note(what.paste ? "Setting the budgets you pasted." : "");      /* for the company it was typed for, whatever is picked meanwhile */
    S.saving = S.saving.then(function () {
      if (what.cells && S.data && S.whose === whose) what.cells.forEach(function (c) { var r = S.data.rows.filter(function (x) { return x[0] === c[0]; })[0], i = S.data.months.map(function (m) { return m[0]; }).indexOf(c[1]), k = r && i >= 0 && r[2][i]; if (r && i >= 0) c[3] = k && k[BUDGET] != null ? k[BUDGET] : ""; });      /* against what the last answer said */
      return post("otb_set", sent);
    }).then(function (a) {
      S.waits -= 1; if (whose !== $("company").value) { if (a.state !== "ok" || a.said.length) note(whose + ": " + (a.why || a.said.join(" ")), true); return; }
      if (a.state !== "ok") { S.wrong = (a.why || "It was not saved. Try again.") + (a.state === "late" ? "" : " The page shows what is saved."); if (!S.waits) { redraw(); note(S.wrong, true); S.wrong = ""; } return; }
      S.data = a; if (a.said.length) S.wrong = (S.wrong ? S.wrong + " " : "") + a.said.join(" ");
      if (S.waits) return;      /* more was typed meanwhile: drawn once, after the last */
      redraw(); note([what.paste ? (a.set === 1 ? "1 budget is" : n(a.set) + " budgets are") + " set." : "", S.wrong].filter(Boolean).join(" "), !!S.wrong); S.wrong = "";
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
      $("l-note").textContent = !a.lines.length ? "Nothing is there any more: press Read again." : (a.more ? "The first " + n(a.lines.length) + " of " + n(a.lines.length + a.more) + ". " : "") + n(a.all) + (papers ? " in all. Find a receipt by its number in the search of iVendNext." : buys ? " in all. A draft is submitted, and then ordered, under Material Request." : (what === "late" ? " late" : " still to come") + ". Find an order by its number under Purchase Order in iVendNext. To give up on one, close it there.");
      if (!a.lines.length) return; (papers ? [["Receipt or invoice"], ["Booked in"], ["Amount", 1]] : buys ? [["Request"], ["Range change"], ["Needed by"], ["Units", 1], ["At cost", 1], ["Where it stands"]] : [["Order"], ["Supplier"], ["Due"], ["Still to come", 1], [""]]).forEach(function (h) { head(heads, h[0], h[1]); });
      a.lines.forEach(function (x) {
        var tr = make("tr"), row = papers ? [x[0], day(x[1]), n(x[2])] : buys ? [x[0] || "–", x[1], day(x[2]), n(x[4]), x[7] ? n(x[5]) + " *" : n(x[5]), x[6] + (x[7] ? ". * " + (x[7] === 1 ? "One item has" : n(x[7]) + " items have") + " no buying price, and " + (x[7] === 1 ? "is" : "are") + " not counted" : "")] : [x[0], x[1], day(x[2]), n(x[5]), [x[4] ? "Late" : "", x[3] ? "On hold" : ""].filter(Boolean).join(", ")];
        row.forEach(function (v, i) { var td = make("td", (papers ? i === 2 : buys ? i === 3 || i === 4 : i === 3) ? "is-num" : "", v); td.dir = "auto"; tr.appendChild(td); }); list.appendChild(tr);
      });
    });
  }

  function opened(a) {
    if (a.state !== "ok") { note(a.why || (a.state === "late" ? "This page was open for a long time. Open it again from the menu." : "Open this page from the menu in iVendNext Desk."), a.state !== "late"); return; }
    if (a.theme) ivnKit.applyTheme(a.theme); ivnKit.applyDir(a.lang); if (a.elsewhere) { note(a.elsewhere); return; }
    S.t = a.t; S.plans = a.plans; a.companies.forEach(function (c) { S.money[c[0]] = c[1]; $("company").appendChild(option(c[0], c[0])); }); show("company-f", a.companies.length > 1);
    var kept = ""; try { kept = window.localStorage.getItem("rng:company") || ""; } catch (e) { kept = ""; } $("company").value = a.companies.some(function (c) { return c[0] === kept; }) ? kept : a.companies[0][0];
    a.months.forEach(function (m) { $("from").appendChild(option(m[0], m[1])); }); var now = a.months.map(function (m) { return m[0]; }).indexOf(a.month); $("from").value = a.months[Math.max(0, now - 1)][0]; $("count").value = "6";
    show("pickers", true); read();
  }
  function wire() {
    var hash = window.location.hash || "", ctx = hash.indexOf("#ctx=") === 0 ? hash.slice(5) : ""; if (window.history.replaceState) window.history.replaceState(null, "", window.location.pathname);
    $("company").addEventListener("change", function () { try { window.localStorage.setItem("rng:company", this.value); } catch (e) { /* a private window keeps nothing */ } S.data = null; show("season-card", false); show("month-card", false); read(); });
    $("from").addEventListener("change", read); $("count").addEventListener("change", read); $("again").addEventListener("click", read); $("q").addEventListener("input", draw);
    if (!ctx) { note("Open this page from the menu in iVendNext Desk."); return; }
    note("Opening…"); post("open", { ctx: ctx }).then(function (a) { note(""); opened(a); });
  }
  wire();
})();
