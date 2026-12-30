/* S94 — the page *Range plan*. It holds no secret: Desk opens it with a signed context in the address's fragment (#ctx=…), which the
   page sends once to its own server and takes out of the address; the server answers with a session of its own, kept in memory.
   Every press is saved at once as a line of the planner's change, a record in iVendNext, so nothing is lost when the page is closed.
   The figures and how each item stands come from the server; what needs a look, the filters and the words are worked out here. */
(function () {
  "use strict";
  var ROW = 128, STORE_ROW = 84, CHUNK = 500, SHOWN = 60, SOON = 31;      /* a row's height in page.css; lines in one call; lines drawn in the panel; days that count as leaving soon */
  var SOLD = 0, SELLERS = 1, WEEK = 2, STOCK = 3, ORDERING = 5, COMING = 4, DRY = 6, OUTSIDE = 7, COST = 8, THROUGH = 9, VALUE = 10, MARGIN = 11, CLASS = 12, CHAIN = 13;      /* a cell's figures (grid.figures); the last four once the category's sales value is read (grid.worth) */
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var $ = function (id) { return document.getElementById(id); };
  var S = { t: null, plans: false, view: "cluster", group: "", clusters: [], all: [], grid: null, one: null, change: "", fresh: false, title: "", mine: {}, like: {}, sel: {}, filter: "all", q: "", brand: "", cls: "", sort: "name",
            storeFilter: "all", buy: null, buyAt: "", index: {}, prices: {}, currency: "", made: null, attr: "", start: null, startFor: {}, startChange: "", last: [], words: {}, job: 0, day: "", picked: false, saves: [] };

  /* ── small things ── */
  function make(tag, cls, words) { var e = document.createElement(tag); if (cls) e.className = cls; if (words != null) e.textContent = String(words); return e; }
  function put(el) { el.textContent = ""; for (var i = 1; i < arguments.length; i++) if (arguments[i]) el.appendChild(arguments[i]); return el; }
  function show(id, on) { $(id).hidden = !on; }
  function n(v) { return Number(v || 0).toLocaleString("en-US", { maximumFractionDigits: 3 }); }
  function many(k, one, more) { return n(k) + " " + (k === 1 ? one : more || one + "s"); }
  function said(iso) { if (!iso) return ""; var p = iso.split("-"); return +p[2] + " " + MONTHS[+p[1] - 1] + " " + p[0]; }
  function days(iso, k) { var d = new Date(iso + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + k); return d.toISOString().slice(0, 10); }
  function key(item, cluster, store) { return JSON.stringify([item, store ? "" : cluster || "", store || ""]); }
  function button(words, cls, press) { var b = make("button", "ivn-btn" + (cls ? " " + cls : ""), words); b.type = "button"; b.addEventListener("click", press); return b; }
  function chip(words, on, press) { var b = make("button", "ivn-chip", words); b.type = "button"; b.setAttribute("aria-pressed", on ? "true" : "false"); b.addEventListener("click", press); return b; }
  function option(value, words) { var o = make("option", "", words); o.value = value; return o; }
  function note(words, again, bad) {      /* what the page is doing, or (bad, or with something to try again) what went wrong */
    put($("note")); show("note", !!words); $("note").className = (bad || again ? "ivn-banner" : "rng-info") + " rng-note"; if (!words) return;
    $("note").appendChild(make("span", "", words + " ")); if (again) $("note").appendChild(button("Try again", "ivn-btn-sm", again));
  }

  /* ── the server ── */
  function post(verb, body) {
    body.t = S.t;
    return fetch("/rng/api/" + verb, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), credentials: "omit", cache: "no-store" })
      .then(function (r) { return r.json(); }).catch(function () { return { state: "slow", why: "The app did not answer. Check the connection and try again." }; });
  }
  function about(more) {
    var b = { group: S.group, clusters: S.clusters, change: S.change }, d = period(); if (S.fresh) b.new = 1; if (S.picked) b.picked = 1;
    if (d) { b.from = d[0]; b.to = d[1]; }
    for (var k in more || {}) b[k] = more[k];
    return b;
  }
  function period() {
    if ($("compare").value === "year") { var last = days(S.day, -1); return [days(last, -364 - S.days + 1), days(last, -364)]; }      /* 52 weeks: the same days of the week */
    if ($("compare").value === "pick" && $("from").value && $("to").value) return [$("from").value, $("to").value];
    return null;
  }

  /* ── how a cell stands, in words ── */
  function full(state) { return state === 1 ? [1, "", "", ""] : state || [0, "", "", ""]; }
  function stops(stop, last) { return "Ordering " + (stop <= S.day ? "stopped " : "stops ") + said(stop) + (last ? ", in range until " + said(last) : ""); }
  function some(names) { return names.slice(0, 3).join(", ") + (names.length > 3 ? " and " + (names.length - 3) + " more" : ""); }
  function standing(state) {      /* [words, pill] */
    var s = full(state);
    if (s[0] && s[2]) return [stops(s[2], s[3]), "orange"];
    if (s[0] && s[1]) return ["New from " + said(s[1]), "blue"];
    if (s[0]) return ["In range", "green"];
    return s[2] ? ["Not in range. " + stops(s[2], ""), "orange"] : ["Not in range", ""];
  }
  function others(w) {      /* what somebody else's open change does here: [who, add, from, stop, last, sent, title, similar item] */
    if (w[1] === 2) return w[5] === 2 ? "Approved a moment ago: it follows its cluster again" : w[5] ? "It follows its cluster again, waiting for approval" : (w[0] || "Another change") + " lets it follow its cluster again, not sent yet";
    var what = w[1] ? "joins " + said(w[2]) : "ordering stops " + said(w[3]);
    if (w[5] === 2) return "Approved a moment ago: " + what;
    return w[5] ? what.charAt(0).toUpperCase() + what.slice(1) + ", waiting for approval" : (w[0] || "Another change") + (w[1] ? " is adding it" : " is taking it out") + ", not sent yet";
  }
  function follows(x) { return x.does === "Follow its cluster"; }
  function pending(x) { return (follows(x) ? "Following its cluster again" : x.does === "Add" ? "Adding from " + said(x.from_date || S.day) : "Taking out: ordering stops " + said(x.stop_on || S.day)) + ", not sent yet"; }
  function rate(f, stores) { return f[SELLERS] === stores ? n(f[WEEK]) + " a week a store" : n(f[WEEK]) + " a week in " + (f[SELLERS] === 1 ? "that one" : "those " + f[SELLERS]); }
  function sales(f, stores) { return f[SOLD] > 0 ? n(f[SOLD]) + " sold in " + f[SELLERS] + " of " + many(stores, "store") : "Sold none"; }
  function figs(cell) { return cell[1] || [0, 0, 0, 0, 0, 0, 0, 0]; }
  function more(cell) { return cell[2] || {}; }
  function seen(cell) { return [cell[0] == null ? null : cell[0], more(cell).w || []]; }
  function sent(cell) { return (more(cell).w || []).filter(function (w) { return w[5]; })[0]; }

  /* ── what a row is ── */
  function quiet(row) { return row[8].every(function (c) { var f = figs(c); return !(f[SOLD] > 0) && !f[ORDERING]; }); }      /* no sales of its own, and nobody orders it */
  function quietAt(row, k) { var f = figs(row[8][k]); return !(f[SOLD] > 0) && !f[ORDERING]; }      /* the same, in one cluster: there it needs a similar item to start from */
  function isNew(row) { return !!row[4] && quiet(row); }
  function colorsMine(row, k) { var c = S.grid.clusters[k][0], out = []; for (var i in S.mine) { var x = S.mine[i]; if (x.item === row[0] && x.color && !x.store && x.cluster === c) out.push(x); } return out; }      /* lines of this change for one color of it */
  function byColor(row, k) { return !mineAt(row, k) && !full(row[8][k][0])[0] && (!!more(row[8][k]).colors || !!more(row[8][k]).coming || colorsMine(row, k).some(function (x) { return x.does === "Add"; })); }      /* planned color by color there, in the range or in this change: the style whole beside its colors would be one shoe twice */
  function mineAt(row, k) { return S.mine[key(row[0], S.grid.clusters[k][0], "")]; }
  function likeOf(row) {
    if (S.like[row[0]] != null) return S.like[row[0]];
    for (var k in S.mine) if (S.mine[k].item === row[0] && !S.mine[k].color && S.mine[k].similar_item) return S.mine[k].similar_item;
    return row[6] || row[8].reduce(function (a, c) { return a || (more(c).w || []).reduce(function (b, w) { return b || w[7]; }, ""); }, "");
  }
  function byCode(code) { return S.index[code]; }
  function called(code) { var r = byCode(code); return r ? r[1] : code; }
  function joining(row, k) { var m = mineAt(row, k), c = row[8][k]; return m ? m.does === "Add" : full(c[0])[1] || (more(c).w || []).some(function (w) { return w[1]; }); }
  function leaving(row, k) { var m = mineAt(row, k), c = row[8][k]; return m ? m.does !== "Add" : full(c[0])[2] || (more(c).w || []).some(function (w) { return !w[1]; }); }

  /* ── what needs a look: {kind: [items, stores, in stock, on order]} and which rows it is about ── */
  var LOOKS = [
    ["nolevel", "New here, with no starting level", "nothing would be ordered"], ["outside", "Ordered here, not in range", ""], ["nosale", "In range, sold nothing", ""],
    ["ranout", "Ran out", ""], ["leaving", "Leaving this month", ""], ["newsize", "A new size of a ranged style", "it has no level yet"]];
  function looks(row, k) {      /* the stores of this cell each kind is about */
    var c = row[8][k], f = figs(c), s = full(c[0]), stores = S.grid.clusters[k][1], m = mineAt(row, k), out = {};
    if (S.grid.unread) return out;      /* nothing is said of sales that were not read */
    if ((joining(row, k) || s[0] && row[4]) && quietAt(row, k) && !likeOf(row)) out.nolevel = stores;
    if (!s[0] && !s[2] && f[OUTSIDE] && !m && !sent(c) && !more(c).colors) out.outside = f[OUTSIDE];
    if (s[0] && !s[1] && !s[2] && !row[4] && f[SELLERS] < stores) out.nosale = stores - f[SELLERS];
    if (s[0] && f[DRY]) out.ranout = f[DRY];
    if (s[2] && s[2] <= days(S.day, SOON)) out.leaving = stores;
    if (more(c).fresh || more(c).fresher) out.newsize = stores;
    return out;
  }
  function tally() {
    var out = {}; LOOKS.forEach(function (l) { out[l[0]] = { items: 0, stores: 0, stock: 0, coming: 0 }; });
    S.grid.rows.forEach(function (row) {
      var hit = {};
      row[8].forEach(function (c, k) { var at = looks(row, k); for (var kind in at) { out[kind].stores += at[kind]; out[kind].stock += figs(c)[STOCK]; out[kind].coming += figs(c)[COMING]; hit[kind] = 1; } });
      for (var kind in hit) out[kind].items += 1;
    });
    return out;
  }
  function passes(row) {
    var f = S.filter, any = function (test) { return row[8].some(test); };
    if (S.q && (row[1] + " " + row[0] + " " + row[2]).toLowerCase().indexOf(S.q) < 0) return false;
    if (S.brand && row[2] !== S.brand || !fits(row[0])) return false;
    if (S.cls && !any(function (c) { return figs(c)[CLASS] === S.cls; })) return false;
    if (f === "all") return true;
    if (f === "in") return any(function (c) { return full(c[0])[0]; });
    if (f === "out") return any(function (c) { return !full(c[0])[0]; });
    if (f === "new") return isNew(row);
    if (f === "ending") return any(function (c, k) { var m = mineAt(row, k); return full(c[0])[2] || m && m.does !== "Add"; });
    if (f === "changed") return any(function (c, k) { return mineAt(row, k) || colorsMine(row, k).length || more(c).w; });
    return any(function (c, k) { return looks(row, k)[f]; });
  }
  function rowsShown() {
    var total = function (r) { return r[8].reduce(function (a, c) { return a + figs(c)[SOLD]; }, 0); }, rows = S.grid.rows.filter(passes);
    var sum = function (r, k) { return r[8].reduce(function (a, c) { return a + (figs(c)[k] || 0); }, 0); };
    if (S.sort === "through") total = function (r) { var s = Math.max(0, sum(r, SOLD)), of = s + Math.max(0, sum(r, STOCK)); return of ? s / of : 2; };      /* neither sold nor in stock: last */
    if (S.sort === "value") total = function (r) { return sum(r, VALUE); };
    if (S.sort !== "name") { var way = S.sort === "most" || S.sort === "value" ? -1 : 1; rows = rows.map(function (r) { return [total(r), r]; }).sort(function (a, b) { return way * (a[0] - b[0]); }).map(function (x) { return x[1]; }); }
    return rows;
  }

  /* ── a color, a size, a material: read once for an item group, while the page is in use already ── */
  function fits(item, color) {      /* it is made in the value picked; a line for one color, in that color */
    if (S.attr === "" || !S.made) return true;
    var v = S.made.flat[+S.attr]; return color && v[1] ? v[2].toLowerCase() === color.toLowerCase() : (S.made.has[item] || []).indexOf(+S.attr) >= 0;
  }
  function askMade() {
    if (S.made || S.asking === S.group) return; var group = S.asking = S.group;
    post("attributes", about({})).then(function (a) {
      if (S.group !== group) return; if (a.state !== "ok") { S.asking = ""; return; }      /* asked again at the next load */
      S.made = { list: a.attributes, has: a.has, flat: [] }; a.attributes.forEach(function (x) { x[2].forEach(function (v) { S.made.flat.push([x[0], x[1], v]); }); }); madeOf();
    });
  }
  function madeOf() {      /* the same list over the grid and over the buy */
    ["attr", "buy-attr"].forEach(function (id) {
      var sel = put($(id)), at = 0; sel.hidden = !S.made || !S.made.list.length; if (sel.hidden) return;
      sel.appendChild(option("", "Any " + S.made.list.slice(0, 3).map(function (x) { return x[0].toLowerCase(); }).join(", ")));
      S.made.list.forEach(function (x) { var g = make("optgroup"); g.label = x[0]; x[2].forEach(function (v) { g.appendChild(option(String(at), v)); at += 1; }); sel.appendChild(g); }); sel.value = S.attr;
    });
  }

  /* ── a table that draws only the rows in sight, so 5,000 items scroll as 20 do ── */
  function Table(wrap, body, height, draw) {
    var rows = [], from = -1, count = 0;
    function space(k) { var tr = make("tr"), td = make("td"); td.colSpan = 99; td.style.height = k * height + "px"; td.style.padding = "0"; td.style.border = "0"; tr.appendChild(td); return tr; }
    function paint(force) {
      var f = Math.max(0, Math.min(Math.floor(wrap.scrollTop / height) - 5, rows.length)), c = Math.ceil((wrap.clientHeight || 600) / height) + 10;
      if (!force && f === from && c === count) return;
      from = f; count = c; body.textContent = "";
      if (f) body.appendChild(space(f));
      rows.slice(f, f + c).forEach(function (r) { var tr = draw(r); tr.className = "rng-row"; body.appendChild(tr); });
      if (rows.length > f + c) body.appendChild(space(rows.length - f - c));
      if (!rows.length) { var tr = make("tr"), td = make("td", "ivn-muted", "Nothing to show here. Clear the search, or choose All."); td.colSpan = 99; tr.appendChild(td); body.appendChild(tr); }
    }
    wrap.addEventListener("scroll", function () { (window.requestAnimationFrame || setTimeout)(function () { paint(); }); });
    window.addEventListener("resize", function () { paint(true); });
    return { again: function () { paint(true); }, set: function (r, top) { rows = r; if (top) wrap.scrollTop = 0; paint(true); }, sight: function () { return rows.slice(Math.max(0, from), from + count); } };
  }
  var gridTable, storeTable, buyView;

  function picture(name, url) {
    var words = name.split(/\s+/).map(function (w) { return w.charAt(0); }).join("").slice(0, 2).toUpperCase(), none = function () { return make("div", "rng-pic", words); };
    if (!url) return none();
    var img = make("img", "rng-pic"); img.alt = ""; img.loading = "lazy"; img.addEventListener("error", function () { if (img.parentNode) img.parentNode.replaceChild(none(), img); });
    img.src = url.charAt(0) === "/" ? S.home + url : url; return img;
  }
  function itemCell(code, name, image, sub, tick) {
    var td = make("td"), box = make("div", "rng-item"), words = make("div"), a = make("div", "rng-name", name); a.dir = "auto"; a.title = name;
    if (tick) box.appendChild(tick);
    box.appendChild(picture(name, image)); words.appendChild(a); words.appendChild(make("div", "rng-sub", sub)); box.appendChild(words); td.appendChild(box); return td;
  }
  function pill(words, color) { var p = make("span", "ivn-pill" + (color ? " ivn-pill-" + color : ""), words); p.title = words; return p; }

  /* ── by cluster: the grid ── */
  function heads() {
    var tr = $("heads"); tr.textContent = "";
    var th = make("th"); th.scope = "col";
    if (S.plans && !S.start) { var all = make("input"); all.type = "checkbox"; all.setAttribute("aria-label", "Tick every row shown"); all.addEventListener("change", function () { rowsShown().forEach(function (r) { if (all.checked) S.sel[r[0]] = 1; else delete S.sel[r[0]]; }); drawGrid(); }); th.appendChild(all); }
    th.appendChild(document.createTextNode(" Item")); tr.appendChild(th);
    columns().forEach(function (k) {
      var c = S.grid.clusters[k], x = make("th", "", c[0]), inside = 0, joins = 0, leaves = 0; x.scope = "col"; x.dir = "auto";
      S.grid.rows.forEach(function (r) { var s = full(r[8][k][0]), now = s[0] && !s[1]; inside += now ? 1 : 0; joins += !now && (joining(r, k) || colorsMine(r, k).some(function (x) { return x.does === "Add"; })) ? 1 : 0; leaves += leaving(r, k) ? 1 : 0; });
      x.appendChild(make("small", "", many(c[1], "store") + ". " + (S.start ? many(S.grid.rows.filter(function (r) { return S.start[key(r[0], c[0])]; }).length, "item") + " suggested" : many(inside, "item") + " in range" + (joins ? ", " + n(joins) + " joining" : "") + (leaves ? ", " + n(leaves) + " leaving" : "") + ((S.grid.options || {})[c[0]] ? ". " + S.grid.options[c[0]] : "")))); tr.appendChild(x);
    });
  }
  function columns() { return S.grid.clusters.map(function (_c, k) { return k; }).filter(function (k) { return !S.start || !S.grid.clusters[k][2]; }); }
  function drawRow(row) {
    var tr = make("tr"), tick = null, sold = 0;
    if (S.plans && !S.start) { tick = make("input"); tick.type = "checkbox"; tick.checked = !!S.sel[row[0]]; tick.setAttribute("aria-label", "Tick " + row[1]); tick.addEventListener("change", function () { if (tick.checked) S.sel[row[0]] = 1; else delete S.sel[row[0]]; ticked(); }); }
    row[8].forEach(function (c) { sold += figs(c)[SOLD]; });
    var td = itemCell(row[0], row[1], row[3], [row[0] === row[1] ? "" : row[0], row[2], isNew(row) ? "New item" : ""].filter(Boolean).join(" · "), tick), words = td.firstChild.lastChild, line = make("div", "rng-sub"), price = make("span", "", money(S.prices[row[0]])), like = likeOf(row);
    line.appendChild(price); if (!quiet(row)) line.appendChild(make("span", "", (S.prices[row[0]] ? " · " : "") + n(sold) + " sold")); words.appendChild(line);
    if (quiet(row) && !S.start) {      /* no sales of its own: which item it will sell like */
      if (S.plans) { var b = make("button", "ivn-btn rng-link", like ? "Like " + called(like) : "Choose a similar item"); b.type = "button"; b.addEventListener("click", function () { chooseLike(row); }); words.appendChild(b); }
      else words.appendChild(make("div", "rng-sub", like ? "Like " + called(like) : "No similar item chosen"));
    }
    tr.appendChild(td);
    columns().forEach(function (k) { var c = make("td"); c.appendChild(cellButton(row, k)); tr.appendChild(c); });
    return tr;
  }
  function newSizes(style, colors) { var out = (style || []).slice(); for (var c in colors || {}) colors[c].forEach(function (z) { out.push(c + (z ? " " + z : "")); }); return out; }      /* of the style, and of the colors with a line of their own */
  function cellLines(row, k) {      /* the two or three short lines under a cell's pill */
    var c = row[8][k], f = figs(c), stores = S.grid.clusters[k][1], m = more(c), like = likeOf(row), out = [];
    if (S.grid.unread && !c[1]) return [S.reading ? "Its sales are being read" : "Its sales are not read yet"];
    if (quietAt(row, k) && like && like !== row[0] && byCode(like)) { var g = figs(byCode(like)[8][k]); out = ["No sales of its own", "Like " + called(like) + ":", g[SOLD] > 0 ? n(g[SOLD]) + " sold, " + rate(g, stores) : "sold none"]; }
    else out = [sales(f, stores), f[SOLD] > 0 ? rate(f, stores) : "", f[STOCK] ? n(f[STOCK]) + " in stock" + (f[COST] && S.grid.money ? ", " + n(f[COST]) + " at cost" : "") : "None in stock", [S.sort === "value" && f[VALUE] ? "sales " + n(f[VALUE]) : through(f), f[SOLD] > 0 && f[CLASS] ? "class " + f[CLASS] : ""].filter(Boolean).join(" · ")].filter(Boolean);
    var made = newSizes(m.fresh, m.fresher);
    if (made.length) out.push("New size with no level: " + made.slice(0, 2).join(", ") + (made.length > 2 ? " and " + (made.length - 2) + " more" : ""));
    else if (!full(c[0])[0] && m.colors) out.push(some(m.colors));
    else if (!full(c[0])[0] && f[ORDERING]) out.push("Ordered in " + many(f[ORDERING], "store"));
    else if (f[DRY]) out.push(many(f[DRY], "store") + " ran out");
    else if (m.own) out.push(many(Object.keys(m.own).length, "store") + " with a line of " + (Object.keys(m.own).length === 1 ? "its" : "their") + " own");
    return out;
  }
  function through(f) { return f[SOLD] > 0 && f[THROUGH] != null ? Math.round(f[THROUGH]) + "% sold through" : ""; }
  function worthWords(f) {      /* the sentences of a cell's dialog */
    return (f[SOLD] > 0 && f[THROUGH] != null ? " Of what these stores had to sell, " + n(f[THROUGH]) + "% has sold." : "") + (f[COST] && S.grid.money ? " Their stock is worth " + money(f[COST], S.grid.money) + " at cost." : "")
      + (f[VALUE] ? " Sales value " + money(f[VALUE], S.grid.money) + (f[MARGIN] != null ? ", margin " + n(f[MARGIN]) + "%" : "") + ", at the chain's average price in these days." : "") + (f[CLASS] ? f[CLASS] === f[CHAIN] && f[SOLD] <= 0 ? "" : " " + (f[SOLD] > 0 ? "Class " + f[CLASS] + " here" : "No sales here") + ", " + (f[CHAIN] === "No sales" ? "none" : "class " + f[CHAIN]) + " in the whole chain." : "");
  }
  function cellPill(row, k) {
    var c = row[8][k], m = mineAt(row, k), w = more(c).w, s;
    if (S.start) return S.start[key(row[0], S.grid.clusters[k][0])] ? ["Suggested: in its range", "blue"] : ["Not suggested", ""];
    if (m) return [pending(m), "blue"];
    var mine = colorsMine(row, k); if (mine.length) return [(mine[0].does === "Add" ? "Adding " : "Taking out ") + some(mine.map(function (x) { return x.color; })) + ", not sent yet", "blue"];
    if (w) return [others(w.filter(function (x) { return x[5]; })[0] || w[0]), "orange"];
    if (!full(c[0])[0] && more(c).coming) return [some(more(c).coming) + (more(c).coming.length === 1 ? " joins" : " join") + " by another change", "orange"];
    if (!full(c[0])[0] && more(c).colors) return ["In range by color", "green"];
    s = standing(c[0]); return s;
  }
  function cellButton(row, k) {
    var b = make("button", "ivn-btn rng-cell" + (S.start ? "" : mineAt(row, k) || colorsMine(row, k).length ? " is-mine" : "")), p = cellPill(row, k), name = S.grid.clusters[k][0]; b.type = "button";
    b.appendChild(pill(p[0], p[1]));
    (S.start ? startLines(row, k) : cellLines(row, k)).forEach(function (t) { var s = make("span", "rng-figs", t); s.dir = "auto"; s.title = t; b.appendChild(s); });
    b.setAttribute("aria-label", row[1] + " in " + name + ": " + p[0] + ". " + (S.start ? "Press to switch." : "Press to see or change."));
    b.addEventListener("click", function () { if (S.start) { var i = key(row[0], name); if (S.start[i]) delete S.start[i]; else S.start[i] = 1; drawGrid(); } else openCell(row, k); });
    return b;
  }
  function startLines(row, k) { var f = figs(row[8][k]), stores = S.grid.clusters[k][1]; return ["Sold in " + f[SELLERS] + " of " + many(stores, "store"), "Ordered in " + f[ORDERING], n(f[SOLD]) + " sold, " + n(f[STOCK]) + " in stock"]; }
  function money(v, of) { if (!v) return ""; try { return new Intl.NumberFormat("en-US", { style: "currency", currency: of || S.currency || "USD" }).format(v); } catch (e) { return n(v); } }
  function askPrices() {
    clearTimeout(askPrices.wait);
    askPrices.wait = setTimeout(function () {
      if (!S.grid || S.view !== "cluster") return;
      var codes = gridTable.sight().map(function (r) { return r[0]; }).filter(function (c) { return !(c in S.prices); }); if (!codes.length) return;
      codes.forEach(function (c) { S.prices[c] = 0; });
      post("prices", about({ items: codes })).then(function (a) {
        if (a.state !== "ok") return;
        S.currency = a.currency || S.currency; for (var c in a.prices) S.prices[c] = a.prices[c];
        gridTable.again();
      });
    }, 250);
  }
  var FILTERS = [["all", "All"], ["in", "In range"], ["out", "Not in range"], ["new", "New"], ["ending", "Ending"], ["changed", "Changed"]];
  function drawGrid(top) {
    var bare = notStarted(), empty = bare.length === S.grid.clusters.length && !S.start && !busy(bare) && !S.grid.rows.some(function (r) { return r[8].some(function (c) { return full(c[0])[2]; }); });
    S.index = {}; S.grid.rows.forEach(function (r) { S.index[r[0]] = r; });
    show("first", empty); show("plan", !empty); if (empty) { show("banner", false); show("strip", false); drawFirst(); return; }
    $("plan").classList.toggle("is-wide", !!S.start); show("panel", !S.start); show("many", S.plans && !S.start); show("paste-open", S.plans && !S.start); show("strip", !S.start);
    banner(bare); heads(); drawStrip();
    put($("filters")); if (!S.start) FILTERS.forEach(function (f) { $("filters").appendChild(chip(f[1], S.filter === f[0], function () { S.filter = f[0]; drawGrid(true); })); });
    if (!S.grid.rows.some(function (r) { return r[8].some(function (c) { return figs(c)[CLASS]; }); })) { S.cls = $("cls").value = ""; if (S.sort === "value") S.sort = $("sort").value = "name"; }      /* these days' sales value is not read: a class would find nothing */
    var rows = rowsShown(), sums = S.grid.clusters.map(function (c, k) { return c[0] + " " + n(S.grid.rows.reduce(function (a, r) { return a + figs(r[8][k])[SOLD]; }, 0)); }).join(", ");
    gridTable.set(rows, top); askPrices(); ticked(); drawPanel();
    var classed = S.grid.rows.some(function (r) { return r[8].some(function (c) { return figs(c)[CLASS]; }); }); $("sort-value").disabled = !classed;
    show("cls", !S.start && S.grid.rows.some(function (r) { return r[8].some(function (c) { return figs(c)[CLASS]; }); }));
    $("foot").textContent = n(rows.length) + " of " + many(S.grid.rows.length, "item") + " shown. Sold in these days: " + sums + "." + (S.start ? "" : S.plans ? " Press a cell to change one item in one cluster; tick rows to change many. To take the plan out as a spreadsheet, export the list Range line, in the menu." : " Press a cell to see its stores.") + (!$("cls").hidden ? " A, B, C: the items that make the first 80% of a cluster's sales value in this item group, the next 15%, and the rest, at the chain's average price." : "");
  }
  function notStarted() { return S.grid.clusters.map(function (_c, k) { return k; }).filter(function (k) { return !S.grid.clusters[k][2]; }); }
  function busy(ks) { return ks.some(function (k) { return S.grid.rows.some(function (r) { return mineAt(r, k) || more(r[8][k]).w; }); }); }      /* somebody has begun already */
  function names(ks) { return ks.map(function (k) { return S.grid.clusters[k][0]; }).join(", "); }

  /* ── the first day: start from what sold ── */
  function drawFirst() {
    var box = put($("first")), sold = S.grid.rows.filter(function (r) { return !quiet(r); }).length;
    box.appendChild(make("div", "ivn-empty-title", S.group + " has no range yet")); if (S.grid.unread) { box.appendChild(make("p", "", "Reading what your stores sold: the first plan can be made from it in a minute or so.")); return; }
    box.appendChild(make("p", "", sold ? many(sold, "item was", "items were") + " sold or ordered in these stores between " + said(S.grid.from) + " and " + said(S.grid.to) + ". Start from that, then correct it. For a season still to come, pick last season's days first, under Sales compared with." : "Nothing was sold or ordered in these stores between " + said(S.grid.from) + " and " + said(S.grid.to) + "."));
    if (!S.plans) { box.appendChild(make("p", "", "A range planner starts it.")); return; }
    var row = make("p", "ivn-row"); if (sold) row.appendChild(button("Start from what sold", "ivn-btn-primary", suggest)); row.appendChild(button("Paste from a spreadsheet", "", openPaste)); row.appendChild(button("Start with an empty plan", "", function () { S.grid.clusters.forEach(function (c) { c[2] = 1; }); drawGrid(true); })); box.appendChild(row);
    if (sold) box.appendChild(make("p", "ivn-muted", "An item is suggested for a cluster if at least half its stores sold it."));
  }
  function suggest() {
    S.start = S.start || {}; S.filter = "all"; suggestNew(); drawGrid(true);
  }
  function suggestNew() {      /* each cluster once, so what she corrected stands when a cluster is added or the days are changed; never an item nothing can order */
    notStarted().forEach(function (k) { var c = S.grid.clusters[k]; if (S.startFor[c[0]]) return; S.startFor[c[0]] = 1; S.grid.rows.forEach(function (r) { if (r[9] && !byColor(r, k) && figs(r[8][k])[SELLERS] * 2 >= c[1]) S.start[key(r[0], c[0])] = 1; }); });
  }
  function banner(bare) {
    var words = "", act = put($("banner-do"));
    if (S.start) {
      words = "This is a suggestion from what your stores sold. Press a cell to switch it. " + (season_() ? "Pressing the button makes a line for each in this change, with these days. You can go on with it, and it is sent when you press Send for approval." : "When it is right, make it the range: that writes down what the stores already sell, from today, and sends it for approval. No reorder level starts, none stops and no store gets a notice. An item you leave out keeps the levels it has until you stop it. What you correct here is kept once you press it.");
      act.appendChild(button("Not now", "ivn-btn-sm", function () { S.start = null; S.startFor = {}; $("s-from").value = $("s-last").value = ""; drawGrid(true); })); act.appendChild(button(season_() ? "Add them to this change" : "Make this the range and send it for approval", "ivn-btn-primary ivn-btn-sm", season_() ? addSeason : makeRange));
    } else if (bare.length && !S.grid.unread && !busy(bare) && S.plans) { words = names(bare) + (bare.length === 1 ? " has" : " have") + " no range for " + S.group + " yet."; act.appendChild(button("Start from what sold", "ivn-btn-sm", suggest)); }
    show("banner", !!words); show("banner-season", !!S.start); $("banner-words").textContent = words;
  }
  function season_() { return $("s-from").value || $("s-last").value; }      /* either day alone makes it a season: one that runs already has only its end */
  function addSeason() {      /* the suggestion as ordinary lines, from their first day to their last: their levels start and stop for it, and she goes on with the change */
    var lines = [], from = $("s-from").value || S.day, last = $("s-last").value; if (last && last < from) { say("Look at the two days", ["The last day is before the first."]); return; }
    notStarted().forEach(function (k) { var c = S.grid.clusters[k]; S.grid.rows.forEach(function (r) { if (S.start[key(r[0], c[0])]) lines.push({ item: r[0], cluster: c[0], store: "", does: "Add", seen: seen(r[8][k]), from_date: from, stop_on: "", last_day: last, similar_item: quietAt(r, k) ? likeOf(r) : "" }); }); });
    if (!lines.length) { say("Nothing is suggested", ["Press the cells your stores sell first."]); return; }
    S.start = null; S.startFor = {}; $("s-from").value = $("s-last").value = ""; save(lines, [], function (made) { drawGrid(true); if (made) ivnKit.toast(many(made, "line") + " added to this change."); });
  }
  function makeRange(e) {
    var on = {}; notStarted().forEach(function (k) { on[S.grid.clusters[k][0]] = 1; });
    var cells = Object.keys(S.start).map(function (k) { var p = JSON.parse(k); return [p[0], p[1]]; }).filter(function (c) { return on[c[1]]; }), b = e && e.target, at = 0;
    if (!cells.length) { say("Nothing is suggested", ["Press the cells your stores sell first."]); return; }
    if (b) b.disabled = true;
    (function next() {
      note("Writing the range: " + n(at) + " of " + n(cells.length) + " lines.");
      if (at >= cells.length) {
        post("send", about({ change: S.startChange, title: "Starting range: " + S.group })).then(function (a) {
          var made = S.startChange; S.start = null; S.startFor = {}; S.startChange = "";
          if (a.state !== "ok" || !a.sent) { S.change = made; load(false, function () { note((a.why || a.said || "It was not sent.") + " Its lines are kept, under This change: send it from there.", null, true); }); return; }
          S.change = ""; load(); say(a.waits ? "Sent for approval" : "Being worked out", [a.said, "It is under Range change, on Planning."]);
        }); return;
      }
      post("start", about({ change: S.startChange, first: at ? 0 : 1, put: cells.slice(at, at + CHUNK) })).then(function (a) {
        if (a.state !== "ok") { if (b) b.disabled = false; note((a.why || "It could not be written.") + " Press the button again: it goes on where it stopped.", null, true); return; }
        S.startChange = a.change; at += CHUNK; next();
      });
    })();
  }

  /* ── the strip ── */
  function drawStrip() {
    var box = put($("strip")), t = tally(), moved = S.grid.moved || [];
    LOOKS.forEach(function (l) {
      var x = t[l[0]], b = make("button", "ivn-btn rng-look"); b.type = "button"; b.disabled = !x.items && S.filter !== l[0]; b.setAttribute("aria-pressed", S.filter === l[0] ? "true" : "false");
      b.appendChild(make("b", "", l[1])); b.appendChild(make("span", "", S.grid.unread ? "once the sales are read" : !x.items ? "none" : many(x.items, "item") + (x.items === 1 ? " in " + many(x.stores, "store") : "") + (l[0] === "leaving" ? ", " + n(x.stock) + " in stock, " + n(x.coming) + " on order" : l[2] ? ": " + l[2] : "")));
      b.addEventListener("click", function () { S.filter = S.filter === l[0] ? "all" : l[0]; drawGrid(true); }); box.appendChild(b);
    });
    var m = make("button", "ivn-btn rng-look"); m.type = "button"; m.disabled = !moved.length || !S.plans; m.appendChild(make("b", "", "A store changed cluster")); m.appendChild(make("span", "", moved.length ? many(moved.length, "store") + ": its change is drafted" : "none"));
    m.addEventListener("click", function () { $("change").focus(); ivnKit.toast("Pick the change that names the store, under This change."); }); box.appendChild(m);
  }

  /* ── this change ── */
  function lineWords(x) {
    var at = x.store ? x.store + (x.moved ? "" : " only") : x.cluster, add = x.does === "Add", r = S.index && S.index[x.item], sub;
    if (follows(x)) return [(x.item_name || (r && r[1]) || x.item) + (x.color ? ", " + x.color : "") + " follows its cluster again at " + x.store, "Its cluster's plan counts here again from the day this is approved."];
    if (add) sub = "In its range from " + said(x.from_date || S.day) + "." + (x.similar_item ? " Starts like " + called(x.similar_item) + "." : "") + (x.last_day ? " Last day " + said(x.last_day) + "." : "") + (x.stop_on ? " Ordering stops " + said(x.stop_on) + "." : "");
    else if (x.last_day && !x.stop_on) sub = "Last day in its range " + said(x.last_day) + ". Its ordering stops in time for it.";
    else sub = "Ordering stops " + said(x.stop_on || S.day) + "." + (x.last_day ? " Last day in its range " + said(x.last_day) + "." : " It sells until it is gone.");
    return [(x.item_name || (r && r[1]) || x.item) + (x.color ? ", " + x.color : "") + (add ? " joins " : " leaves ") + at, sub];
  }
  function page() { return S.view === "store" ? S.one : S.view === "buy" ? S.buy : S.grid; }      /* what the server last answered for the view on the screen */
  function drawPanel() {
    var g = page(), sel = put($("change")), list = put($("lines")), all = Object.keys(S.mine).map(function (k) { return S.mine[k]; }), warns = put($("warns"));
    show("making", S.plans); show("send", S.plans); show("undo-last", S.plans && S.last.length > 0);
    if (!S.plans) { list.appendChild(make("li", "ivn-muted", "Changes are made by a range planner. What is waiting and what is coming is under Range change, on Planning.")); $("panel-foot").textContent = ""; return; }
    var drafts = (g.drafts || []).filter(function (d) { return !d[4]; }), being = (g.drafts || []).filter(function (d) { return d[4]; });
    sel.appendChild(option("", "A new change")); drafts.forEach(function (d) { sel.appendChild(option(d[0], d[1] + (d[2] && d[2] !== S.user ? " (" + d[2] + ")" : ""))); }); sel.value = S.change;
    var now = drafts.filter(function (d) { return d[0] === S.change; })[0]; if (document.activeElement !== $("title")) $("title").value = S.title || (now ? now[1] : S.group + ", " + said(S.day));
    all.reverse().slice(0, SHOWN).forEach(function (x) {
      var li = make("li"), w = lineWords(x), t = make("div"), a = make("div", "", w[0]); a.dir = "auto"; t.appendChild(a); t.appendChild(make("div", "rng-sub", w[1])); t.lastChild.title = w[1]; li.appendChild(t); li.appendChild(button("Undo", "ivn-btn-sm", function (e) { e.target.disabled = true; save([], [x.name]); })); list.appendChild(li);
    });
    if (all.length > SHOWN) list.appendChild(make("li", "ivn-muted", "And " + many(all.length - SHOWN, "more line") + ": choose Changed above the grid, under By cluster."));
    if (!all.length) list.appendChild(make("li", "ivn-muted", "No lines yet. Press a cell in the grid, or tick rows and choose Add to or Take out of."));
    $("undo-last").textContent = S.last.length > 1 ? "Undo the last " + n(S.last.length) + " lines" : "Undo the last line";
    if (now && now[3]) warns.appendChild(make("div", "rng-info", "A starting range: no reorder level starts, none stops, and no store gets a notice."));
    var none = {}; all.forEach(function (x) { var r = S.index && S.index[x.item]; var k = S.grid && S.view === "cluster" && !x.store ? S.grid.clusters.map(function (c) { return c[0]; }).indexOf(x.cluster) : -1; if (x.does === "Add" && r && k >= 0 && !S.grid.unread && quietAt(r, k) && !x.similar_item && !x.first && !(now && now[3])) none[r[1] + (x.color ? ", " + x.color : "") + " in " + x.cluster] = 1; });
    none = Object.keys(none); if (none.length) warns.appendChild(make("div", "rng-warn", none.slice(0, 5).join(", ") + (none.length > 5 ? " and " + (none.length - 5) + " more" : "") + (none.length === 1 ? " has" : " have") + " no sales and no similar item, so no reorder level to start from: nothing will be ordered there. Press the cell and pick a similar item."));
    being.forEach(function (d) { warns.appendChild(make("div", "rng-info", d[1] + ": " + (d[5] || "being worked out") + ". It goes to its approver by itself.")); });
    $("send").disabled = !all.length || !!S.sending;
    $("panel-foot").textContent = "Compared with sales from " + said(g.from) + " to " + said(g.to) + ". Nothing changes in your stores until a range approver has approved it.";
  }
  function remember(lines, whole) { if (whole) S.mine = {}; (lines || []).forEach(function (x) { S.mine[key(x.item + (x.color ? "\n" + x.color : ""), x.cluster, x.store)] = x; }); }      /* a color's line stands beside its style's */
  function draw(top) { if (S.view === "store") { if (S.one) drawStore(top); } else if (S.view === "buy") { if (S.buy) drawBuy(top); } else if (S.grid) drawGrid(top); }
  function drawBuy(top) { show("panel", true); $("plan").classList.toggle("is-wide", false); buyView.draw(top); drawPanel(); }

  /* every press: the lines are saved, then the page says so. A cell somebody changed meanwhile is given back, said, and not written */
  function save(lines, drop, done) { S.saves.push([lines, drop, done]); if (S.saves.length === 1) saveNext(); }      /* one after the other: the second is on the change the first one made */
  function saveNext() { if (S.saves.length) saveOne.apply(null, S.saves[0]); }
  function saved() { S.saves.shift(); saveNext(); }
  function saveOne(lines, drop, done) {
    var clash = [], made = [], at = 0, parts = Math.max(1, Math.ceil(lines.length / CHUNK), Math.ceil(drop.length / 100));
    (function next() {
      if (at >= parts) {
        S.last = made.length ? made : S.last.filter(function (x) { return drop.indexOf(x) < 0; }); note(""); if (S.view === "buy") load(); else { draw(); recount(); } if (clash.length) clashed(clash);
        if (done) done(made.length); saved(); return;
      }
      if (parts > 1) note("Saving " + n(Math.min(lines.length + drop.length, at * CHUNK)) + " of " + n(lines.length + drop.length) + " lines.");
      post("lines", about({ put: lines.slice(at * CHUNK, (at + 1) * CHUNK), drop: drop.slice(at * 100, (at + 1) * 100) })).then(function (a) {
        if (a.state !== "ok") { S.saves = []; load(false, function () { note((a.why || "It was not saved.") + " The page shows what is saved: look, and press again.", null, true); }); return; }
        took(a); made = made.concat(a.put.map(function (x) { return x.name; })); clash = clash.concat(a.clash);
        at += 1; next();
      });
    })();
  }
  function recount() {      /* the options against the number set for each cluster, once a line is saved */
    if (S.view !== "cluster" || !S.grid || !Object.keys(S.grid.options || {}).length) return; var g = S.grid;
    post("options", about({})).then(function (a) { if (a.state !== "ok" || S.grid !== g) return; g.options = a.options; if (S.view === "cluster") heads(); });
  }
  function took(a) {      /* what the server wrote, into what the page holds */
    var g = page();
    if (a.change && a.change !== S.change) { S.change = a.change; S.fresh = false; [S.grid, S.one, S.buy].forEach(function (x) { if (x && !x.drafts.some(function (d) { return d[0] === a.change; })) x.drafts.unshift([a.change, a.title, S.user, 0, 0, ""]); }); }
    var gone = {}; (a.dropped || []).forEach(function (x) { gone[x] = 1; }); for (var k in S.mine) if (gone[S.mine[k].name]) delete S.mine[k];
    remember(a.put);
    (a.clash || []).forEach(function (c) {
      if (c.store) { ((S.one || {}).rows || []).forEach(function (r) { if (r[0] === c.item && S.one.store === c.store) { r[5] = c.now[0]; r[6] = c.now[1]; } }); return; }
      var row = byCode(c.item), at = S.grid ? S.grid.clusters.map(function (x) { return x[0]; }).indexOf(c.cluster) : -1; if (!row || at < 0) return;
      var m = more(row[8][at]); m.w = c.now[1].length ? c.now[1] : undefined; row[8][at] = [c.now[0], row[8][at][1], m];
    });
    return g;
  }
  function clashed(list) {
    say("Changed since you opened this page", [(list.length === 1 ? "This was" : n(list.length) + " of these were") + " changed by somebody else meanwhile, so nothing was written for " + (list.length === 1 ? "it" : "them") + ". Look at how it stands now, then press again if you still want it."].concat(
      [list.slice(0, 20).map(function (c) { var w = c.now[1][0]; return called(c.item) + " at " + (c.store || c.cluster) + ": " + (w ? others(w) + " (" + w[6] + ")" : standing(c.now[0])[0]); })]));
  }
  function say(title, parts) {
    $("s-title").textContent = title; var b = put($("s-body"));
    parts.filter(Boolean).forEach(function (p) { if (Array.isArray(p)) { var ul = make("ul", "rng-list"); p.forEach(function (x) { var li = make("li", "", x); li.dir = "auto"; ul.appendChild(li); }); b.appendChild(ul); } else { var x = make("p", "", p); x.dir = "auto"; b.appendChild(x); } });
    ivnKit.openDialog($("d-said")); $("d-said").scrollTop = 0; b.scrollTop = 0;      /* its one button is at the foot, and taking the focus there it would open at its end */
  }
  function send() {
    if (S.sending) return; S.sending = true; ["send", "store-send"].forEach(function (b) { $(b).disabled = true; $(b).textContent = "Working it out from the sales…"; });
    buyView.settled(sendNow);      /* a quantity typed just now is saved first */
  }
  function unsent() { S.sending = false; ["send", "store-send"].forEach(function (b) { $(b).disabled = false; $(b).textContent = "Send for approval"; }); }
  function sendNow(lost) {
    if (lost) { unsent(); note("Not sent. " + lost, null, true); return; }      /* it would go with the number before */
    post("check", about({})).then(function (a) {
      unsent();
      if (a.state === "slow") { before({ look: [], budget: [], later: "It could not be worked out just now. What needs a look will stand on the change once it is sent." }); return; }      /* a look never holds a change up */
      if (a.state !== "ok") { var why = a.why || "It was not sent. Try again."; load(false, function () { note(why, null, true); }); return; }      /* sent from elsewhere, or a moment ago with its answer lost: the page shows what is so */
      if (!a.ready) { load(); say("Not sent yet", ["Put " + many(a.look.length, "line") + " right first:", a.look]); return; }
      before(a);
    });
  }
  function before(a) {      /* what the approver will read, while it can still be changed; and a word for the approver */
    var b = put($("n-body")), told = function (w) { var p = make("p", "", w); p.dir = "auto"; b.appendChild(p); }, listed = function (h, ws) { if (!ws.length) return; b.appendChild(make("h3", "ivn-label", h)); var ul = make("ul", "rng-list"); ws.forEach(function (w) { var li = make("li", "", w); li.dir = "auto"; ul.appendChild(li); }); b.appendChild(ul); };
    listed("Against the budget", a.budget); listed("Needs a look", a.look); if (a.later) told(a.later); listed("First orders", a.first ? a.first.split("\n") : []); listed("In short", a.totals ? a.totals.split("\n") : []);
    if (a.starts_on) told("The first reorder levels start on " + said(a.starts_on) + "."); if (a.stops_on) told("The first ordering stops on " + said(a.stops_on) + ".");
    $("n-word").value = S.words[S.change] != null ? S.words[S.change] : a.reason || ""; S.wordKnown = a.reason != null;      /* what she wrote before she went back stands */ S.later = a.later; ivnKit.openDialog($("d-send")); b.scrollTop = 0;
  }
  function sendIt() {
    if (S.sending) return; S.sending = true; $("n-do").disabled = $("n-back").disabled = true; $("n-do").textContent = "Sending…";
    var word = $("n-word").value.trim(), go = { title: S.view === "store" ? "" : $("title").value.trim() }; if (word || S.wordKnown) go.reason = word;      /* one that could not be read is not emptied */
    post("send", about(go)).then(function (a) {
      unsent(); $("n-do").disabled = $("n-back").disabled = false; $("n-do").textContent = "Send for approval"; ivnKit.closeDialog($("d-send"));
      if (a.state !== "ok") {      /* its answer may be lost and the change gone all the same: the page is read again, and says which */
        var was = S.change, why = a.why || "It was not sent. Try again."; load(false, function () { if (S.change === was) note(why, null, true); else note("The answer was lost, but the change has gone: it is under Range change, on Planning."); }); return;
      }
      if (a.sent) { delete S.words[S.change]; S.change = ""; S.last = []; S.title = ""; }
      if (a.waits && !(S.later && a.look.length)) { load(false, function () { note("Sent for approval. It is under Range change, on Planning: you can take it back there, under Actions, until it is approved."); if ($("note").scrollIntoView) $("note").scrollIntoView({ block: "center" }); }); return; }      /* she has read the rest */
      load(); say(a.waits ? "Sent for approval" : a.sent ? "Being worked out" : "Not sent yet", [a.said, a.look.length ? "Needs a look:" : "", a.look.length ? a.look : null]);
    });
  }

  /* ── one cell, or one item at one store ── */
  function field(id, on) { show("c-" + id + "-f", on); }
  function lead(row) { return row.lead || S.usual; }
  function season() {      /* the first and the last day that every item this change adds has: a planner gives them once */
    var got = Object.keys(S.mine).map(function (k) { return S.mine[k]; }).filter(function (x) { return x.does === "Add"; }).map(function (x) { return [x.from_date || "", x.last_day || ""]; }), one = got[0]; return one && got.every(function (x) { return x[0] === one[0] && x[1] === one[1]; }) ? one : ["", ""];
  }
  function openBox(o) {      /* {title, now, figs, stores, row, can: {from, like, stop, last}, at: {cluster|store}, seen, line, buttons: [[words, does, primary]]} */
    $("c-title").textContent = o.title; $("c-now").textContent = o.now; $("c-figs").textContent = o.figs || ""; $("c-stores").textContent = o.stores || ""; put($("c-by")); show("c-by", false);
    ["from", "like", "stop", "last"].forEach(function (f) { field(f, !!o.can[f]); });
    var days_ = o.can.from && !o.from && !o.last ? season() : ["", ""];      /* the season the rest of this change is for */
    $("c-from").value = o.from || days_[0] || S.day; $("c-stop").value = o.stop || S.day; $("c-last-w").textContent = o.can.from && !o.can.stop ? "Give a day only for a season: its ordering then stops in time for it." : "Give a day only if it must be off the shelf by then. Left empty, it sells until it is gone."; $("c-last").value = o.last || days_[1]; $("c-like-h").textContent = o.fresh ? "For its new sizes alone: each starts from this item's same size, or from the color of it that sold most." : "It has no sales of its own here yet. In each store its first reorder level is what the similar item's sales there call for. After its first weeks its own sales decide.";
    S.box = { like: o.like || "", own: o.like === o.item ? o.item : "" }; $("c-like").value = o.like ? called(o.like) : "";
    var late = lead(o), told = function () {
      var starts = days($("c-from").value || S.day, -(late + S.ahead)); $("c-from-h").textContent = "Its reorder levels start " + (starts <= S.day ? "today" : "on " + said(starts)) + ": " + many(late, "day") + " for the order to arrive and " + S.ahead + " for it to be drafted and sent.";
      $("c-stop-h").textContent = "Nothing is ordered for it from this day. What is in stock sells through. An order placed the day before arrives " + many(late, "day") + " later and is meant to last " + S.lasts + ".";
    };
    $("c-from").oninput = told; $("c-stop").oninput = function () { S.box.typed = true; told(); }; told();
    $("c-last").oninput = function () { if ($("c-last").value && !S.box.typed) { var s = days($("c-last").value, -(late + S.lasts)); $("c-stop").value = s < S.day ? S.day : s; told(); } };
    var foot = put($("c-foot"), button("Close", "", function () { ivnKit.closeDialog($("d-cell")); }));
    o.buttons.forEach(function (b) {
      foot.appendChild(button(b[0], b[2] ? "ivn-btn-primary" : "", function () {
        if (b[1] !== "undo" && b[1] !== "Take out" && o.can.like && $("c-like").value.trim() && !S.box.like) { ivnKit.toast("Pick the similar item from the list under the box.", { kind: "error" }); $("c-like").focus(); return; }
        ivnKit.closeDialog($("d-cell"));
        if (b[1] === "undo") { save([], [o.line.name]); return; }
        if (b[1] === "colors") {      /* the days of its colors' own lines; what else stands on them stays */
          var last_ = $("c-last").value, from_ = $("c-from").value, like_ = S.box.like !== (o.like || "") ? S.box.like : null;
          save(o.colors.map(function (l) { return { item: o.item, color: l.color, cluster: l.cluster, store: "", does: "Add", seen: o.seen, from_date: from_ === (o.from || "") ? l.from_date : from_, stop_on: l.stop_on && last_ === (o.last || "") ? l.stop_on : "", last_day: last_ === (o.last || "") ? l.last_day : last_, similar_item: like_ == null ? l.similar_item : like_ }; }), [], function (made) { if (made) ivnKit.toast("The days of " + many(made, "color") + " are changed. Nothing happens until it is sent and approved."); }); return;
        }
        var add = b[1] === "Add", x = { item: o.item, cluster: o.at.cluster || "", store: o.at.store || "", does: b[1], seen: o.seen };
        if (add) {
          x.from_date = b[3] || $("c-from").value; x.similar_item = o.can.like ? S.box.like : o.like || ""; if (x.similar_item && x.similar_item !== o.item) S.like[o.item] = x.similar_item;
          /* its season's end goes with it: a last day typed or kept; a stop kept only beside the last day it was given with, else worked out from that day */
          if (b[4]) { x.color = b[4]; x.similar_item = o.item; }      /* the new sizes of one color start like the style's own */
          if (o.can.last && !b[3]) { x.last_day = $("c-last").value; x.stop_on = o.stop && x.last_day === (o.last || "") ? o.stop : ""; }
        } else if (follows(x)) x.similar_item = ""; else { x.stop_on = $("c-stop").value; x.last_day = o.can.last ? $("c-last").value : ""; }
        save([x], [], function (made) { if (made) ivnKit.toast(S.view === "store" ? "Added to your change. Nothing happens until you send it, above the list, and it is approved." : "Added to this change. Nothing happens until it is sent and approved."); });
      }));
    });
    ivnKit.openDialog($("d-cell"));
  }
  function openCell(row, k) {
    var c = row[8][k], f = figs(c), s = full(c[0]), m = mineAt(row, k), x = more(c), cl = S.grid.clusters[k], w = sent(c), now = standing(c[0])[0] + ".", bs = [], can = {}, free = S.plans && !w, days_ = said(S.grid.from) + " to " + said(S.grid.to);
    if (!s[0] && f[ORDERING]) now += " " + many(f[ORDERING], "store orders", "stores order") + " it all the same.";
    (x.w || []).forEach(function (o) { now += " " + others(o) + " (" + o[6] + ")."; });
    if (x.coming) now += " Another change, not in the range yet, adds it by color: " + x.coming.join(", ") + ".";
    if (x.colors) now += " In range by color: " + x.colors.join(", ") + ", each by a line of its own.";
    var hues = colorsMine(row, k).filter(function (l) { return l.does === "Add"; }); colorsMine(row, k).forEach(function (l) { now += " In this change: " + l.color + ", " + pending(l).charAt(0).toLowerCase() + pending(l).slice(1).replace(", not sent yet", "."); });
    if (m) now += " In this change: " + pending(m).replace(", not sent yet", ".");
    var own = x.own ? Object.keys(x.own).map(function (p) { return p + (x.own[p] ? " has it" : " does not have it") + ", by its own line"; }).join("; ") + ". " : "";
    if (free) {
      if (m) bs.push(["Undo this line", "undo"]);
      if (x.fresh) { can.like = true; bs.push(["Start its new sizes", "Add", false, S.day]); }
      for (var hue in x.fresher || {}) bs.push(["Start the new sizes of " + hue, "Add", false, S.day, hue]);
      if (s[0] && !s[1]) { can.stop = can.last = true; if (s[2]) bs.push(["Keep it in its range", "Add", false, S.day]); bs.push([s[2] ? "Change its days" : "Take out of " + cl[0], "Take out", true]); }
      else if (s[0]) { can.from = can.stop = can.last = true; can.like = quietAt(row, k); bs.push(["Take it out again", "Take out"]); bs.push(["Change its first day", "Add", true]); }
      else if (!row[9]) { now += " It is disabled or past its end of life, so nothing can order it."; if (f[ORDERING]) { can.stop = true; bs.push(["Stop ordering it", "Take out"]); } }
      else { can.from = can.last = true; can.like = quietAt(row, k); if (f[ORDERING]) { can.stop = true; bs.push(["Stop ordering it in " + (f[ORDERING] === 1 ? "this store" : "these " + f[ORDERING] + " stores"), "Take out"]); }
        if (byColor(row, k)) { now += " Adding the whole style too would plan it twice: it brings every color that has no line."; bs.push(["Add the whole style too", "Add"]); if (hues.length) bs.push(["Change its colors' days", "colors", true]); }
        else bs.push(["Add to " + cl[0], "Add", true]); }
    }
    openBox({ title: row[1] + " in " + cl[0] + " (" + many(cl[1], "store") + ")", now: now, item: row[0], at: { cluster: cl[0] }, seen: seen(c), line: m, lead: row[7], fresh: !!x.fresh, can: can, colors: hues, buttons: bs, like: x.fresh && !quietAt(row, k) ? row[0] : likeOf(row) || (x.fresh ? row[0] : ""), from: m && m.from_date || s[1] || (hues[0] || {}).from_date, stop: m && m.stop_on || (s[2] > S.day ? s[2] : ""), last: m && m.last_day || s[3] || (hues[0] || {}).last_day,
      figs: (f[SOLD] > 0 ? sales(f, cl[1]) + ", " + days_ + ": " + rate(f, cl[1]) + "." : "Sold none in these stores, " + days_ + ".") + " " + (f[STOCK] ? n(f[STOCK]) + " in stock" : "None in stock") + (f[COMING] ? " and " + n(f[COMING]) + " on order" : "") + " in these stores." + (f[DRY] ? " It ran out in " + many(f[DRY], "store") + ", so it could have sold more." : "") + worthWords(f),
      stores: (x.fresh ? "Made since its range was planned, with no reorder level here: " + x.fresh.join(", ") + ". Add it again and each starts like the similar item: the style itself, unless you pick another. The sizes ordered already keep their levels. " : "") + (x.fresher ? "Made since its color was planned, with no reorder level here: " + newSizes([], x.fresher).join(", ") + ". " : "") + own + (w ? "It waits for its approver, so it cannot be changed here now. Take it back under Range change, on Planning. " : "") + (!S.plans ? "Changes are made by a range planner. " : "") });
    byStore(row, k);
  }
  function byStore(row, k) {      /* the stores of the cell, one by one: which sold it, which order it, which ran out */
    var asked = S.asked = {}; if (S.grid.unread) return;
    post("item", about({ item: row[0], cluster: S.grid.clusters[k][0] })).then(function (a) {
      if (S.asked !== asked || a.state !== "ok" || !a.stores.some(function (s) { return s[1] || s[3] || s[4] || s[5]; })) return;      /* nothing at any of them: said above already */
      var box = put($("c-by")), t = make("table", "rng-by"), h = make("tr"); ["Store", "Sold", "A week", "In stock", "On order", ""].forEach(function (x, i) { h.appendChild(make("th", i && i < 5 ? "is-num" : "", x)); }); t.appendChild(h);
      a.stores.forEach(function (s) { var tr = make("tr"), td = make("td", "", s[0]); td.dir = "auto"; tr.appendChild(td); [1, 2, 3, 4].forEach(function (i) { tr.appendChild(make("td", "is-num", n(s[i]))); }); tr.appendChild(make("td", "ivn-muted", [s[5] ? "ordered" : "not ordered", s[6] ? "ran out" : ""].filter(Boolean).join(", "))); t.appendChild(tr); });
      box.appendChild(t); show("c-by", true);
    });
  }
  function search(input, pick) {
    ivnKit.linkSearch(input, { emptyText: "No item that sold in these days matches", onPick: function (it) { pick(it.value); }, search: function (t) {
      t = t.toLowerCase(); return Promise.resolve(((S.view === "store" ? S.one : S.grid) || { rows: [] }).rows.filter(function (r) { var sold = S.view === "store" ? r[8] && r[8][0] > 0 : !quiet(r); return (sold || S.box.own === r[0]) && (r[1] + " " + r[0]).toLowerCase().indexOf(t) >= 0; }).slice(0, 20).map(function (r) { return { value: r[0], label: r[1], description: r[0] }; }));
    } });
    input.addEventListener("input", function () { if (!input.value) pick(""); });
  }
  function chooseLike(row) {
    var like = likeOf(row);
    openBox({ title: "A similar item for " + row[1], now: like ? "starts like " + called(like) + "." : "none chosen.", item: row[0], at: {}, can: { like: true }, like: like, buttons: [], figs: "" });
    $("c-foot").appendChild(button("Use this item", "ivn-btn-primary", function () {
      if (S.box.like === row[0]) { ivnKit.toast("Pick another item than itself."); return; }
      S.like[row[0]] = S.box.like; ivnKit.closeDialog($("d-cell"));
      var lines = []; for (var k in S.mine) { var x = S.mine[k]; if (x.item === row[0] && (!x.color || !x.similar_item) && x.does === "Add" && !x.store) { var at = S.grid.clusters.map(function (c) { return c[0]; }).indexOf(x.cluster); if (at >= 0) lines.push({ item: x.item, color: x.color || "", cluster: x.cluster, store: "", does: "Add", from_date: x.from_date, stop_on: x.stop_on, last_day: x.last_day, similar_item: S.box.like, seen: seen(row[8][at]) }); } }
      if (lines.length) save(lines, []); else { draw(); if (S.box.like) ivnKit.toast("It is kept with the item once you add it to a cluster."); }
    }));
  }

  /* ── many rows ── */
  function ticked() { var k = Object.keys(S.sel).length; $("ticked").textContent = k ? many(k, "row") + " ticked" : "No rows ticked"; $("add-to").disabled = $("take-out").disabled = !k; }
  function openMany(does) {
    var add = does === "Add", items = Object.keys(S.sel), box = put($("m-clusters")); S.many = does;
    $("m-title").textContent = (add ? "Add " : "Take out ") + many(items.length, "item") + (add ? " to" : " of"); $("m-day-l").textContent = add ? "In their range from" : "Stop ordering on"; $("m-day").value = S.day; $("m-last").value = ""; show("m-last-f", add); $("m-do").textContent = add ? "Add" : "Take out";
    S.grid.clusters.forEach(function (c, k) { var l = make("label", "rng-tick"), i = make("input"); i.type = "checkbox"; i.value = k; i.addEventListener("change", count); l.appendChild(i); l.appendChild(make("span", "", c[0] + " (" + many(c[1], "store") + ")")); box.appendChild(l); });
    count(); ivnKit.openDialog($("d-many"));
  }
  function manyLines() {
    var add = S.many === "Add", out = [], off = [], hues = 0, ours = 0, ks = Array.prototype.filter.call(document.querySelectorAll("#m-clusters input"), function (i) { return i.checked; }).map(function (i) { return +i.value; });
    Object.keys(S.sel).forEach(function (code) {
      var row = byCode(code); if (!row) return;
      ks.forEach(function (k) {
        var c = row[8][k], s = full(c[0]), m = mineAt(row, k); if (sent(c) || add && !row[9]) return; if (add && byColor(row, k)) { hues += 1; ours += colorsMine(row, k).length ? 1 : 0; return; }
        if (add && s[0] && !s[2] && $("m-last").value) { out.push({ item: code, cluster: S.grid.clusters[k][0], store: "", does: "Take out", seen: seen(c), from_date: "", stop_on: "", last_day: $("m-last").value, similar_item: "" }); return; }      /* in the range already: what is new is its last day */
        if (add ? s[0] && !s[2] : !s[0] && !figs(c)[ORDERING]) { if (m && (m.does === "Add") !== add) off.push(m.name); return; }      /* the range says so already: the line that said otherwise goes */
        out.push({ item: code, cluster: S.grid.clusters[k][0], store: "", does: S.many, seen: seen(c), from_date: add ? $("m-day").value : "", stop_on: add ? "" : $("m-day").value, last_day: add ? $("m-last").value : "", similar_item: add && quietAt(row, k) ? likeOf(row) : "" });
      });
    });
    return [ks, out, off, hues, ours];
  }
  function count() {
    var m = manyLines(), stores = m[0].reduce(function (a, k) { return a + S.grid.clusters[k][1]; }, 0), left = Object.keys(S.sel).length * m[0].length - m[1].length - m[2].length - m[3];
    $("m-count").textContent = m[0].length ? many(Object.keys(S.sel).length, "item") + ", " + many(m[0].length, "cluster") + ": " + many(stores, "store") + "." + (m[2].length ? " " + many(m[2].length, S.many === "Add" ? "is in the range as it stands: the line of this change that takes it out comes off" : "is only being added by this change, not in the range yet: its line comes off, whatever day you give", S.many === "Add" ? "are in the range as they stand: the lines of this change that take them out come off" : "are only being added by this change, not in the range yet: their lines come off, whatever day you give") + "." : "") + (left ? " " + many(left, "is so already or waits for approval, and is left as it is", "are so already or wait for approval, and are left as they are") + "." : "") : "Tick at least one cluster.";
    if (m[3]) $("m-count").textContent += " " + many(m[3], "is planned color by color there, and its colors stay as they are", "are planned color by color there, and their colors stay as they are") + "." + (m[4] ? " To change " + (m[4] === 1 ? "it" : "one") + ", press its cell." : "");
    var ends = S.many === "Add" ? m[1].filter(function (x) { return x.does !== "Add"; }).length : 0; if (ends) $("m-count").textContent += " " + many(ends, "is in the range already and gets", "are in the range already and get") + " this last day alone.";
    $("m-do").disabled = !m[1].length && !m[2].length;
  }

  /* ── a spreadsheet's rows ── */
  function openPaste() { $("p-text").value = ""; $("p-count").textContent = ""; $("p-do").disabled = true; $("p-start").checked = false; show("p-start-f", S.view === "cluster" && !!S.grid && !S.change && !$("first").hidden); ivnKit.openDialog($("d-paste")); $("p-text").focus(); }
  function parse(text) {      /* {heads: the clusters' columns, rows: [code, [answers], similar item, date, last day]} */
    var lines = text.split(/\r\n|\r|\n/).filter(function (l) { return l.trim(); }), cut = lines[0] && lines[0].indexOf("\t") < 0 ? (lines[0].indexOf(";") >= 0 ? ";" : ",") : "\t";
    var until = -1, cells = lines.map(function (l) { return l.split(cut).map(function (c) { return c.trim().replace(/^"(.*)"$/, "$1").replace(/""/g, '"'); }); }), top = cells.shift() || [], like = -1, day = -1, cols = [];
    top.forEach(function (h, i) { if (!i) return; if (/similar/i.test(h)) like = i; else if (/^(date|day|from|in (its |their )?range from)$/i.test(h)) day = i; else if (/^(last day( in (its|their) range)?|until|to)$/i.test(h)) until = i; else if (h) cols.push(i); });
    return { heads: cols.map(function (i) { return top[i]; }), rows: cells.filter(function (c) { return c[0]; }).map(function (c) { return [c[0], cols.map(function (i) { return c[i] || ""; }), like < 0 ? "" : c[like] || "", day < 0 ? "" : c[day] || "", until < 0 ? "" : c[until] || ""]; }) };
  }
  function paste() {
    var p = parse($("p-text").value), first = $("p-start").checked, at = 0, made = [], same = 0, off = 0, wrong = []; ivnKit.closeDialog($("d-paste"));
    (function next() {
      if (at && at >= p.rows.length) {
        note(""); if (made.length) S.last = made; var seen_ = {}; wrong = wrong.filter(function (w) { if (seen_[w]) return false; seen_[w] = 1; return true; });
        say(made.length ? many(made.length, "line") + " added to this change" : off ? "This change was corrected" : "Nothing was added", [off ? many(off, "line") + " you had here " + (off === 1 ? "was" : "were") + " taken off: your rows now say what the range does." : "", same ? many(same, "answer is", "answers are") + " as the range says already." : "", wrong.length ? many(wrong.length, "thing needs", "things need") + " a look, and " + (wrong.length === 1 ? "was" : "were") + " left out:" : "", wrong.length ? wrong.slice(0, 100) : null, made.length ? "Check the lines, then send the change for approval. Undo takes them all off again." : ""]);
        load(); return;
      }
      note("Reading your rows: " + n(at) + " of " + n(p.rows.length) + ".");
      post("paste", about({ starting: first ? 1 : 0, heads: p.heads, rows: p.rows.slice(at, at + CHUNK) })).then(function (a) {
        if (a.state !== "ok") { note(a.why || "Your rows could not be read. Try again.", null, true); if (made.length) load(); return; }
        if (a.change) { S.change = a.change; S.fresh = false; } made = made.concat(a.put.map(function (x) { return x.name; })); same += a.same; off += a.taken_off; wrong = wrong.concat(a.wrong); at += CHUNK; next();
      });
    })();
  }

  /* ── one store ── */
  function storeMine(row) { var own = S.mine[key(row[0], "", S.one.store)]; if (own) return own; return S.one.member.map(function (c) { return S.mine[key(row[0], c, "")]; }).filter(Boolean)[0]; }
  function hues(row) { var out = []; for (var i in S.mine) { var x = S.mine[i]; if (x.item === row[0] && x.color && (x.store === S.one.store || !x.store && S.one.member.indexOf(x.cluster) >= 0)) out.push(x); } return out; }      /* this change's lines for one color of it, here */
  function levels(row) {
    var f = row[8], sizes = row[4]; if (!f || !f[4]) return "None";
    var span = function (a, b) { return a === b ? n(a) : n(a) + " to " + n(b); }, figures = "level" + (row[3] ? "s of " : " ") + span(f[6], f[7]) + ", order" + (row[3] ? "s of " : " ") + span(f[8], f[9]);
    return row[3] ? (f[4] >= sizes ? "All " + many(sizes, "size") : n(f[4]) + " of " + many(sizes, "size")) + ": " + figures : figures.charAt(0).toUpperCase() + figures.slice(1);
  }
  function storeColors(row) { return Object.keys(row[14] || {}).filter(function () { return ownSizes(row) || row[15]; }); }      /* the colors whose new sizes are started here: the store's own lines bring them */
  function ownSizes(row) { return row[7].indexOf("") >= 0 || !S.all.length; }      /* its new sizes are started here: the store's own line brings it, or she plans no cluster */
  function know(row) {      /* [kind, words] */
    var s = full(row[5]), f = row[8] || [0, 0, 0, 0, 0, 0], m = storeMine(row), w = row[6], late = (row[9] || S.usual) + S.ahead, there = n(f[2]) + " in stock and " + n(f[3]) + " on order.";
    if (m) return [follows(m) ? "follow" : m.does === "Add" ? "join" : "leave", pending(m) + (m.store ? "" : ", with " + m.cluster) + "."];
    var mine = hues(row), names = mine.map(function (x) { return x.color; }).filter(function (c, k, all) { return all.indexOf(c) === k; }).sort(); if (mine.length) return [mine[0].does === "Take out" ? "leave" : "join", (mine[0].does === "Take out" ? "Taking out " : "Adding ") + some(names) + ", not sent yet" + (mine.some(function (x) { return x.store; }) ? ", with a line of this store's own" : "") + "."];
    if (w.length) return [w[0][1] ? "join" : "leave", others(w[0]) + " (" + w[0][6] + ")."];
    if (s[2]) return ["leave", stops(s[2], s[3]) + ". " + there];
    if (Object.keys(row[14] || {}).length) return ["look", "New size with no level: " + newSizes(row[12], row[14]).join(", ") + "." + (storeColors(row).length ? "" : " Start it under By cluster.")];
    if ((row[12] || []).length) return ["look", "New size with no level: " + row[12].join(", ") + "." + (ownSizes(row) ? "" : " Start it under By cluster.")];
    if (s[0] && s[1]) return ["join", "Joins on " + said(s[1]) + ". Its reorder levels start on " + said(days(s[1], -late)) + "."];
    if (!s[0] && (row[13] || []).length) return ["", "In range by color: " + some(row[13]) + "."];
    if (!s[0] && f[4]) return ["look", "Ordered here, though it is not in this store's range."];
    if (!s[0] && f[0] > 0) return ["", "Sold here, and not in its range."];
    if (S.one.unread) return ["", "Its sales are being read."];      /* nothing is said of sales that were not read */
    if (s[0] && !(f[0] > 0)) return ["look", "In its range, and sold none in these days."];
    if (f[5]) return ["look", "It ran out on some days: it could have sold more."];
    return ["", ""];
  }
  var STORE_FILTERS = [["all", "At this store"], ["every", "Every item"], ["coming", "Changes coming"], ["look", "Needs a look"]];
  function drawStore(top) {
    var g = S.one, rows = g.rows, sold = 0, week = 0, inside = 0, coming = 0; S.index = {}; rows.forEach(function (r) { S.index[r[0]] = r; });
    rows.forEach(function (r) { var f = r[8]; if (f) { sold += f[0]; week += f[1] * 7; } inside += full(r[5])[0] ? 1 : 0; var k = know(r)[0]; coming += k === "join" || k === "leave" || k === "follow" ? 1 : 0; });
    $("member").textContent = g.member.length ? g.store + " is in " + g.member.join(", ") + ". A line for this store only wins over its cluster's." : g.store + " is in no cluster yet: it has only the lines you give it here.";
    var mine = Object.keys(S.mine).length, name = (g.drafts || []).filter(function (d) { return d[0] === S.change; })[0]; show("store-change", S.plans && mine > 0);
    $("store-lines").textContent = "Your change" + (name ? " " + name[1] : "") + " has " + many(mine, "line") + ", not sent yet.";
    var cards = put($("cards")); [["Items in its range", n(inside)], ["Sold in these days", g.unread ? "…" : n(sold)], ["A week", g.unread ? "…" : n(Math.round(week * 10) / 10)], ["Changes coming or waiting", n(coming)]].forEach(function (c) { var d = make("div", "ivn-card"); d.appendChild(make("b", "", c[1])); d.appendChild(make("span", "ivn-muted", c[0])); cards.appendChild(d); });
    put($("store-filters")); STORE_FILTERS.forEach(function (f) { $("store-filters").appendChild(chip(f[1], S.storeFilter === f[0], function () { S.storeFilter = f[0]; drawStore(true); })); });
    var tr = put($("store-heads")); [["Item"], ["In its range by"], ["Sold", 1], ["A week", 1], ["In stock", 1], ["On order", 1], ["Reorder levels"], ["What to know"], [""]].forEach(function (h) { var th = make("th", h[1] ? "is-num" : "", h[0]); th.scope = "col"; tr.appendChild(th); });
    var q = $("store-q").value.trim().toLowerCase(), shown = rows.filter(function (r) { var k = know(r)[0]; return (!q || (r[1] + " " + r[0]).toLowerCase().indexOf(q) >= 0) && (S.storeFilter === "every" || S.storeFilter === "all" && (q || r[10]) || (S.storeFilter === "look" ? k === "look" : k === "join" || k === "leave" || k === "follow")); });
    storeTable.set(shown, top); $("store-foot").textContent = n(shown.length) + " of " + many(rows.length, "item") + " shown. An item this store has none of is found by its name, or under Every item. Sold and the reorder levels are the figures of the report Reorder Levels by Store, " + said(g.from) + " to " + said(g.to) + ". A week goes by the days since the item came, or by the days it was in stock where it was gone for a third of them or more.";
  }
  function storeRow(row) {
    var tr = make("tr"), f = row[8] || [0, 0, 0, 0], k = know(row), s = full(row[5]), by = row[7].map(function (c) { return c || "This store only"; }).join(", "), td = make("td"), m = storeMine(row);
    tr.appendChild(itemCell(row[0], row[1], row[2], row[0] === row[1] ? "" : row[0]));
    td.appendChild(s[0] ? pill(by, "green") : (row[13] || []).length ? pill("In range by color", "green") : pill(row[7].length && row[7][0] === "" ? "Taken out here only" : "Not in its range", "")); tr.appendChild(td);
    [n(f[0]), n(Math.round(f[1] * 70) / 10), n(f[2]), n(f[3])].forEach(function (v) { tr.appendChild(make("td", "is-num", v)); });
    tr.appendChild(make("td", "", levels(row))); td = make("td"); if (k[1]) { if (k[0] && k[0] !== "follow") td.appendChild(pill(k[0] === "join" ? "Joins" : k[0] === "leave" ? "Leaves" : "Look", k[0] === "join" ? "blue" : "orange")); var w = make("div", "rng-know", k[1]); w.dir = "auto"; w.title = k[1]; td.appendChild(w); } tr.appendChild(td);
    td = make("td");
    if (S.plans && buyView.lines(row[0]).length) td.appendChild(button("Its first order", "ivn-btn-sm", function () { buyView.one(row[1], row[0]); }));
    if (S.plans && m && m.store) td.appendChild(button("Undo", "ivn-btn-sm", function (e) { e.target.disabled = true; save([], [m.name]); }));
    else if (S.plans && !m && !buyView.lines(row[0]).length && !row[6].some(function (x) { return x[5]; })) if (s[0] || row[11] || row[15]) td.appendChild(button(s[0] && (row[12] || []).length && ownSizes(row) || storeColors(row).length ? "Start its new sizes" : row[15] && !s[0] ? "Change this store's own line" : s[0] ? "Take out for this store only" : "Add for this store only", "ivn-btn-sm", function () { openStoreCell(row); }));
    tr.appendChild(td); return tr;
  }
  function openStoreCell(row) {
    var s = full(row[5]), f = row[8] || [0, 0, 0, 0], none = !(f[0] > 0) && !f[4], fresh = s[0] && (row[12] || []).length && ownSizes(row), can = s[0] ? { stop: true, last: true, like: !!fresh } : { from: true, last: true, like: none, stop: f[4] > 0 }, bs = [];
    if (!s[0] && f[4]) bs.push(["Stop ordering it here", "Take out"]);
    if (fresh) bs.push(["Start its new sizes", "Add", false, S.day]);
    storeColors(row).forEach(function (hue) { bs.push(["Start the new sizes of " + hue, "Add", false, S.day, hue]); });
    if (row[15] && S.one.member.length) bs.push(["Follow its cluster again", "Follow its cluster"]);
    bs.push([s[0] ? "Take out for this store only" : "Add for this store only", s[0] ? "Take out" : "Add", true]);
    openBox({ title: row[1] + " at " + S.one.store + " only", now: standing(row[5])[0] + (s[0] ? ", by " + row[7].map(function (c) { return c || "this store's own line"; }).join(", ") : "") + ".", figs: n(f[0]) + " sold here, " + said(S.one.from) + " to " + said(S.one.to) + ". " + n(f[2]) + " in stock and " + n(f[3]) + " on order.",
      fresh: fresh, stores: (!s[0] && (row[13] || []).length ? "It is in range by color here: " + row[13].join(", ") + ". Adding it for this store brings every color. " : "") + (fresh ? "Made since its range was planned, with no reorder level here: " + row[12].join(", ") + ". " : "") + (row[15] && S.one.member.length ? "This store has a line of its own for it, which wins over " + S.one.member.join(", ") + "'s until you press Follow its cluster again." : "A store's own line wins over its cluster's."), item: row[0], at: { store: S.one.store }, seen: [row[5] == null ? null : row[5], row[6]], lead: row[9], can: can, like: S.like[row[0]] || (fresh && !none ? row[0] : ""), buttons: bs });
  }

  /* ── loading ── */
  function load(top, then) {      /* then: said once the page is drawn again, so it is not wiped */
    var job = ++S.job; if (!S.group) return; if (S.view === "cluster" && !S.clusters.length) { show("plan", false); show("first", false); show("strip", false); show("banner", false); note(S.elsewhere || (S.all.length ? "Pick a cluster above." : "Make your store clusters first, under Store cluster: open Planning and press Set-up.")); return; }
    if ($("compare").value === "pick" && !period()) return;
    if (!(S.grid || S.one || S.buy)) note("Opening…");
    var store = S.view === "store", buying = S.view === "buy"; if (buying && !S.buyAt) { show("plan", false); note(S.elsewhere || "Pick a cluster above."); return; }
    post(store ? "store" : buying ? "buy" : "grid", about(store ? { store: $("store").value } : buying ? { cluster: S.buyAt } : {})).then(function (a) {
      if (job !== S.job) return;
      if (a.state !== "ok") { ["plan", "one", "first", "strip", "banner"].forEach(function (x) { show(x, false); }); note(a.why || "It could not be opened.", a.state === "slow" ? function () { load(top); } : null); return; }
      note(""); S[store ? "one" : buying ? "buy" : "grid"] = a; S.change = a.change; remember(a.lines, true); S.reading = a.left > 0; show("one", store);
      if (!S.picked && a.days) { $("compare").value = "pick"; $("from").value = a.from; $("to").value = a.to; show("dates", true); }      /* the days her change is compared with */ show("plan", !store); show("buy", buying); show("grid-card", !buying); if (!store && !buying) brands();
      $("read-at").textContent = a.read_at ? "Sales and stock read on " + said(a.read_at.slice(0, 10)) + " at " + a.read_at.slice(11, 16) + (a.left ? "." : " from " + (store ? "this store" : many(a.stores, "store")) + ".") : ""; show("again", !!a.read_at);
      if (!store && !buying && S.start && !a.unread) suggestNew();
      if (buying) { show("panel", true); $("plan").classList.toggle("is-wide", false); buyView.load(a, top); drawPanel(); } else draw(top); if (then) then(); if (!store) askMade(); if (a.left) read(false); else if (!store && !buying) askWorth(job);
    });
  }
  function askWorth(job) {      /* what the category sold for and cost, once its stores are read; asked once for each reading */
    var k = [S.group, S.grid.from, S.grid.to, S.grid.money, S.grid.read_at].join("|"); if (S.grid.unread || !S.grid.money || S.grid.worth && !S.worthNew || S.worthFor === k) return; S.worthFor = k;
    post("worth", about(S.worthNew ? { again: 1 } : {})).then(function (a) { S.worthNew = false; if (a.state === "ok" && job === S.job && S.view === "cluster" && !S.saves.length) load(); });      /* without it the grid stands as it is */
  }
  function read(again) {      /* asks until every store is read; the page can be used meanwhile, or closed: what was read is kept */
    var job = S.job, since = "", store = S.view === "store", left = S.view === "buy" ? S.buy.clusters.slice() : null; show("again", false);
    (function next() {
      var which = store ? { store: $("store").value } : left ? { clusters: left.slice(0, 8) } : {}; which.since = since; which.again = again;      /* the server takes eight clusters a call */
      post("read", about(which)).then(function (a) {
        if (job !== S.job) return;
        if (a.state !== "ok") { S.reading = false; show("again", true); note(a.why || "The sales could not be read.", function () { note(""); read(again); }); draw(); return; }
        since = a.since; if (a.done >= a.of && left && left.length > 8) { left = left.slice(8); next(); return; }
        if (a.done >= a.of) { S.reading = false; load(); return; }
        $("read-at").textContent = "Reading sales: " + n(a.done) + " of " + many(a.of, "store") + ". You can keep working."; next();
      });
    })();
    $("read-at").textContent = "Reading sales…";
  }
  function readAll(clusters, done, failed) {      /* the sales of these clusters' stores, for a view that shows one of them */
    var since = "";
    (function next() { post("read", about({ clusters: clusters, since: since })).then(function (a) { if (a.state !== "ok") { failed(a.why || "The sales could not be read. Try again."); return; } since = a.since; if (a.done >= a.of) done(); else next(); }); })();
  }
  function drawPickers() {
    var box = put($("clusters")), fit = S.all.filter(function (c) { return !c[2] || c[2] === S.group || within(c[2], S.group) || within(S.group, c[2]); });
    var one = put($("buy-cluster")); fit.forEach(function (c) { one.appendChild(option(c[0], c[0] + ", " + many(c[1], "store"))); }); if (!fit.some(function (c) { return c[0] === S.buyAt; })) S.buyAt = S.clusters[0] || (fit[0] || [""])[0]; one.value = S.buyAt;
    if (!fit.length) box.appendChild(make("span", "ivn-muted", S.all.length ? "No cluster is for this item group. Make one under Store cluster: open Planning and press Set-up." : S.elsewhere || "Make your store clusters first, under Store cluster: open Planning and press Set-up."));
    fit.forEach(function (c) {
      var on = S.clusters.indexOf(c[0]) >= 0; box.appendChild(chip(c[0] + " (" + n(c[1]) + ")", on, function () {
        if (on) S.clusters = S.clusters.filter(function (x) { return x !== c[0]; }); else if (S.clusters.length >= S.most) { ivnKit.toast("The page shows " + S.most + " clusters at once. Take one off first."); return; } else S.clusters.push(c[0]);
        S.clusters.sort(); S.prices = {}; drawPickers(); load(true); }));
    });
  }
  function within(a, b) { var x = S.tree[a], y = S.tree[b]; return x && y && x[0] >= y[0] && x[1] <= y[1]; }      /* a is under b */
  function pickGroup(g, first) {      /* first: the cluster the page was opened from, shown whatever its name */
    S.group = g; S.grid = S.one = S.buy = null; S.start = null; S.startFor = {}; S.startChange = ""; S.prices = {}; S.sel = {}; S.like = {}; S.filter = S.storeFilter = "all"; S.brand = S.title = S.attr = S.asking = S.cls = $("cls").value = ""; S.made = null; madeOf(); S.last = [];
    S.clusters = S.all.filter(function (c) { return !c[2] || c[2] === g || within(c[2], g) || within(g, c[2]); }).map(function (c) { return c[0]; }); if (S.clusters.indexOf(first) > 0) S.clusters.unshift(S.clusters.splice(S.clusters.indexOf(first), 1)[0]); S.clusters = S.clusters.slice(0, S.most).sort(); drawPickers();
  }
  function brands() { var b = {}, sel = put($("brand")); S.grid.rows.forEach(function (r) { if (r[2]) b[r[2]] = 1; }); sel.appendChild(option("", "Every brand")); Object.keys(b).sort().forEach(function (x) { sel.appendChild(option(x, x)); }); sel.value = S.brand; sel.hidden = Object.keys(b).length < 2; }
  function view(v) { S.view = v; $("see-buy").setAttribute("aria-pressed", v === "buy" ? "true" : "false"); show("buy-pick", v === "buy"); $("see-clusters").setAttribute("aria-pressed", v === "cluster" ? "true" : "false"); $("see-store").setAttribute("aria-pressed", v === "store" ? "true" : "false"); show("store-pick", v === "store"); show("cluster-pick", v === "cluster"); ["plan", "one", "first", "strip", "banner"].forEach(function (x) { show(x, false); }); load(true); }

  function opened(a, q) {
    if (a.state !== "ok") { note(a.why || (a.state === "late" ? "This page was open for a long time. Open Range plan again." : "Open Range plan in iVendNext Desk.")); return; }
    ["t", "plans", "user", "home", "usual", "lasts", "ahead", "days", "most", "elsewhere"].forEach(function (k) { S[k] = a[k]; }); S.day = a.today; S.all = a.clusters; S.change = q.get("change") || "";
    if (a.theme) ivnKit.applyTheme(a.theme); ivnKit.applyDir(a.lang);
    S.tree = {}; var stack = [], at = 0; a.groups.forEach(function (g) { while (stack.length > g[1]) S.tree[stack.pop()][1] = at; S.tree[g[0]] = [++at, 0]; stack.push(g[0]); }); while (stack.length) S.tree[stack.pop()][1] = at;
    $("group").appendChild(option("", "Pick an item group")); a.groups.forEach(function (g) { $("group").appendChild(option(g[0], new Array(g[1] + 1).join("\u00a0\u00a0") + g[0])); }); a.stores.forEach(function (s) { $("store").appendChild(option(s, s)); });
    Array.prototype.forEach.call(document.querySelectorAll(".planner"), function (e) { e.hidden = !S.plans; }); show("pickers", true);
    var g = a.group; if (!g) try { g = window.localStorage.getItem("rng:group") || ""; } catch (e) { g = ""; }
    if (!S.tree[g]) g = ""; $("group").value = g; if (g) pickGroup(g, q.get("cluster")); else drawPickers();
    if (S.elsewhere) view("store"); if (!g) { show("first", true); put($("first"), make("div", "ivn-empty-title", "Pick an item group"), make("p", "", "The page shows one category at a time.")); } else if (!S.elsewhere) load(true);
  }
  function start() {
    var hash = window.location.hash || "", ctx = hash.indexOf("#ctx=") === 0 ? hash.slice(5) : "", q = new URLSearchParams(window.location.search);
    if (window.history.replaceState) window.history.replaceState(null, "", window.location.pathname);
    gridTable = Table($("wrap"), $("body"), ROW, drawRow); storeTable = Table($("store-wrap"), $("store-body"), STORE_ROW, storeRow); $("wrap").addEventListener("scroll", askPrices);
    $("group").addEventListener("change", function () { if (!this.value) return; $("s-from").value = $("s-last").value = ""; try { window.localStorage.setItem("rng:group", this.value); } catch (e) { /* a private window keeps nothing */ } show("first", false); pickGroup(this.value); load(true); });
    $("store").addEventListener("change", function () { S.one = null; load(true); });
    $("compare").addEventListener("change", function () { S.picked = true; show("dates", this.value === "pick"); if (this.value === "pick") { $("from").value = days(S.day, -S.days); $("to").value = days(S.day, -1); } else load(); });
    $("use-dates").addEventListener("click", function () { if (!period() || $("from").value > $("to").value) { note("Give the first day, and a last day after it.", null, true); return; } S.picked = true; load(); if (S.view === "buy" && buyView.state.rows.some(function (r) { return r.first; })) ivnKit.toast("The sizes and the weeks of this change's first orders are worked out again from these dates."); });
    $("see-clusters").addEventListener("click", function () { view("cluster"); }); $("see-store").addEventListener("click", function () { view("store"); }); $("see-buy").addEventListener("click", function () { view("buy"); });
    $("buy-cluster").addEventListener("change", function () { S.buyAt = this.value; load(true); }); buyView.start();
    $("again").addEventListener("click", function () { S.worthNew = true; read(true); });
    $("q").addEventListener("input", function () { S.q = this.value.trim().toLowerCase(); drawGrid(true); }); $("store-q").addEventListener("input", function () { drawStore(true); });
    $("brand").addEventListener("change", function () { S.brand = this.value; drawGrid(true); }); $("sort").addEventListener("change", function () { S.sort = this.value; drawGrid(true); }); $("cls").addEventListener("change", function () { S.cls = this.value; drawGrid(true); });
    ["attr", "buy-attr"].forEach(function (id) { $(id).addEventListener("change", function () { S.attr = this.value; ["attr", "buy-attr"].forEach(function (x) { $(x).value = S.attr; }); draw(true); }); });
    $("add-to").addEventListener("click", function () { openMany("Add"); }); $("take-out").addEventListener("click", function () { openMany("Take out"); });
    $("m-do").addEventListener("click", function () { var l = manyLines(); ivnKit.closeDialog($("d-many")); save(l[1], l[2], function (made) { S.sel = {}; drawGrid(); if (!made) ivnKit.toast(many(l[2].length, "line") + " taken off this change."); if (made) ivnKit.toast(many(made, "line") + " added to this change."); }); });
    $("m-last").addEventListener("input", count);
    $("paste-open").addEventListener("click", openPaste); $("p-do").addEventListener("click", paste);
    $("p-text").addEventListener("input", function () { var p = parse(this.value); $("p-do").disabled = !p.rows.length || !p.heads.length; $("p-count").textContent = p.rows.length ? many(p.rows.length, "row") + ", " + many(p.heads.length, "column") + ": " + p.heads.join(", ") : this.value.trim() ? "The first row must hold the headings." : ""; });
    ["s-from", "s-last"].forEach(function (id) { $(id).addEventListener("change", function () { if (S.start) banner(notStarted()); }); });
    $("change").addEventListener("change", function () { S.change = this.value; S.fresh = !this.value; S.last = []; S.title = ""; S.picked = false; $("compare").value = "last"; show("dates", false); load(); });
    $("title").addEventListener("change", function () { S.title = this.value.trim(); });
    $("undo-last").addEventListener("click", function () { var l = S.last; S.last = []; save([], l); }); $("send").addEventListener("click", send); $("n-do").addEventListener("click", sendIt); $("n-word").addEventListener("input", function () { S.words[S.change] = this.value; }); $("d-send").addEventListener("cancel", function (e) { if (S.sending) e.preventDefault(); }); $("store-send").addEventListener("click", send);
    search($("c-like"), function (code) { S.box.like = code; });
    if (!ctx) { note("Open Range plan in iVendNext Desk."); return; }
    note("Opening…"); post("open", { ctx: ctx, cluster: q.get("cluster") || "", change: q.get("change") || "" }).then(function (a) { note(""); opened(a, q); });
  }

  buyView = window.rngBuy({ S: S, $: $, ROW: ROW, make: make, put: put, n: n, many: many, said: said, button: button, option: option, note: note, show: show, money: money, post: post, about: about, itemCell: itemCell, Table: Table, load: load, save: save, view: view, readAll: readAll, fits: fits });
  start();
})();
