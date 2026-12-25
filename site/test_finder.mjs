// site/test_finder.mjs — the Needs page's finder and the Samples page's filters, run in node against the BUILT site and the scripts it ships.
//
//     python3 site/build.py site/_out && node site/test_finder.mjs site/_out
//
// The distributor's three lines (the box's own placeholder) each find their card through the site's own search, and every card's
// own words fit closely; a line the catalogue does not hold gets no verdict and stays out of the plan; a list arrives by ?list= and
// ?q=; "Plan these needs" opens Plan a project with the ids, and Plan a project reads them back; each card's recipes and samples are
// a page of this site or a kit file. The filters narrow the built page's own cards by words, industry and way in, a sample for
// every industry shows under each, and a group's count follows the filter on the page itself.
import { createRequire } from "node:module";
import { readFileSync, existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));
const out = path.resolve(process.argv[2] || path.join(here, "_out"));
const MiniSearch = require(path.join(out, "assets/vendor/minisearch-7.2.0/index.js"));
const search = require(path.join(out, "assets/search.js"));
const finder = require(path.join(out, "assets/finder.js"));
const samples = require(path.join(out, "assets/samples.js"));
const plan = require(path.join(out, "assets/plan.js"));
const docs = JSON.parse(readFileSync(path.join(out, "search-index.json"), "utf8"));
const catalogue = JSON.parse(readFileSync(path.join(out, "catalogue.json"), "utf8"));
const needsPage = readFileSync(path.join(out, "needs/index.html"), "utf8");
const samplesPage = readFileSync(path.join(out, "samples/index.html"), "utf8");
const home = readFileSync(path.join(out, "index.html"), "utf8");

