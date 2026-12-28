/* S94 — the view *Buy* of the page *Range plan*, and one store's sizes. page.js makes it with its own small tools (P) and calls draw, load and one.
   It works nothing out: every split, every sum and every warning comes from the server, which works them out as the send does. What is
   typed is saved at once on the line of the planner's change, and the line's figures come back with it. */
window.rngBuy = function (P) {
  "use strict";
  var S = P.S, $ = P.$, make = P.make, put = P.put, n = P.n, many = P.many, said = P.said, button = P.button, option = P.option, note = P.note;
  var SAME = "The same for each store", SHARED = "By share", WEEKS = "weeks", SIMILAR = "The similar item's weekly sales", AT_ONCE = 40;      /* items whose figures are asked for in one call */
  var B = { rows: [], figs: {}, parts: {}, open: null, at: "", job: 0, asking: 0, packing: null, q: "", curves: null, way: SAME, rule: "", buys: {}, orders: {}, beside: 0, held: {}, lost: "" }, table;      /* way, rule: what she picked last, which the next empty lines open on; buys: what each item would buy, by month */

  function tell(words, bad) {      /* said where she looks: in the open dialog, which stands over the page, else as the page says things */
    if (B.open) { B.told = words; B.bad = !!bad; dialog(); } else ivnKit.toast(words, bad ? { kind: "error" } : undefined);
  }
  function n2(v) { return Number(v || 0).toLocaleString("en-US", { maximumFractionDigits: 2 }); }      /* a slow one sells 0.14 a week */
  /* What she typed or picked and the site has not answered yet, line by line, oldest first. It stands on the screen over whatever comes back meanwhile: on a hosted service a save takes ten seconds, and 240 for a cluster had come back as 240 a store. */
  var FIGURES = ["share_rule", "share_by", "least_a_store", "most_a_store", "held_back"];      /* what a total is shared by, on its line; a rule on the page holds its name and the four, in this order */
  function ruleOf(name) { return (S.buy && S.buy.rules || []).filter(function (x) { return x[0] === name; })[0] || []; }
  function held(name) { return B.held[name] || (B.held[name] = []); }
  function lay(r, set) { if (set.share_rule) ruleOf(set.share_rule).forEach(function (v, i) { if (i && !(FIGURES[i] in set)) r[FIGURES[i]] = v; });      /* its four figures come with it, before the site answers: the next color typed meanwhile takes them */
    for (var k in set) if (k === "first_order") { r.first = set[k] === "None" ? 0 : 1; r.shared = set[k] === SHARED ? 1 : 0; } else r[k] = set[k]; }
  function wears(r) { held(r.name).forEach(function (h) { lay(r, h.set); }); }
  function counted(name) { return held(name).filter(function (h) { return h.set.first_order; }).pop(); }      /* the last of them that says how many */
  function byName(name) { return B.rows.filter(function (r) { return r.name === name; })[0]; }
  function fig(r) { return B.figs[r.name] || null; }
  function title(r) { return r.item_name + (r.color ? ", " + r.color : ""); }
  function starting() { return (S.buy.drafts || []).some(function (d) { return d[0] === S.change && d[3]; }); }

  /* ── the figures, some lines at a time: the ones of this cluster first ── */
  function load(a, top) {
    B.rows = a.rows; B.rows.forEach(wears); if (B.kept && !byName(B.kept)) B.kept = ""; B.figs = {}; B.buys = {}; B.orders = {}; B.parts = {}; B.job += 1; B.asking = a.unread ? 0 : 1; B.wider = ""; draw(top); B.fresh = 1; beside();
    if (a.unread) return;                                    /* once the sales are read, the page loads it again */
    var here = {}, job = B.job; a.rows.forEach(function (r) { here[r.item] = 1; });
    var items = Object.keys(here).concat(a.items.filter(function (i) { return !here[i]; })), at = 0;
    B.asking = items.length;
    (function next() {
      if (job !== B.job) return;
      if (at >= items.length) { B.asking = 0; foot(); return; }
      P.post("split", ask({ items: items.slice(at, at + AT_ONCE), full: B.open || "" })).then(function (x) {
        if (job !== B.job) return;
        if (x.state !== "ok") { B.asking = 0; B.rows.forEach(paint); note(x.why || "The figures could not be worked out.", function () { note(""); load(a); }); return; }
        at += AT_ONCE; B.asking = Math.max(0, items.length - at); took(x); if (!x.wider) next();
      });
    })();
  }
  function ask(more) { more.clusters = S.buy ? S.buy.clusters : S.clusters; return P.about(more); }
  function wider(top) {      /* the change holds items of more than the group on the screen: the send splits by the sales of all of it */
    B.wider = top; B.asking = 0; B.rows.forEach(paint); foot(); if (B.open) dialog();
  }
  function took(x) {      /* figures that came: into what the page holds, and into the rows in sight */
    if (!S.buy) return;                                      /* she has gone on to another item group */
    if (x.wider) { for (var k in x.lines || {}) stands(byName(k), x.lines[k]); wider(x.wider); return; }
    if (x.currency) S.currency = x.currency; if (x.cost_money) B.costMoney = x.cost_money; for (var i in x.buys || {}) { B.buys[i] = x.buys[i]; B.orders[i] = (x.orders || {})[i] || []; }
    for (var name in x.figs) {
      var r = byName(name), f = x.figs[name], l = f.line; if (l.modified < ((r || (B.figs[name] || {}).line || {}).modified || "")) continue;      /* asked for before what she typed was saved */
      if (!f.full && B.open === name && B.figs[name]) f.full = B.figs[name].full;
      B.figs[name] = f;
      if (r) { stands(r, l); paint(r); }
    }
    foot(); if (!B.asking) beside(); if (B.open && x.figs[B.open]) dialog();
  }
  function stands(r, l) {      /* what a line holds on the site, and over it what is still being saved */
    if (!r || l.modified < r.modified) return; for (var k in l) r[k] = l[k]; r.in_packs = l.in_packs ? 1 : 0; wears(r);
  }
  function beside() {      /* what the whole change buys, beside what is open to buy for its months: said here as the change will say it once it is sent */
    var all = Object.keys(B.buys).reduce(function (a, i) { return a.concat(B.buys[i]); }, []), job = ++B.beside, box = $("buy-budget"); B.said = null; if (!all.length || B.wider) { put(box); B.said = []; P.show("buy-budget", false); return; }
    P.post("beside", ask({ buys: all, fresh: B.fresh })).then(function (x) {
      if (job !== B.beside) return; B.fresh = 0; B.said = x.state === "ok" ? x.said : [x.why || "What is open to buy could not be read."]; put(box); P.show("buy-budget", B.said.length > 0);
      B.said.forEach(function (w) { var p = make("p", / passes the budget by | over already|no budget yet/.test(w) ? "rng-otb-over" : "", w); p.dir = "auto"; box.appendChild(p); });
    });
  }
  function inTurn(press) { B.typing = (B.typing || 0) + 1; B.saving = (B.saving || Promise.resolve()).then(press).then(function () { B.typing -= 1; }, function () { B.typing -= 1; }); }      /* one press after the other: each is on what the last one left */
  function save(r, set, after, how) {      /* one thing typed on one line. how: {typed: a number of hers, back: [the way it had, its number]} */
    var h = { set: set, typed: how && how.typed, back: how && how.back }, about = ask({}); B.told = B.unsent = ""; held(r.name).push(h); if (set.first_order) r.byWeeks = 0; lay(r, set); paint(r);      /* about: the change and the category she typed it in */
    inTurn(function () {
      if (h.off) return; about.put = [{ name: r.name, seen: (byName(r.name) || r).modified, set: set }]; about.full = B.open === r.name ? r.name : "";
      return P.post("first", about).then(function (x) {
        var f = x.figs && x.figs[r.name], l = f ? f.line : (x.lines || {})[r.name], here = !!S.buy && byName(r.name), why; held(r.name).splice(held(r.name).indexOf(h), 1);
        if (x.state !== "ok") { B.kept = r.name; why = title(r) + ": " + (x.why || "It was not saved."); B.lost = lost(why); refused(why); return; }
        if (x.clash.length) { B.lost = title(r) + " was changed by somebody else meanwhile."; held(r.name).forEach(function (o) { o.off = true; }); B.held[r.name] = []; }      /* what she typed after it was on what is no longer there */
        if (l && here !== r) r.modified = l.modified; if (!here) { if (S.buy && S.buy.items.indexOf(r.item) >= 0 && !x.wider) took(x); if (x.clash.length) tell(title(r) + " was changed by somebody else meanwhile, so nothing was written. Look at it, then type it again.", true); return; }
        if (B.kept === r.name) B.kept = ""; if (!B.kept) note(""); took(x); paint(here);      /* what was refused stays said until its line is saved */
        if (x.clash.length) tell(title(r) + " was changed by somebody else meanwhile, so nothing was written. Look at it, then type it again.", true);
        else if (x.gone.length) { ivnKit.toast("This line was taken off meanwhile.", { kind: "error" }); P.load(); }
        else if (after) after(x);
      });
    });
  }
  function lost(why) { return (why || "It was not saved.") + " The page shows what is saved: look, and type it again."; }
  function refused(why) {      /* what is saved is shown again, and the reason stays on the screen */
    var words = lost(why); if (B.open) { B.told = words; B.bad = true; dialog(); }
    P.load(false, function () { note((B.unsent ? "Not sent. " : "") + words, null, true); });
  }
  function share(r, body) {
    B.told = ""; if (body.how === "category") tell("Reading the category's sales.");
    var about = ask(Object.assign({ line: r.name }, body)); inTurn(function () {
      return P.post("share", about).then(function (x) {
        if (x.state !== "ok") { tell(x.why || "It was not saved.", true); return; }
        B.curves = null; B.told = x.said || ""; B.bad = false; took(x);
      });
    });
  }

  /* ── the table ── */
  function shown() { return B.rows.filter(function (r) { return P.fits(r.item, r.color); }).filter(function (r) { return !B.q || (title(r) + " " + r.item).toLowerCase().indexOf(B.q) >= 0; }); }
  function draw(top) {
    var a = S.buy, heads = put($("buy-heads"));
    ["Item", "First order", "This cluster, by size", "This cluster"].forEach(function (h) { var th = make("th", "", h); th.scope = "col"; heads.appendChild(th); });
    $("buy-levels").checked = !!a.start_levels; $("buy-levels").disabled = !S.plans || !S.change;
    var none = !a.rows.length; P.show("buy-none", none); P.show("buy-wrap", !none); P.show("buy-bar", !none);
    if (none) {
      var box = put($("buy-none")); box.appendChild(make("div", "ivn-empty-title", S.change ? "No item of this change joins " + a.cluster : "No change is being made"));
      box.appendChild(make("p", "", a.elsewhere ? many(a.elsewhere, "item") + " of it " + (a.elsewhere === 1 ? "is" : "are") + " in another item group: pick that group above." : "Add items under By cluster, then say here how many each store gets first."));
      if (!a.elsewhere) box.appendChild(button("By cluster", "ivn-btn-primary", function () { P.view("cluster"); }));
    }
    table.set(shown(), top); foot();
  }
  function row(r) {
    var tr = make("tr"), td = P.itemCell(r.item, title(r), r.image, r.item === r.item_name ? "" : r.item), like = make("div", "rng-sub");
    td.firstChild.lastChild.appendChild(make("div", "rng-sub", r.from_date ? "Joins " + said(r.from_date) : "Joins today")); td.firstChild.lastChild.appendChild(like); tr.appendChild(td);
    var parts = B.parts[r.name] = { like: like, first: make("td", "rng-first-cell"), sizes: make("td"), sum: make("td") };
    [parts.first, parts.sizes, parts.sum].forEach(function (x) { tr.appendChild(x); }); paint(r); return tr;
  }
  function paint(r) {      /* a line's cells, in place: the box the planner types in stays hers */
    var p = B.parts[r.name], f = fig(r), now_ = counted(r.name) ? null : f; if (!p || !S.buy) return;      /* its sizes are of the number before: none until those of this one are here */
    p.like.textContent = !f ? "" : f.week ? n2(f.week) + " a week a store: " + f.whose : r.similar_item ? f.whose + " sold none here" : "No similar item";
    p.like.title = p.like.textContent; first(r, p.first, f); sizes(r, p.sizes, now_); sum(r, p.sum, now_);
  }
  function first(r, td, f) {
    var box = td.firstChild && td.firstChild.rngQty, colors = f && f.colors.length > 1;
    if (starting()) { put(td, make("div", "rng-sub", "A starting range has no first orders")); return; }
    if (colors) { put(td, make("div", "rng-sub", "Made in " + f.colors.length + " colors: a first order is given color by color." + (r.first ? " The " + n(now(r)) + " typed for the whole style is not used." : "")), S.plans ? button("Plan it by color", "ivn-btn-sm", function () { byColor(r, f.colors, r.item_name, S.buy.cluster); }) : null, leftOut(f)); return; }
    var typed = r.by_size && !r.in_packs && !r.shared, unit = typed ? "a store, sizes typed" : r.in_packs && !r.shared ? "packs a store" : "", value = r.first && now(r) && !r.byWeeks ? String(now(r)) : "", soon = !!r.style && !r.color && !r.first && !f && !!B.asking;
    if (!box) {
      put(td); var line = make("div", "ivn-row rng-qty"), i = make("input", "ivn-input"); line.rngQty = i; window.rngTyped(i); i.type = "number"; i.min = "0"; i.step = "1"; i.setAttribute("inputmode", "numeric"); i.setAttribute("aria-label", "First order of " + title(r));
      var w = pick([[SAME, "a store"], [SHARED, "in all, shared"], [WEEKS, "weeks of sales"]], way(r), function (v) { turn(r, v); }); w.className += " rng-way"; w.setAttribute("aria-label", "How the first order of " + title(r) + " is given"); line.rngWay = w;
      i.addEventListener("change", function () { quantity(r, i.value); });
      i.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); next(r, i); } });
      line.appendChild(i); line.appendChild(w); line.appendChild(make("span", "ivn-muted", "")); td.appendChild(line); line.rngUnder = make("div", "rng-sub rng-out-sub"); td.appendChild(line.rngUnder); line.rngMore = button("", "rng-link", function () { openLine(r); }); td.appendChild(line.rngMore); line.rngCut = td.appendChild(leftOut(null)); box = i;
    }
    var ways = td.firstChild.rngWay, under = td.firstChild.rngUnder; ways.hidden = !!unit; ways.disabled = !S.plans; if (ways.value !== way(r)) ways.value = way(r); td.firstChild.rngCut.textContent = leftOut(f).textContent;
    under.textContent = [r.first && r.shared ? ruled(r) : "", r.first && r.byWeeks ? n(now(r)) + (r.shared ? " in all" : " a store") + ", until you type the weeks" : r.first && r.inWeeks && r.inWeeks[0] === now(r) ? r.inWeeks[1] : ""].filter(Boolean).join(". "); under.title = under.textContent; under.hidden = !under.textContent; td.firstChild.rngMore.textContent = way(r) === SHARED ? "Sizes, shares and more" : "Sizes, packs and more";

    box.placeholder = way(r) === WEEKS ? "weeks" : ""; if (document.activeElement !== box) box.value = value;
    box.disabled = !S.plans || !!typed || soon;      /* made in several colors? then its number is typed on them */
    box.title = soon ? "Being worked out: type here in a moment." : typed ? "Its sizes are typed one by one: open Sizes, packs and more to change them." : "Leave it empty for no first order: its starting reorder level orders it."; box.parentNode && (box.parentNode.lastChild.textContent = unit);
  }
  function leftOut(f) { return make("div", "rng-sub rng-out-sub", f && f.cut ? "Left out: " + f.cut : ""); }      /* the days of a clearance, where the weeks are typed */
  function way(r) { return r.byWeeks ? WEEKS : r.first ? (r.shared ? SHARED : SAME) : B.way; }
  function mates(r) {      /* the colors of one style that start like one item share the customers it had: six weeks of the style is six weeks of them all together */
    return !r.color || !r.similar_item || r.similar_color ? 1 : B.rows.filter(function (x) { return x.item === r.item && x.color && x.similar_item === r.similar_item && !x.similar_color; }).length;
  }
  function inWeeks(r, v) {      /* so many weeks of sales, turned into pieces: what each store gets, or the total where the line is shared */
    var f = fig(r), w = Math.max(0, Number(v) || 0), m = mates(r), stores = f && f.stores || S.buy.of; if (!w) return;
    if (!f || f.wrong) { ivnKit.toast(B.wider ? "Pick " + B.wider + " under Item group first: the weeks are counted from its sales." : f ? plain(r, f.wrong) : "Its sales are still being read. Type the weeks again in a moment."); paint(r); return; }
    if (!f.rate) { ivnKit.toast("Nothing like it was sold here in these days, so weeks cannot be turned into units. Pick a similar item, or other days."); r.byWeeks = 0; paint(r); return; }
    var each = w * f.rate / m, q = Math.max(1, Math.round(each)), words = n(w) + (w === 1 ? " week of " : " weeks of ") + n2(f.week) + " a week" + (m > 1 ? ", shared by its " + m + " colors" : ""), off = offSeason(r) ? "As sold " + said(S.buy.from) + " to " + said(S.buy.to) + ", another season: pick its days under Sales compared with" : "", sum = off || words; words += m > 1 ? ", is " : " is ";
    if (r.first && r.shared) { var set = total_(r, 0), held = heldOf(r, set); set.share_total = Math.max(1, Math.round(each * stores / (held < 100 ? 1 - held / 100 : 1))); r.inWeeks = [set.share_total, sum]; save(r, set); ivnKit.toast(words + n(set.share_total) + " in all" + (held ? ", with what is held back." : ".") + (off ? " " + off + "." : "")); }
    else { r.inWeeks = [q, sum]; save(r, { first_order: SAME, a_store_gets: q });      /* what her 6 became stands under its box while it is that */
      ivnKit.toast(words + n(q) + " a store." + (off ? " " + off + "." : "")); }
  }
  function offSeason(r) {      /* six weeks of a sandal at the pace of October: its first day, a year before, is not in the days compared, and it is not about to join */
    var d = r.from_date && new Date(r.from_date + "T00:00:00Z"), from = new Date(S.buy.from + "T00:00:00Z"), to = new Date(S.buy.to + "T00:00:00Z"); if (!d || (d - to) / 864e5 < 45) return false; d = new Date(+d - 364 * 864e5); return d < from && (from - d) / 864e5 > 14 || d > to;
  }
  function bare(r) { return !FIGURES.some(function (k) { return r[k]; }); }
  function figures(r) { var o = {}; FIGURES.forEach(function (k) { o[k] = r[k] || (k === "share_rule" || k === "share_by" ? "" : 0); }); return o; }
  function sisters(r) { return !r.color ? [] : B.rows.filter(function (x) { return x !== r && x.item === r.item && x.color && x.first && x.shared; }); }      /* the other colors of its style here that share a total */
  function heldOf(r, set) { if (set.held_back != null) return set.held_back; var rule = (S.buy.rules || []).filter(function (x) { return x[0] === set.share_rule; })[0]; return rule ? rule[4] : r.held_back; }
  function now(r) { return r.shared ? r.share_total : r.a_store_gets; }      /* what its box holds: each store's, or the cluster's total */
  function ruled(r) {      /* the figures a total is shared by, in a few words */
    var least = r.least_a_store, most = r.most_a_store;
    return [r.share_rule, !r.share_rule && r.share_by === SIMILAR ? "by the similar item's sales" : "", least && most ? n(least) + " to " + n(most) : least ? "at least " + n(least) : most ? "at most " + n(most) : "", r.held_back ? n(r.held_back) + "% held back" : ""].filter(Boolean).join(", ") || "By what each store sells";
  }
  function total_(r, q) {      /* a total. A color's first takes the figures its style's last color here is shared by, the part held back too, and says so; else the rule she picked last, where the line has none of its own */
    var set = { first_order: SHARED, share_total: q }, like = r.first && r.shared || !bare(r) ? null : sisters(r).filter(function (x) { return !bare(x); }).sort(function (a, b) { return (b.name === B.ruled) - (a.name === B.ruled); })[0]; if (!like) { if (B.rule && bare(r)) set.share_rule = B.rule; return set; }
    var f = figures(like), rule = ruleOf(like.share_rule), four = FIGURES.slice(1); if (like.share_rule && (four.every(function (k) { return !like[k]; }) || rule.length && four.every(function (k, i) { return i ? (rule[i + 1] || 0) === (like[k] || 0) : (rule[1] === SIMILAR) === (like[k] === SIMILAR); }))) { set.share_rule = like.share_rule; return set; }      /* the rule as it stands, or one a sheet named and nobody filled in yet: its name brings its figures */
    for (var k in f) set[k] = f[k]; ivnKit.toast(title(r) + " is shared as " + like.color + " is: " + ruled(like) + "."); return set;
  }
  function none_() { return { first_order: "None", a_store_gets: 0, share_total: 0 }; }      /* neither figure stands behind an empty box */
  function quantity(r, v) {
    if (way(r) === WEEKS) { inWeeks(r, v); return; } var q = Math.max(0, Number(v) || 0), was = r.first ? now(r) : 0; if (q === was) return;
    save(r, !q ? none_() : way(r) === SHARED ? total_(r, q) : { first_order: SAME, a_store_gets: q }, null, { typed: q });
  }
  function turn(r, v) {      /* a store's quantity becomes the cluster's total, or the other way round; on a line with none yet it is only how the next number is read */
    var f = fig(r) || {}, stores = f.stores || S.buy.of, was = r.byWeeks, old = way(r), last = counted(r.name), q; B.way = v; r.byWeeks = v === WEEKS && r.first ? 1 : 0; B.rows.forEach(paint);      /* the empty lines open on it too, and say so */
    if (!r.first) return;
    if (v === WEEKS && last && last.typed) { r.byWeeks = 0; inWeeks(r, last.typed); return; }      /* typed a moment ago, and now she says what it is */
    if (v === WEEKS || was && v === (r.shared ? SHARED : SAME)) return;      /* only how the next number is read, or back to what stands */
    if (!now(r)) { save(r, { first_order: v }); return; }      /* imported with its way and no number */
    if (last && v !== old && (last.typed || last.back && last.back[0] === v)) {      /* still being saved: the number she typed stays, and one that was turned a moment ago turns back */
      q = last.typed || last.back[1]; save(r, v === SHARED ? total_(r, q) : { first_order: SAME, a_store_gets: q }, null, { typed: last.typed });
      ivnKit.toast(n(q) + (v === SHARED ? " in all, shared by " : " for each of ") + many(stores, "store") + "."); return;
    }
    if (v === SHARED) {      /* what is held back, by the line or by the rule it takes now, comes on top of what the stores get */
      var set = total_(r, 0), held = heldOf(r, set);
      set.share_total = Math.round(r.a_store_gets * stores / (held < 100 ? 1 - held / 100 : 1)); q = r.a_store_gets; r.inWeeks = [set.share_total, n(q) + " a store. If " + n(q) + " was the total, type it again"];      /* and under its box, while it is that */
      save(r, set, null, { back: [SAME, q] });
      ivnKit.toast(n(q) + " a store is " + n(set.share_total) + " in all. If " + n(q) + " was the total, type it again.");      /* typed first and turned after: 96 became 576 without a word */
    } else { q = r.share_total; save(r, { first_order: SAME, a_store_gets: Math.max(1, Math.round(!last && f.a_store || q / stores)) }, null, { back: [SHARED, q] }); }
  }
  function next(r, box) {      /* Enter goes to the next line's box, as in a spreadsheet */
    var rows = shown(), at = rows.indexOf(r) + 1; box.blur(); if (at >= rows.length) return;
    var wrap = $("buy-wrap"), top = at * P.ROW; if (top + 2 * P.ROW > wrap.scrollTop + wrap.clientHeight) { wrap.scrollTop = top - P.ROW; table.again(); }
    var p = B.parts[rows[at].name], to = p && p.first.firstChild && p.first.firstChild.rngQty; if (to) { to.focus(); if (to.select) to.select(); }
  }
  function sizes(r, td, f) {
    put(td); if (!f) { td.appendChild(make("span", "ivn-muted", B.wider ? "Its sizes show under " + B.wider : S.buy.unread ? "Once the sales are read" : "Working it out")); return; }
    if (f.wrong) { td.appendChild(make("div", "rng-warn rng-why", plain(r, f.wrong.replace(title(r) + ", its size curve: ", title(r) + ": ")))); td.firstChild.title = f.wrong; return; }
    if (!f.units) { td.appendChild(make("span", "ivn-muted", f.sized ? "Type a quantity to see its sizes." : "No sizes")); return; }
    if (!f.sized) { td.appendChild(make("span", "ivn-muted", "One size: " + n(f.units))); return; }
    var box = make("button", "ivn-btn rng-sizes"); box.type = "button"; box.setAttribute("aria-label", "The sizes of " + title(r)); box.addEventListener("click", function () { openLine(r); });
    f.sizes.forEach(function (s) { var x = make("span", s[3] ? "is-dry" : ""); if (s[3]) x.title = "Out of stock for a part of the time, so its share is too low"; x.appendChild(make("small", "", s[0])); x.appendChild(make("b", "", n(s[1]))); box.appendChild(x); }); td.appendChild(box);
  }
  function sum(r, td, f) {
    put(td); if (!f || f.wrong) return; if (!f.units) { if (f.look.length) td.appendChild(button(many(f.look.length, "thing needs", "things need") + " a look", "rng-link", function () { openLine(r); })); return; }      /* one with no first order may never arrive either */
    td.appendChild(make("b", "", (f.sent < f.units ? n(f.sent) + " of " : "") + n(f.units) + " in " + many(f.stores, "store") + (f.held_back ? ", " + n(f.held_back) + " held back" : "")));
    if (f.sent < f.units) td.appendChild(make("div", "rng-sub", "The rest is ordered there already"));      /* a store that orders it, or has a first order on its way, gets no second */
    var apart = S.buy.of - f.stores; if (apart > 0) td.appendChild(make("div", "rng-sub", many(apart, "store has a line of its own", "stores have a line of their own")));
    if (f.value || f.cost) td.appendChild(make("div", "rng-sub", worth(f.value, f.cost)));
    var weeks = f.words.filter(function (w) { return / of sales: /.test(w); })[0]; if (weeks) td.appendChild(make("div", "rng-sub", weeks.split(" of sales: ")[0] + " of sales"));
    if (f.look.length) td.appendChild(button(many(f.look.length, "thing needs", "things need") + " a look", "rng-link", function () { openLine(r); }));
  }
  function worth(value, cost) { return [value ? P.money(value) + " at list price" : "", cost ? P.money(cost, B.costMoney) + " at cost" : ""].filter(Boolean).join(", "); }      /* the budget is kept at cost */
  function total(rows) {
    return rows.reduce(function (a, f) { return [a[0] + f.sent, a[1] + f.value, a[2] + f.made - f.sent, a[3] + f.bought, a[4] + (f.units ? 1 : 0), a[5] || (!!f.made && !f.value), a[6] + (f.cost || 0), a[7] || (!!f.made && !f.cost), a[8] + (f.buys == null ? f.made : f.buys) + f.bought, a[9] + (f.buys_cost || 0) + (f.bought_cost || 0)]; }, [0, 0, 0, 0, 0, false, 0, false, 0, 0]);
  }
  function told(t, whole) { return n(t[0]) + " units on " + many(t[4], "line") + (worth(t[5] ? 0 : t[1], t[7] ? 0 : t[6]) ? ", " + worth(t[5] ? 0 : t[1], t[7] ? 0 : t[6]) : "") + (t[2] > 0 ? ", with " + n(t[2]) + " more to make whole cases or a least order" : "") + (!whole || !t[3] && t[8] === t[0] + t[2] ? "" : (t[3] ? "; " + n(t[3]) + " bought for warehouses" : "") + (t[8] ? ". To buy in all: " + n(t[8]) + " units" + (t[7] || !t[9] ? "" : ", " + worth(0, t[9])) : ". Nothing is to be bought: the warehouses have it")); }
  function foot() {
    var here = B.rows.map(fig).filter(Boolean), every = Object.keys(B.figs).map(function (k) { return B.figs[k]; }), others = every.length > here.length, words = [];
    if (B.wider) words.push("This change holds items of more than one item group. Pick " + B.wider + " under Item group to see how they split: what you type here is kept either way.");
    else if (S.buy.unread) words.push("Reading the sales first.");
    else if (B.asking) words.push("Working out " + many(B.asking, "more item") + ".");
    if (here.length) words.push(S.buy.cluster + ": " + told(total(here), !others) + ".");
    if (others && !B.asking) words.push("The whole change, all its clusters: " + told(total(every), true) + ".");
    if ((S.buy.options || {})[S.buy.cluster]) words.push(S.buy.cluster + ": " + S.buy.options[S.buy.cluster] + ".");
    if (S.buy.elsewhere) words.push(many(S.buy.elsewhere, "more item") + " of this change " + (S.buy.elsewhere === 1 ? "is" : "are") + " in another item group.");
    $("buy-foot").textContent = words.join(" ");
  }

  function copyOrder() {      /* the season's order as one table: every line of the change, its cost, and what it leaves of the budget */
    var figs = Object.keys(B.figs).map(function (k) { return B.figs[k]; }).filter(function (f) { return f.units; }).sort(function (a, b) { return a.called.localeCompare(b.called) || a.at.localeCompare(b.at); }), t = total(figs), money = B.costMoney ? ", " + B.costMoney : "";
    if (B.wider) { ivnKit.toast("This change holds items of more than one item group. Pick " + B.wider + " under Item group first."); return; }
    if (!figs.length) { ivnKit.toast("Type a first order first."); return; }
    var weeks = function (f) { var w = f.words.filter(function (x) { return / of sales: /.test(x); })[0]; return w ? w.split(" of sales: ")[0].replace(/^.*, /, "") : ""; }, plus = function (a, b) { return a + b; };
    var names = [], orders = Object.keys(B.orders).sort().reduce(function (a, i) { return a.concat(B.orders[i]); }, []), add = function (s) { if (s && names.indexOf(s) < 0) names.push(s); };      /* a size a column, those of every item */
    figs.forEach(function (f) { f.sizes.forEach(function (s) { add(s[0]); }); }); orders.forEach(function (o) { add(o[4]); }); if (names.every(function (s) { return !isNaN(s); })) names.sort(function (a, b) { return a - b; });
    var at = function (by) { return names.map(function (s) { return by[s] || null; }); }, down = function (rows, from) { return names.map(function (_s, i) { return rows.map(function (r) { return r[from + i] || 0; }).reduce(plus, 0) || null; }); };
    var gets = figs.map(function (f) { var by = {}; f.sizes.forEach(function (s) { by[s[0]] = s[1]; }); return [f.called, f.code, f.at, f.stores].concat(at(by), [f.units, f.units - f.sent || null, f.held_back || null, weeks(f), f.value || null, f.cost || null]); });
    var lots = {}, buys = []; orders.forEach(function (o) { var head = o.slice(0, 2).concat([o[7] || ""], o.slice(2, 4)), k = JSON.stringify(head), l = lots[k]; if (!l) { l = lots[k] = { head: head, by: {}, units: 0, cost: 0, each: o[6] }; buys.push(l); } l.by[o[4]] = (l.by[o[4]] || 0) + o[5]; l.units += o[5]; l.cost = l.cost == null || o[6] == null ? null : l.cost + o[5] * o[6]; if (l.each !== o[6]) l.each = null; });
    buys = buys.map(function (l) { return l.head.concat(at(l.by), [l.units, l.each, l.cost]); });
    window.rngCopy([["What the stores get", "Code", "Where", "Stores"].concat(names, ["In all", "Ordered there already", "Held back", "Lasts", "At list price" + (S.currency ? ", " + S.currency : ""), "At cost" + money])].concat(gets, [["The whole change", "", "", null].concat(down(gets, 4), [figs.reduce(function (a, f) { return a + f.units; }, 0), figs.reduce(function (a, f) { return a + f.units - f.sent; }, 0) || null, figs.reduce(function (a, f) { return a + (f.held_back || 0); }, 0) || null, "", t[5] ? null : t[1], t[7] ? null : t[6]])],
      buys.length ? [[], ["To buy, with what is held back", "Code", "Supplier", "For", "Needed by"].concat(names, ["In all", "Cost of one" + money, "At cost" + money])].concat(buys, [["To buy in all", "", "", "", ""].concat(down(buys, 5), [t[8], null, t[7] ? null : t[9]])]) : [], [[]], (B.said || []).map(function (w) { return [w]; })));
  }

  /* ── one line: its sizes, packs, warehouse ── */
  function openLine(r) {
    r.byWeeks = 0; paint(r); B.open = r.name; B.at = ""; B.packing = null; B.told = ""; dialog(); ivnKit.openDialog($("d-buy"));
    P.post("split", ask({ items: [r.item], full: r.name })).then(function (x) { if (B.open !== r.name) return; if (x.state !== "ok") { tell(x.why || "Its sizes could not be read.", true); return; } took(x); });
  }
  function field(label, control, help) { var d = make("div", "ivn-field"), l = make("label", "ivn-label", label); control.id = "b-" + label.toLowerCase().replace(/[^a-z]+/g, "-"); l.htmlFor = control.id; d.appendChild(l); d.appendChild(control); if (help) d.appendChild(make("span", "ivn-help", help)); return d; }
  function typing(i, value, press) {      /* a box that says once what was typed in it, also when the dialog was drawn again meanwhile */
    var go = function () { if (i.value === i.rngWas || B.drawing) return; i.rngWas = i.value; press(i.value); };
    i.value = value; i.rngWas = i.value; i.addEventListener("change", go); i.addEventListener("blur", go); return i;
  }
  function press(words, go) { var x = button(words, "ivn-btn-sm", go); x.id = "b-press-" + words.toLowerCase().replace(/[^a-z]+/g, "-"); return x; }      /* named, so the keyboard stays on it when the dialog is drawn again */
  function number(value, press, off) { var i = make("input", "ivn-input rng-num"); i.type = "number"; i.min = "0"; i.step = "1"; i.disabled = !!off; return typing(i, value ? String(value) : "", function (v) { press(Math.max(0, Number(v) || 0)); }); }
  function pick(options, value, press, off) { var s = make("select", "ivn-select"); options.forEach(function (o) { s.appendChild(option(o[0], o[1])); }); s.value = value || ""; s.disabled = !!off; s.addEventListener("change", function () { press(s.value); }); return s; }
  function dialog() {
    var r = byName(B.open), f = r && fig(r), body = $("b-body"), at = document.activeElement, half = at && at.rngWas != null && at.value !== at.rngWas ? at.value : null; if (!r) return; at = at && at.id;
    $("b-title").textContent = title(r) + " in " + S.buy.cluster + " (" + many(S.buy.of, "store") + ")"; B.drawing = true; put(body); B.drawing = false; if (!f) { body.appendChild(make("p", "ivn-muted", B.wider ? "This change holds items of more than one item group. Pick " + B.wider + " under Item group to see its sizes." : "Working it out")); return; }
    var off = !S.plans, full = f.full;
    if (B.told) { var t = make("p", B.bad ? "rng-warn" : "rng-info", B.told); t.setAttribute("role", "status"); body.appendChild(t); }
    if (f.wrong) body.appendChild(make("p", "rng-warn", f.wrong));
    f.words.forEach(function (w) { var p = make("p", "", w); p.dir = "auto"; body.appendChild(p); });
    if (f.look.length) { body.appendChild(make("h3", "ivn-label", "Needs a look")); var ul = make("ul", "rng-list"); f.look.forEach(function (w) { var li = make("li", "", plain(r, w)); li.dir = "auto"; ul.appendChild(li); }); body.appendChild(ul); }
    if (!f.units && !f.wrong) body.appendChild(make("p", "ivn-muted", "Type a quantity on its line first: its sizes and warehouse are here then."));
    if (r.first && r.shared) body.appendChild(shareOf(r, full, off));
    if (full && full.rows.length) body.appendChild(sizesTable(r, f, full, off));
    if (r.first && f.sized) body.appendChild(curveOf(r, f, off));
    if (r.first) { if (!r.shared) body.appendChild(packs(r, f, full, off)); body.appendChild(more(r, f, off)); }
    if (at && $(at) && $(at).focus) { if (half != null) $(at).value = half; $(at).focus(); }
  }
  function sizesTable(r, f, full, off) {
    var box = make("div"), stores = [["", "All " + many(f.stores, "store") + " together"]].concat(full.by.map(function (s) { return [s[0], s[0]]; }), full.held.length ? [["*", "Kept for the warehouse"]] : []), fixed = !!r.by_size;
    if (B.at && !stores.some(function (s) { return s[0] === B.at; })) B.at = "";
    if (f.units) box.appendChild(field("Sizes of", pick(stores, B.at, function (v) { B.at = v; dialog(); })));
    var one = B.at === "*" ? full.held : B.at ? full.by.filter(function (s) { return s[0] === B.at; })[0][1] : null, all = one ? one.reduce(function (a, b) { return a + b; }, 0) : f.units, place = {};
    f.sizes.forEach(function (s, i) { place[s[0].toLowerCase()] = i; });
    var t = make("table", "rng-by"), h = make("tr"); ["Size", "Sold", "From sales, %", "Yours, %", "Used, %", "By its share", one ? "Gets" : "In all", "What to know"].forEach(function (x, i) { h.appendChild(make("th", i && i < 7 ? "is-num" : "", x)); }); t.appendChild(h);
    full.rows.forEach(function (s) {
      var tr = make("tr"), td = make("td", "is-num"), i = place[s[0].toLowerCase()], gets = i == null ? 0 : one ? one[i] : f.sizes[i][1];
      tr.appendChild(make("td", "", s[0])); [s[1], s[2]].forEach(function (v) { tr.appendChild(make("td", "is-num", n(v))); });
      var y = make("input", "ivn-input rng-share"); y.type = "text"; y.disabled = off || fixed; y.id = "b-size-" + s[0]; y.setAttribute("aria-label", "Your share of size " + s[0]); y.setAttribute("inputmode", "decimal");
      typing(y, s[3], function (v) { share(r, { how: "type", size: s[0], value: v.trim() }); }); td.appendChild(y); tr.appendChild(td);
      [n(s[4]), n(Math.round(s[4] * all / 10) / 10), n(gets)].forEach(function (v) { tr.appendChild(make("td", "is-num", v)); }); tr.appendChild(make("td", "ivn-muted", s[8] ? s[5] : "Not made in this size.")); t.appendChild(tr);
    });
    var scroll = make("div", "rng-by-box rng-tall"); scroll.appendChild(t); box.appendChild(scroll);
    if (full.curve && full.curve.words) box.appendChild(make("p", "rng-warn", full.curve.words));
    if (r.in_packs) box.appendChild(make("p", "ivn-help", "Every store gets the same pack. By its share is what each size would get without packs."));
    else if (r.by_size) { box.appendChild(make("p", "ivn-help", "Its sizes are typed. By its share is what each would get from the shares.")); if (!off) box.appendChild(press("Split it by the shares again", function () { save(r, { by_size: "" }); })); }
    return box;
  }
  function curveOf(r, f, off) {
    var d = make("div", "ivn-row rng-curve"), full = f.full, own = !full || !full.curve || !r.size_curve;
    if (off || r.by_size && !r.in_packs) return d;
    if (B.curves) { var list = [["", "Its own sizes"]].concat(B.curves.filter(function (c) { return !full || !full.curve || c[0] !== full.curve.name; }).map(function (c) { return [c[0], c[1] + " (" + n(c[2]) + " sold)"]; })); d.appendChild(pick(list, "", function (v) { if (v) save(r, { size_curve: v }); })); }
    else d.appendChild(press("Pick another size curve", function () { P.post("curves", ask({})).then(function (x) { if (x.state !== "ok") { tell(x.why || "The size curves could not be read. Try again.", true); return; } if (x.curves.length) { B.curves = x.curves; dialog(); } else tell("There is no other size curve yet."); }); }));
    d.appendChild(press("Use its whole category's sizes", function () { share(r, { how: "category" }); }));
    if (!own) d.appendChild(press("Back to its own sales", function () { share(r, { how: "own" }); }));
    return d;
  }
  function plain(r, w) { var t = title(r) + ": "; if (w.indexOf(t) !== 0) return w; w = w.slice(t.length); return w.charAt(0).toUpperCase() + w.slice(1); }      /* the dialog's title names the item already */
  function words(list) { return list.filter(function (s) { return s[1]; }).map(function (s) { return s[0] + ": " + s[1]; }).join(", "); }
  function shareOf(r, full, off) {      /* a total: the rule, its figures on this line, and what each store gets */
    var box = make("div", "ivn-stack rng-packs"), line = make("div", "rng-shares"), rules = S.buy.rules || [], names = [["", "None"]].concat(rules.map(function (x) { return [x[0], x[0]]; })), set = function (k) { return function (v) { var s = {}; s[k] = v; B.ruled = r.name; save(r, s); if (sisters(r).length) dialog(); }; }, mine = JSON.stringify(figures(r)), apart = off ? [] : sisters(r).filter(function (x) { return JSON.stringify(figures(x)) !== mine; });
    if (r.share_rule && !rules.some(function (x) { return x[0] === r.share_rule; })) names.push([r.share_rule, r.share_rule]);
    box.appendChild(make("h3", "ivn-label", "How the total is shared"));
    line.appendChild(field("Total for the cluster", number(r.share_total, function (v) { quantity(r, v); }, off)));
    line.appendChild(field("Share rule", pick(names, r.share_rule, function (v) { B.rule = v; B.ruled = r.name; save(r, { share_rule: v }); }, off)));
    line.appendChild(field("Share by", pick([["", "This category's weekly sales"], [SIMILAR, SIMILAR]], r.share_by === SIMILAR ? r.share_by : "", set("share_by"), off)));
    [["Least a store", "least_a_store"], ["Most a store", "most_a_store"], ["Held back, %", "held_back"]].forEach(function (x) { line.appendChild(field(x[0], number(r[x[1]], set(x[1]), off))); });
    box.appendChild(line); box.appendChild(make("p", "ivn-help", rules.length ? "A rule fills in the four figures beside it. Type over them for this line alone. The next totals you type take the rule you picked last." : "To use the same figures again, make a rule under Share rule: open Planning and press Set-up."));
    if (apart.length) {      /* given before this color's figures were: nothing sends them otherwise without a word */
      var ask_ = make("div", "ivn-row rng-info"); ask_.appendChild(make("span", "", apart.map(function (x) { return x.color + ": " + (bare(x) ? "nothing held back, by what each store sells" : ruled(x)); }).join(". ") + "."));
      if (bare(r)) ask_.appendChild(press("Share this color as " + apart[0].color + " is", function () { save(r, figures(apart[0])); dialog(); }));      /* the one she forgot: it takes the figures, and never takes them away */
      else ask_.appendChild(press("Share " + apart.map(function (x) { return x.color; }).join(" and ") + " as this color is", function () { apart.forEach(function (x) { save(x, figures(r)); }); dialog(); }));
      box.appendChild(ask_);
    }
    if (full && full.share.length) {
      var t = make("table", "rng-by"), h = make("tr"), scroll = make("div", "rng-by-box"); ["Store", "Sells a week", "Gets"].forEach(function (x, i) { h.appendChild(make("th", i ? "is-num" : "", x)); }); t.appendChild(h);
      full.share.forEach(function (s) { var tr = make("tr"), td = make("td", "", s[0]); td.dir = "auto"; tr.appendChild(td); [s[1], s[2]].forEach(function (v) { tr.appendChild(make("td", "is-num", n(v))); }); t.appendChild(tr); });
      scroll.appendChild(t); box.appendChild(scroll);
    }
    return box;
  }
  function packs(r, f, full, off) {
    var box = make("div", "ivn-stack rng-packs"), l = make("label", "rng-tick"), i = make("input"); i.type = "checkbox"; i.id = "b-in-packs"; var on = r.in_packs || B.packing != null; i.checked = !!on; i.disabled = off || (r.by_size && !r.in_packs);
    i.addEventListener("change", function () {
      if (i.checked) { B.packing = r.a_store_gets; dialog(); }      /* saved once a pack's size is typed: until then nobody knows how many packs that is */
      else if (!r.in_packs) { B.packing = null; dialog(); }
      else if (r.in_packs && counted(r.name)) { i.checked = true; tell("Its packs are still being saved. Untick it in a moment."); }
      else { var units = Math.round(f.a_store || r.a_store_gets); B.packing = null; save(r, { in_packs: 0, by_size: "", pack_size: 0, a_store_gets: units, first_order: SAME }, function () { tell("A store gets " + n(units) + " again, and its sizes follow the shares."); }); }
    });
    l.appendChild(i); l.appendChild(make("span", "", "In packs: the supplier sells it in packs of several sizes")); box.appendChild(l); if (!on) return box;
    var typed = !!r.in_packs && !!r.by_size, pack = r.in_packs && full ? full.pack : [], size = pack.reduce(function (a, b) { return a + b; }, 0);
    box.appendChild(field("Units in a pack", number(typed ? size : r.in_packs ? r.pack_size : 0, function (v) { packed(r, { pack_size: Math.round(v) }, Math.round(v)); }, off || typed), typed ? "You typed the pack below." : "Shared among the sizes by their shares. If your supplier packs it otherwise, type the pack below."));
    if (f.sized) {
      box.appendChild(make("span", "ivn-label", "One pack holds"));
      var line = make("div", "rng-pack"), names = f.sizes.length ? f.sizes.map(function (s) { return s[0]; }) : (full ? full.rows : []).filter(function (s) { return s[8]; }).map(function (s) { return s[0]; }), now = names.map(function (s, k) { var m = typed && (", " + r.by_size + ",").split(", " + s + ": ")[1]; return [s, typed ? parseInt(m, 10) || 0 : pack[k] || 0]; });
      now.forEach(function (s, k) { var c = make("label", ""); c.appendChild(make("small", "", s[0])); var q = number(s[1], function (v) { now[k][1] = Math.round(v); packed(r, { by_size: words(now) }, now.reduce(function (a, b) { return a + b[1]; }, 0)); }, off); q.id = "b-pack-" + s[0]; q.setAttribute("aria-label", "Size " + s[0] + " in one pack"); c.appendChild(q); line.appendChild(c); });
      box.appendChild(line); if (typed && !off && r.pack_size) box.appendChild(press("Back to the pack from its shares", function () { save(r, { by_size: "" }); }));
    }
    return box;
  }
  function packed(r, set, size) {      /* a quantity that was typed in units becomes whole packs, and says so: counted again at each box of the pack, until the dialog closes */
    var units = B.packing, count; if (!units || !size) { save(r, set); return; }
    count = Math.ceil(units / size - 1e-9); set.a_store_gets = count; set.in_packs = 1; set.first_order = SAME;
    save(r, set, function () { tell(n(units) + " a store is " + n(Math.round(100 * units / size) / 100) + " packs: " + many(count, "pack") + ", " + n(count * size) + "."); });
  }
  function more(r, f, off) {
    var d = make("div", "ivn-stack"), homes = [["", "The item's usual one"]].concat(S.buy.warehouses.map(function (w) { return [w, w]; })); if (r.filled_from && S.buy.warehouses.indexOf(r.filled_from) < 0) homes.push([r.filled_from, r.filled_from]);
    if (f.likes.length > 1) d.appendChild(field("Sells like the color", pick([["", "All its colors together"]].concat(f.likes.map(function (c) { return [c, c]; })), r.similar_color, function (v) { save(r, { similar_color: v }); }, off), "Of " + r.similar_name + "."));
    d.appendChild(field("Filled from", pick(homes, r.filled_from, function (v) { save(r, { filled_from: v }); }, off), "Only for stores a warehouse fills. The app then drafts the warehouse's buy too."));
    d.appendChild(field("And for the warehouse", number(r.for_warehouse, function (v) { save(r, { for_warehouse: Math.round(v) }); }, off), (r.in_packs ? "In packs. " : "") + "Bought beyond what the stores are sent, so that their first reorders find stock."));
    d.appendChild(field("Start a reorder level too", pick([["As the change says", "As the change says"], ["Yes", "Yes"], ["No", "No"]], r.level_too || "As the change says", function (v) { save(r, { level_too: v }); }, off), "It starts once this first order has arrived."));
    return d;
  }

  /* ── a style in several colors ── */
  function byColor(r, colors, name, at) {
    var box = put($("k-body")); $("k-title").textContent = "The colors of " + name; box.appendChild(make("p", "", "Each color you tick gets a line of its own in " + at + ", in place of the line for the whole style. A color you leave out does not join."));
    colors.forEach(function (c) { var l = make("label", "rng-tick"), i = make("input"); i.type = "checkbox"; i.value = c; i.checked = true; l.appendChild(i); l.appendChild(make("span", "", c)); box.appendChild(l); });
    $("k-do").onclick = function () {
      var colors = Array.prototype.filter.call(box.querySelectorAll("input"), function (i) { return i.checked; }).map(function (i) { return i.value; }); if (!colors.length) { ivnKit.toast("Tick at least one color."); return; }
      ivnKit.closeDialog($("d-colors")); ivnKit.toast("Making a line for each color."); P.post("colors", ask({ line: r.name, colors: colors })).then(function (x) { if (x.state !== "ok") { note(x.why || "It was not saved.", null, true); return; } P.load(); });
    };
    ivnKit.openDialog($("d-colors"));
  }

  /* ── one store's sizes ── */
  function lines(item) {      /* this change's lines whose first order reaches the store: its own line of a color wins over its cluster's */
    var out = {}, store = S.one.store; Object.keys(S.mine).map(function (k) { return S.mine[k]; }).forEach(function (x) {
      if (x.item !== item || x.does !== "Add" || !(x.store === store || !x.store && S.one.member.indexOf(x.cluster) >= 0)) return; if (!out[x.color] || x.store) out[x.color] = x; });
    return Object.keys(out).sort().map(function (k) { return out[k]; }).filter(function (x) { return x.first || x.store; });      /* a store's own line, with a first order or to give it one */
  }
  function one(rowName, item, at) {
    var job = B.oneJob = (B.oneJob || 0) + 1, ls = lines(item), x = ls[at || 0], store = S.one.store, body = put($("o-body")); if (!x) return; $("o-title").textContent = rowName + " at " + store; $("o-do").disabled = true;
    if (ls.length > 1) body.appendChild(field("Color", pick(ls.map(function (l, i) { return [String(i), l.color]; }), String(at || 0), function (v) { one(rowName, item, +v); })));
    body.appendChild(make("p", "ivn-muted", "Working it out")); ivnKit.openDialog($("d-own"));
    var get = function () { return P.post("split", P.about({ clusters: x.cluster ? [x.cluster] : S.one.member, items: [item], full: x.name })); };
    var show = function (a) {
      if (job !== B.oneJob) return;      /* another color, or another item, is on the screen by now */
      var f = a.figs && a.figs[x.name], got = f && f.full && f.full.by.filter(function (s) { return s[0] === store; })[0]; body.removeChild(body.lastChild);
      if (a.state !== "ok" || !f || !got && !x.store) { body.appendChild(make("p", "rng-warn", a.why || (f && f.wrong) || (a.wider && "This change holds items of more than one item group. Pick " + a.wider + " under Item group first.") || "Its sizes could not be worked out.")); return; }
      if (f.colors.length > 1) { body.appendChild(make("p", "", "It is made in " + f.colors.length + " colors, and a first order is given color by color.")); body.appendChild(button("Plan it by color", "ivn-btn-sm", function () { ivnKit.closeDialog($("d-own")); byColor(x, f.colors, rowName, store); })); return; }
      body.appendChild(make("p", "", x.store ? "This store's own first order. Type how many it gets, or each size, and save." : "What this store gets of " + x.cluster + "'s first order. Change a size and save: the store then has a line of its own, and later changes of its cluster do not reach this item here." + (x.shared ? " The cluster's whole total is then shared among its other stores, and this store's comes on top: lower the total if it should not." : "")));
      var line = make("div", "rng-pack"), sum = make("p", "", ""), names = f.sizes.length ? f.sizes.map(function (s) { return s[0]; }) : f.names.length ? f.names : [""];
      var total_ = function () { var all = boxes.reduce(function (t, b) { return t + Math.max(0, Math.round(Number(b.value) || 0)); }, 0); sum.textContent = all ? "In all " + n(all) : "This store gets no first order then. Where reorder levels start for this item, its level orders it, on its day."; };
      var boxes = names.map(function (s, k) {
        var c = make("label", ""), i = number(got ? got[1][k] : 0, total_); c.appendChild(make("small", "", s || "Units")); i.addEventListener("input", total_); i.setAttribute("aria-label", (s ? "Size " + s : "Units") + " at " + store); c.appendChild(i); line.appendChild(c); return i; });
      if (x.store && f.names.length) body.appendChild(field("How many in all, split by the sizes that sell", number(0, function (v) {      /* saved on the line, and its split comes back */
        P.post("first", P.about({ put: [{ name: x.name, seen: f.line.modified, set: { first_order: SAME, a_store_gets: Math.round(v), by_size: "", in_packs: 0, pack_size: 0 } }], full: x.name })).then(function (b) { if (job !== B.oneJob) return; while (body.lastChild) body.removeChild(body.lastChild); body.appendChild(make("p")); if (b.figs && b.figs[x.name].wrong) { body.removeChild(body.lastChild); body.appendChild(make("p", "rng-warn", b.figs[x.name].wrong)); body.appendChild(make("p")); } show(b); });
      })));
      body.appendChild(line); body.appendChild(sum); if (x.store && S.one.member.length) body.appendChild(button("Take this store's own line off", "rng-link", function () { ivnKit.closeDialog($("d-own")); P.save([], [x.name]); })); total_(); $("o-do").disabled = false;
      $("o-do").onclick = function () {
        $("o-do").disabled = true;
        P.post("own", P.about({ line: x.name, store: store, sizes: names.map(function (s, k) { return [s, Math.max(0, Math.round(Number(boxes[k].value) || 0))]; }) })).then(function (b) {
          if (b.state !== "ok") { $("o-do").disabled = false; ivnKit.toast(b.why || "It was not saved.", { kind: "error" }); return; }
          ivnKit.closeDialog($("d-own")); ivnKit.toast(x.store ? "Saved for " + store + "." : store + " has a line of its own in your change."); P.load();
        });
      };
    };
    get().then(function (a) {
      if (job !== B.oneJob) return;
      if (a.state !== "ok" || !a.left) { show(a); return; }      /* the cluster's other stores are not read yet: their sales share the sizes too */
      body.lastChild.textContent = "Reading the sales of the other stores of " + (x.cluster || S.one.member.join(", ")); P.readAll(x.cluster ? [x.cluster] : S.one.member, function () { get().then(show); }, function (why) { show({ state: "slow", why: why }); });
    });
  }

  function start() {
    table = P.Table($("buy-wrap"), $("buy-body"), P.ROW, row);
    $("buy-q").addEventListener("input", function () { B.q = this.value.trim().toLowerCase(); draw(true); });
    $("buy-levels").addEventListener("change", function () {
      var on = this.checked; P.post("first", ask({ put: [], levels: on ? 1 : 0 })).then(function (x) { if (x.state !== "ok") { note(x.why || "It was not saved.", null, true); return; } S.buy.start_levels = on ? 1 : 0; ivnKit.toast(on ? "Reorder levels start once the first orders have arrived." : "No reorder level starts for these items, but for a line that says otherwise."); load(S.buy); });
    });
    $("buy-copy").addEventListener("click", function () { if (B.typing || B.asking || !B.said) window.rngWait(); else copyOrder(); }); $("d-buy").addEventListener("close", function () { B.open = null; });
  }
  function settled(go) { B.lost = B.unsent = ""; (B.saving || Promise.resolve()).then(function () { B.unsent = B.lost; go(B.lost); }); }      /* once everything typed is saved; else why one of them was not */
  return { settled: settled, start: start, load: load, draw: draw, one: one, lines: lines, state: B, openLine: openLine, byColor: byColor, shown: shown };
};