const ms = search.create(docs, MiniSearch);
const cards = Object.fromEntries(catalogue.map((c) => [c.page, c]));
const unescape = (s) => s.replace(/&#10;/g, "\n").replace(/&#x0*a;/gi, "\n").replace(/&quot;/g, '"').replace(/&#x27;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");

let red = 0;
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${ok || !detail ? "" : "\n  " + detail}`);
  if (!ok) red++;
};
const shownFor = (line, choice) => {
  const hits = finder.fits(search, ms, line, cards), pick = finder.picked(hits, choice);
  return pick === finder.NONE ? null : cards[hits[pick].id];
};
const first = (line) => shownFor(line);

// the three lines the box opens with, as its placeholder
const placeholder = unescape(needsPage.match(/<textarea id="finder-list"[^>]*placeholder="([^"]*)"/)?.[1] || "");
const THREE = { "Branch sees only own + HQ stock": "branch-sees-own-stock",
                "Cap manager discount overrides per branch per day": "manager-approval-cap-per-day",
                "Item price list with photos": "price-list-with-photos" };
check("the box opens empty, with the distributor's three lines as its placeholder", placeholder === Object.keys(THREE).join("\n"), JSON.stringify(placeholder));
check("the box holds no text of its own", /<textarea id="finder-list"[^>]*><\/textarea>/.test(needsPage));
for (const [line, id] of Object.entries(THREE)) {
  check(`"${line}" finds ${id}`, first(line)?.id === id, first(line)?.id);
}
check("each line offers up to two more matches", finder.fits(search, ms, Object.keys(THREE)[0], cards).length === 3);

// the Consulting team's phrase, and two neighbours: a customer says "mandatory" or "required" for a field that must be filled
const WALK = "shipping address mandatory for purchase order";
check(`"${WALK}" finds field-made-mandatory, ahead of the EDI need`, first(WALK)?.id === "field-made-mandatory", first(WALK)?.id);
check("that need is a Desk setting: door configure, no sample", cards["needs/documents/field-made-mandatory.html"]?.door === "configure" && cards["needs/documents/field-made-mandatory.html"]?.apps.length === 0);
const PHONE = "customer phone mandatory on a sale";
check(`"${PHONE}" finds require-new-customer-phone-or-email first`, first(PHONE)?.id === "require-new-customer-phone-or-email", first(PHONE)?.id);
const REASON = "reason required on a refund";
check(`"${REASON}" fits reason-codes closely, so it is shown`, first(REASON)?.id === "reason-codes", first(REASON)?.id);
const topHit = (q) => cards[finder.fits(search, ms, q, cards)[0]?.id]?.id;
check("must be filled and compulsory reach the same need as mandatory",
  ["must be filled", "compulsory field on a purchase order"].every((q) => topHit(q) === "field-made-mandatory"), ["must be filled", "compulsory field on a purchase order"].map(topHit).join(", "));

// the App library apps that answer a need: written into catalogue.json at build time; the finder reads no library
const byId = Object.fromEntries(catalogue.map((c) => [c.id, c]));
const fakeDoc = { createElement: (tag) => ({ tag, children: [], appendChild(n) { this.children.push(n); return n; }, textContent: "" }),
                  createTextNode: (text) => ({ text }) };
const lineOf = (id) => finder.libraryLine(fakeDoc, byId[id]);
const linkTitles = (p) => p.children.filter((n) => n.tag === "a").map((a) => a.textContent);
check("a need answered by a sample names the sample's App library app, linked", linkTitles(lineOf("require-new-customer-phone-or-email")).join() === "Till field rules" &&
  lineOf("require-new-customer-phone-or-email").children.find((n) => n.tag === "a").href === "https://library.ivendnext.app/apps/ivendnext_fld");
check("its line starts In the App library:", lineOf("require-new-customer-phone-or-email").children[0].textContent === "In the App library: ");
check("a need answered by a library app that is no sample names it (the app: line)", linkTitles(lineOf("erp-acumatica")).join() === "Acumatica" &&
  byId["erp-acumatica"].apps[0].url === "https://library.ivendnext.app/apps/ivendnext_acumatica" && byId["erp-acumatica"].samples.length === 0);
check("a connector that is Coming soon names no app", lineOf("erp-sap-business-one") === null && byId["erp-sap-business-one"].status === "not-yet");
// the finder itself, on a stand-in document: the line reaches the row the partner reads (and none where no app answers)
{
  const mk = (tag = "div", attrs = {}) => ({ tag, attrs, children: [], listeners: {}, hidden: false, value: "", className: "", _text: "", href: "",
    getAttribute(k) { return this.attrs[k]; }, addEventListener(k, f) { this.listeners[k] = f; },
    appendChild(n) { this.children.push(n); return n; },
    set textContent(v) { this._text = v; if (v === "") this.children = []; }, get textContent() { return this._text; } });
  const walk = (n, f) => { f(n); (n.children || []).forEach((c) => walk(c, f)); };
  const run = async (line) => {
    const ids = { finder: mk("section", { "data-root": "" }), "finder-list": mk("textarea"), "finder-out": mk("ol"), "finder-plan": mk("p"),
                  "finder-plan-link": mk("a"), "finder-count": mk("span") };
    const doc = { getElementById: (k) => ids[k], createElement: (tag) => mk(tag), createTextNode: (text) => ({ text }) };
    Object.assign(globalThis, { ivnSearch: search, MiniSearch, location: { search: "?q=" + encodeURIComponent(line) }, addEventListener() {},
      fetch: async (url) => ({ json: async () => JSON.parse(readFileSync(path.join(out, url), "utf8")) }) });
    finder.wire(doc);
    await new Promise((r) => setTimeout(r, 400));
    const found = [];
    walk(ids["finder-out"], (n) => { if (n.tag === "a" && /library\.ivendnext\.app/.test(n.href)) found.push(n); });
    return found;
  };
  const erp = await run("Our Acumatica ERP receives sales, stock moves and purchasing");
  check("the finder row for an ERP line links the App library app", erp.some((n) => n.href === "https://library.ivendnext.app/apps/ivendnext_acumatica" && n.textContent === "Acumatica"),
    JSON.stringify(erp.map((n) => n.href)));
  check("a finder row for a need no app answers links no library app", (await run("A coded reason required when a cashier voids")).length === 0);
}
check("a need no app answers shows no line", lineOf("reason-codes") === null && lineOf("field-made-mandatory") === null);
check("a need that uses a sample only as a starting point opts out with app: none", byId["wine-club-shipments-and-allocations"].apps.length === 0 && byId["wine-club-shipments-and-allocations"].samples.length > 0);
check("every app a card names is an address of the library", catalogue.every((c) => c.apps.every((a) => /^https:\/\/library\.ivendnext\.app\/apps\/[a-z][a-z0-9_]*$/.test(a.url) && a.title)));
check("an app named twice shows once", catalogue.every((c) => new Set(c.apps.map((a) => a.app)).size === c.apps.length));
check("the finder calls no library at run time", !/library\.ivendnext\.app/.test(readFileSync(path.join(out, "assets/finder.js"), "utf8").replace(/\/\*[\s\S]*?\*\//, "")));
check("the box says it also names ready-made apps", /It also names the ready-made apps in the App library/.test(needsPage));
const needPage = readFileSync(path.join(out, "needs/reports/sales-below-list-price-audit.html"), "utf8");
check("a need's own page names its App library app under its title", /<\/h1><p class="in-library">In the App library: <a href="https:\/\/library\.ivendnext\.app\/apps\/ivendnext_pda">Below list price<\/a><\/p>/.test(needPage));

// what a list looks like
check("a list splits by line, blanks and single letters set aside, a semicolon kept",
  JSON.stringify(finder.lines(" a list \r\n\n bb;c d\nx ")) === JSON.stringify(["a list", "bb;c d"]), JSON.stringify(finder.lines(" a list \r\n\n bb;c d\nx ")));
check("of a row copied from a sheet, its longest cell", JSON.stringify(finder.lines("1\tGift cards\tHigh\n12\tItem price list with photos\tMust have")) === JSON.stringify(["Gift cards", "Item price list with photos"]));
check("a long list is read whole", finder.lines(Array.from({ length: 200 }, (_, i) => "need " + i).join("\n")).length === 200);
check("?list= fills the box, with its line breaks", finder.given("?list=" + encodeURIComponent("one\r\ntwo")) === "one\r\ntwo");
check("?q= fills it too, and ?list= wins", finder.given("?q=abc") === "abc" && finder.given("?q=abc&list=def") === "def" && finder.given("") === "");
check("a line of nonsense finds no need", finder.fits(search, ms, "zzqxv wqkjh", cards).length === 0);

// a line the catalogue does not hold: no verdict, the nearest offered, nothing in the plan until the reader picks one
const OFF = ["Staff rota and shift scheduling", "Mortgage advice for store staff", "Biometric login for cashiers", "Football pitch bookings",
             "Fleet maintenance for delivery vans", "Fuel cards for the sales reps", "Wedding photography packages"];
check('"Accounting general ledger" finds the card that says finance stays in the ERP', shownFor("Accounting general ledger")?.id === "finance-stays-in-your-erp", shownFor("Accounting general ledger")?.id);
for (const line of OFF) check(`"${line}" gets no verdict`, shownFor(line) === null, shownFor(line)?.id);
const off = finder.fits(search, ms, OFF[1], cards);
check("the nearest needs are still offered, and one the reader picks is shown", off.length > 0 && shownFor(OFF[1], 0)?.id === cards[off[0].id].id);
check("None of these sets a close match aside", shownFor(Object.keys(THREE)[0], finder.NONE) === null);
const loose = catalogue.filter((c) => shownFor(c.asks)?.id !== c.id);
check("every card's own words fit closely and find that card", loose.length === 0, loose.map((c) => c.id).slice(0, 5).join(", "));

// Plan these needs, and each card's lists
const ids = Object.values(THREE);
const href = finder.planHref("../", ids);
check("Plan these needs opens plan.html?needs=…", href === "../plan.html?needs=" + ids.join(","), href);
check("Plan a project reads those ids back", JSON.stringify(plan.ids(href.slice(href.indexOf("?")))) === JSON.stringify(ids));
const notPage = catalogue.flatMap((c) => finder.uses(c)).filter((u) => u.page && !existsSync(path.join(out, u.page)));
check("every recipe and sample the finder links is a built page or a kit file", notPage.length === 0, JSON.stringify(notPage[0]));
check("a card with a kit file shows it on GitHub", catalogue.flatMap((c) => finder.uses(c)).some((u) => !u.page && u.url.includes("github.com/ivendnext-developers/partner-kit/")));
check("each card names its door and its area", catalogue.every((c) => c.door_name && c.area_name));

// the page and the home page's box
check("the finder sits under the page's first sentence, hidden until its script shows it",
  /<\/h1>\s*<p class="lead">|<\/h1>\s*<p>/.test(needsPage) && needsPage.indexOf('id="finder"') < needsPage.indexOf('id="new-and-changed"') && /<section id="finder"[^>]* hidden>/.test(needsPage));
check("the script is a file of the site, after search.js", needsPage.includes('<script src="../assets/finder.js" defer></script>') &&
  needsPage.indexOf("assets/search.js") < needsPage.indexOf("assets/finder.js"));
check("the catalogue and the index arrive when the box is first used, not with the page", !/fetch\(/.test(readFileSync(path.join(out, "assets/finder.js"), "utf8").split("function load()")[0]));
check("the home page's box is a plain form to the finder", /<form class="finder-strip" action="needs\/index\.html" method="get">/.test(home) && /<textarea id="home-list" name="list"/.test(home));

// the Samples page's filters, over the built page's own cards
const CARD = /<li class="card sample" data-sn="([^"]*)" data-job="([^"]*)" data-text="([^"]*)" data-door="([^"]*)" data-ind="([^"]*)">/g;
const everyCard = [...samplesPage.matchAll(CARD)]
  .map((m) => ({ sn: m[1], job: unescape(m[2]), text: unescape(m[3]), door: unescape(m[4]), industries: unescape(m[5]).split("|") }));
const index = JSON.parse(readFileSync(path.join(out, "samples/index.json"), "utf8")).samples;
const planned = index.filter((e) => e.planning).length;
const built = everyCard.filter((c) => c.job !== "Planning");          // a sample with a planning tool has a second card under Planning
const shown = (f) => samples.count(everyCard, f);
check("every sample has a card with what the filters read", built.length === index.length && built.every((c) => c.sn && c.job && c.text && c.industries.length));
check("a sample with a planning tool has a second card under Planning, counted once",
      planned > 0 && everyCard.length === index.length + planned && shown({}) === index.length && shown({ job: "Planning" }) === planned);
const stock = index.filter((e) => e.job === "Stock").length;
check("a job narrows to its samples, and a job with an industry to both",
      stock > 0 && shown({ job: "Stock" }) === stock &&
      shown({ job: "Stock", industry: "Grocery" }) === index.filter((e) => e.job === "Stock" && (e.industries.includes("Grocery") || e.industries.includes("every industry"))).length);
check("the address carries the choice, its parts in one order",
      samples.query({ words: " bin  ", job: "Stock", industry: "Hardware and DIY", door: "Manifest" }) === "?q=bin&job=Stock&industry=Hardware%20and%20DIY&way=Manifest" &&
      samples.query({ words: "", job: "", industry: "", door: "" }) === "");
check("no filter shows them all", shown({}) === built.length);
check("words narrow, all of them must match", shown({ words: "bin" }) > 0 && shown({ words: "bin" }) < built.length && shown({ words: "BIN zzqxv" }) === 0);
const someDoor = built.find((c) => c.door).door;
check("a way in narrows to exactly that door", shown({ door: someDoor }) === built.filter((c) => c.door === someDoor).length && shown({ door: someDoor }) < built.length);
const every = built.filter((c) => c.industries.includes("every industry")).length;
const grocery = built.filter((c) => c.industries.includes("Grocery")).length;
check("an industry shows its own samples and those for every industry", every > 0 && grocery > 0 && shown({ industry: "Grocery" }) === every + grocery && shown({ industry: "Grocery" }) < built.length);
const groups = [...samplesPage.matchAll(/<section class="sgroup" data-group="([^"]+)"><h2 id="[^"]+">[^<]*<span class="gcount">(\d+)<\/span>/g)];
check("each group's count is its cards, and the groups hold every sample", groups.length > 1 && groups.reduce((n, g) => n + Number(g[2]), 0) === everyCard.length);

// the filters on the page itself: a small stand-in for the browser's document, holding the built page's own groups and cards
{
  const node = (attrs = {}) => ({ hidden: false, attrs, value: "", textContent: "", listeners: {}, getAttribute(k) { return this.attrs[k]; },
    addEventListener(k, f) { this.listeners[k] = f; } });
  const sections = [...samplesPage.matchAll(/<section class="sgroup" data-group="([^"]+)">(.*?)<\/section>/gs)];
  const tocLines = {};
  const groupNodes = sections.map((m) => {
    const cardsIn = [...m[2].matchAll(CARD)]
      .map((c) => node({ "data-sn": c[1], "data-job": unescape(c[2]), "data-text": unescape(c[3]), "data-door": unescape(c[4]), "data-ind": unescape(c[5]) }));
    const g = node({ "data-group": m[1] }), count = node();
    g.cardsIn = cardsIn; g.count = count;
    g.querySelector = () => count;
    g.querySelectorAll = () => cardsIn.filter((c) => !c.hidden);
    tocLines[m[1]] = node();
    return g;
  });
  const ids = Object.fromEntries(["sample-filters", "sf-q", "sf-job", "sf-ind", "sf-door", "sf-count", "sf-none"].map((k) => [k, node()]));
  const options = (id) => [...samplesPage.match(new RegExp(`<select id="${id}">(.*?)</select>`))[1].matchAll(/<option value="([^"]*)">([^<]*)<\/option>/g)]
    .map((o) => ({ value: unescape(o[1]), textContent: unescape(o[2]) }));
  for (const id of ["sf-job", "sf-ind", "sf-door"]) ids[id].options = options(id);
  const all = groupNodes.flatMap((g) => g.cardsIn);
  const after = node(), refs = node();                       // what follows the samples: the reference apps, and the table
  Object.assign(refs, { id: "reference-apps", nextElementSibling: after });
  ids["reference-apps"] = refs;
  tocLines["reference-apps"] = node();
  const doc = { getElementById: (k) => ids[k], querySelectorAll: (s) => (s === ".sgroup" ? groupNodes : all),
                querySelector: (s) => { const m = /href="#([^"]+)"/.exec(s); return m && tocLines[m[1]] ? { parentNode: tocLines[m[1]] } : null; } };
  const diy = built.filter((c) => c.industries.includes("Hardware and DIY")).length;
  const loc = { pathname: "/samples/", search: "?industry=Hardware%20and%20DIY&job=Stock&q=zzqxv&way=Nowhere", hash: "#stock" };
  const hist = { at: null, state: null, steps: 0, replaceState(s, _t, url) { this.at = url; this.state = s; },
                 pushState(s, _t, url) { this.at = url; this.state = s; this.steps++; } };
  const did = (type, id) => ({ type, target: ids[id] });
  const run = samples.wire(doc, loc, hist);
  check("the script shows the filters", ids["sample-filters"].hidden === false);
  check("a link's choice is on the page when it opens, and a value off the list is no choice",
        diy > 0 && ids["sf-ind"].value === "Hardware and DIY" && ids["sf-job"].value === "Stock" && ids["sf-q"].value === "zzqxv" && ids["sf-door"].value === "" &&
        ids["sf-count"].textContent === "0 samples" && hist.at === null);
  ids["sf-q"].value = ""; ids["sf-job"].value = ""; run(did("input", "sf-job"));
  check("a change is kept in the address, with the place on the page", hist.at === "/samples/?industry=Hardware%20and%20DIY#stock", hist.at);
  check("a link with a space in its industry opens on that industry", ids["sf-count"].textContent === `${every + diy} samples`, ids["sf-count"].textContent);
  const before = hist.steps;
  ids["sf-ind"].value = "Grocery"; run(did("input", "sf-ind")); run(did("change", "sf-ind"));
  check("a choice is one step in the browser's history, though a list says input and change", hist.steps === before + 1, `${hist.steps - before}`);
  ids["sf-q"].value = "s"; run(did("input", "sf-q")); ids["sf-q"].value = "st"; run(did("input", "sf-q"));
  check("words typed in one go are one step", hist.steps === before + 2 && hist.at === "/samples/?q=st&industry=Grocery#stock", `${hist.steps - before} ${hist.at}`);
  ids["sf-q"].value = ""; run(did("input", "sf-q"));
  check("the count follows the filter", ids["sf-count"].textContent === `${every + grocery} samples` && groupNodes.every((g) => g.hidden === (g.count.textContent === 0)),
        ids["sf-count"].textContent);
  const said = (id, value) => ids[id].options.find((o) => o.value === value).textContent;
  check("beside each choice, what it would show with the others as they are",
        said("sf-job", "Stock") === `Stock (${shown({ industry: "Grocery", job: "Stock" })})` && said("sf-job", "") === `Any job (${every + grocery})` &&
        said("sf-ind", "") === `Any industry (${index.length})` && said("sf-ind", "Grocery") === `Grocery (${every + grocery})`,
        `${said("sf-job", "Stock")} · ${said("sf-ind", "")}`);
  ids["sf-q"].value = "zzqxv"; run();
  check("no match: every group hides, and the page says so", groupNodes.every((g) => g.hidden) && ids["sf-none"].hidden === false && ids["sf-count"].textContent === "0 samples");
  ids["sf-q"].value = ""; ids["sf-ind"].value = ""; run();
  check("nothing chosen: the reference apps show", !refs.hidden && !after.hidden && !tocLines["reference-apps"].hidden);
  check("cleared: every sample again, each once", ids["sf-count"].textContent === `${index.length} samples` && ids["sf-none"].hidden === true && groupNodes.every((g) => !g.hidden));
  ids["sf-job"].value = "Planning"; run();
  check("Planning shows its group alone", ids["sf-count"].textContent === `${planned} samples` && groupNodes.filter((g) => !g.hidden).map((g) => g.attrs["data-group"]).join() === "planning");
  check("a narrowed list ends with its samples: the reference apps, what follows them and their line hide",
        refs.hidden && after.hidden && tocLines["reference-apps"].hidden);
  check("a hidden group's line in On this page hides with it",
        groupNodes.some((g) => g.hidden) && groupNodes.every((g) => tocLines[g.attrs["data-group"]].hidden === g.hidden));
}

// the browser's own entry: the built file, run as a page runs it, opens on the link's choice
{
  const vm = await import("node:vm");
  const el = (extra = {}) => ({ hidden: false, value: "", textContent: "", options: [], addEventListener() {}, getAttribute: () => "", ...extra });
  const ids = { "sample-filters": el(), "sf-q": el(), "sf-job": el(), "sf-door": el(), "sf-count": el(), "sf-none": el(),
                "sf-ind": el({ options: [{ value: "", textContent: "Any industry" }, { value: "Hardware and DIY", textContent: "Hardware and DIY" }] }) };
  const heard = {};
  const win = { document: { getElementById: (k) => ids[k], querySelectorAll: () => [], querySelector: () => null },
                location: { pathname: "/samples/", search: "?industry=Hardware%20and%20DIY", hash: "" }, history: { replaceState() {} }, addEventListener(k, f) { heard[k] = f; } };
  win.globalThis = win;
  vm.runInNewContext(readFileSync(path.join(out, "assets/samples.js"), "utf8"), win);
  check("opened in a browser, the page reads the choice from its address", ids["sample-filters"].hidden === false && ids["sf-ind"].value === "Hardware and DIY", ids["sf-ind"].value);
  win.location.search = "";
  heard.popstate();
  check("Back puts the choice before it back: the address decides", ids["sf-ind"].value === "", ids["sf-ind"].value);
  // on a phone: a link that carries a choice opens at the filter, a page come back to stays; a change brings the first result under the filter
  const phone = (type, search) => {
    const moved = [], at = (top, bottom) => () => ({ top, bottom });
    const form = el({ getBoundingClientRect: at(1000, 1120), offsetHeight: 120 }), q = el(), on = {};
    form.addEventListener = (k, f) => { on[k] = f; };
    const its = { ...ids, "sample-filters": form, "sf-q": q, "sf-none": el({ getBoundingClientRect: at(-400, -300) }) };
    const w = { ...win, document: { ...win.document, getElementById: (k) => its[k] }, location: { pathname: "/samples/", search, hash: "" },
                history: { pushState() {}, replaceState() {} }, matchMedia: () => ({ matches: true }), scrollBy: (_x, y) => moved.push(y),
                performance: { getEntriesByType: () => [{ type }] } };
    w.globalThis = w;
    vm.runInNewContext(readFileSync(path.join(out, "assets/samples.js"), "utf8"), w);
    return { moved, type(v) { q.value = v; form.getBoundingClientRect = at(-500, -380); on.input({ target: q }); }, leave() { on.change({ target: q }); } };
  };
  const link = "?industry=Hardware%20and%20DIY";
  check("on a phone a link with a choice opens at the filter; one with none, or a page come back to, stays",
        phone("navigate", link).moved.join() === "1000" && !phone("navigate", "").moved.length && !phone("back_forward", link).moved.length);
  const reader = phone("navigate", "");
  reader.type("zzqxv");
  check("a word typed further down brings the first result under the filter", reader.moved.join() === "-536", reader.moved.join());
  reader.leave();
  check("leaving the words box, as a click on a card does, moves nothing", reader.moved.length === 1, reader.moved.join());
}

console.log(red ? `FINDER RED: ${red} failure(s)` : "FINDER GREEN");
process.exit(red ? 1 : 0);
