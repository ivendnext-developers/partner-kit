// site/test_apps.mjs — My apps' first screens (EASY1): the script the site ships, run in node.
//
//     python3 site/build.py site/_out && node site/test_apps.mjs site/_out
//
// The screens' words are the experience spec's rows (J2-01 to J2-04, J2-13, J5-14), word for word; a GitHub return is
// taken only with this tab's state, once, and GitHub's refusal reads M22; a code the command printed is told apart from
// GitHub's; the first word is suggested by the hosting's own rule; and the page carries the hosting page's own content
// policy (only the hosting's door) and none of the site's other scripts.
import { createRequire } from "node:module";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));
const out = path.resolve(process.argv[2] || path.join(here, "_out"));
const a = require(path.join(out, "assets/apps.js"));
const page = readFileSync(path.join(out, "apps.html"), "utf8");

let red = 0;
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${ok || !detail ? "" : "\n  " + detail}`);
  if (!ok) red++;
};

// 1. the words, as the rows write them
const W = a.WORDS;
check("J2-01: the lede, the button and the line under it", W.lede === "Sign in to make, try and publish your apps." &&
  W.signin === "Sign in with GitHub" && W.noGitHub.join("") === "No GitHub account? Make a free one in two minutes with any e-mail, then come back.");
check("J8-22 (M22)", W.m22 === "GitHub did not sign you in. Try again.");
check("J2-02: the labels, the hint and the schedule line", W.company === "Your company" && W.companyName === "Company name" &&
  W.firstWord === "Your first word" && a.wordHint("acme") === "Every app you make starts with it: acme_…. It is yours once you press Continue." &&
  a.wordHint("") === "Every app you make starts with it. It is yours once you press Continue." &&
  a.scheduleLine("1.1") === "I accept the iVendNext Developer Terms (version 1.1)" && W.cont === "Continue");
check("J2-03: the button (its words come from the hosting's door, with the person's login)", W.setUp === "Set up my company");
check("J2-04", W.addPerson === "Add a person" && W.makeOwner === "Make owner" && W.remove === "Remove");
check("J2-13", W.makeToken === "Make a token for a build server" && W.forWhich === "For which apps" &&
  a.allApps("Acme") === "All of Acme's apps" && W.revoke === "Revoke" && W.copy === "Copy");
check("J5-14", W.handOver === "Hand over this app" && W.toWhich === "Their company's first word. They must have signed in to My apps once." &&
  W.moves === "They accept on their My apps. The app keeps its name; its versions, sites, secrets and hosting move to them, and their card pays from the next month." &&
  W.accept === "Accept" && W.refuse === "Refuse" && a.appTitle("acme_member_till") === "ACME MEMBER TILL");

check("Terms §13: a new version is asked on My apps", W.tickTerms === "Tick the iVendNext Developer Terms first." &&
  W.termsNew === "The iVendNext Developer Terms have a new version. Accept it to publish a version or order hosting; everything else works as before.");

// 2. the return from GitHub, and a code from the terminal
const pending = { state: "s".repeat(43), verifier: "v".repeat(64) };
let r = a.readReturn(`?code=abc12345&state=${pending.state}`, pending);
check("a code with this tab's state is taken, with its verifier", r.kind === "signin" && r.verifier === pending.verifier);
check("a code with another state is refused in M22's words", a.readReturn("?code=abc12345&state=x", pending).why === W.m22);
check("GitHub's refusal reads M22", a.readReturn("?error=access_denied&state=x", pending).why === W.m22);
r = a.readReturn("?code=bcdf-ghjk", null);
check("a code the command printed is the command's, not GitHub's", r.kind === "device" && r.code === "BCDF-GHJK");
check("a plain visit is nothing", a.readReturn("", null).kind === "none");
// K192: a reload keeps the sign-in and the screen; nothing else brings a kept session back
{
  const t = 1_700_000_000_000, keep = (o) => JSON.stringify({ session: "sess", at: t - 2000, screen: "app", appId: "acme_kit", ...o });
  let k = a.keptSignIn(keep({}), t, "reload");
  check("K192: a reload within the minute is signed in, on the same app", k && k.session === "sess" && k.screen === "app" && k.appId === "acme_kit");
  check("K192: a tab reopened after closing, a duplicated tab, a link or Back bring back no screen (a new visit opens on the list)",
    ["back_forward", "navigate", "prerender", "", undefined].every((n) => a.keptSignIn(keep({}), t, n) === null));
  check("K192: a reload after the minute starts signed out", a.keptSignIn(keep({ at: t - a.KEEP_MS - 1 }), t, "reload") === null &&
    a.keptSignIn(keep({ at: t + 5000 }), t, "reload") === null);
  check("K192: nothing kept, or a broken or empty one, is signed out", [null, "", "{", "null", keep({ session: "" }), keep({ session: 3 }), keep({ at: "x" })]
    .every((raw) => a.keptSignIn(raw, t, "reload") === null));
  check("K192: a try, a publish or the logs come back to their app's page", ["try", "publish", "logs"].every((s) => {
    const x = a.keptSignIn(keep({ screen: s }), t, "reload"); return x.screen === "app" && x.appId === "acme_kit"; }));
  check("K192: a screen held only in the page (the gallery, Made) comes back to the list, as does an app page with no app",
    ["gallery", "name", "made", "fromsite", "nonsense"].every((s) => a.keptSignIn(keep({ screen: s }), t, "reload").screen === "home") &&
    a.keptSignIn(keep({ appId: null }), t, "reload").screen === "home" && a.keptSignIn(keep({ screen: "people" }), t, "reload").appId === null);
  // what the page does with this tab's storage, on arrival and as it goes
  const fake = (init) => { const m = new Map(init ? [[a.KEEP, init]] : []); return { m, getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k) }; };
  let st = fake(keep({}));
  check("K192: on arrival the kept session is taken out at once, used by a reload", a.takeKept(st, t, "reload").session === "sess" && !st.m.has(a.KEEP));
  st = fake(keep({}));
  check("K192: and taken out at once when it may not be used", a.takeKept(st, t, "navigate") === null && !st.m.has(a.KEEP));
  st = fake();
  a.keepOnLeave(st, t, { session: "sess", screen: "settings", appId: "acme_kit" });
  k = a.takeKept(st, t + 1500, "reload");
  check("K192: what the page keeps as it goes, a reload brings back", k && k.session === "sess" && k.screen === "settings" && k.appId === "acme_kit");
  st = fake();
  a.keepOnLeave(st, t, { session: null, screen: "home" });
  a.keepOnLeave(st, t, { session: "sess", screen: "home", signingOut: true });
  check("K192: nothing is kept when signed out, or once Sign out is pressed", !st.m.has(a.KEEP));
  const src = readFileSync(path.join(out, "assets/apps.js"), "utf8");
  check("K192: the page uses these two for the screen", /var kept = takeKept\(root\.sessionStorage,/.test(src) &&
    /addEventListener\("pagehide", function \(\) \{\s*keepOnLeave\(/.test(src) && (src.match(/setItem\(KEEP,/g) || []).length === 1);
  // W227 F-LW-22: a new visit is still signed in, for the session's own lifetime; Sign out takes it out at once
  const exp = Math.floor(t / 1000) + 3 * 3600, last = (o) => JSON.stringify({ session: "sess", expires: exp, ...o });
  check("F-LW-22: a new visit within the session's lifetime signs in with it", a.storedSignIn(last({}), t) === "sess");
  check("F-LW-22: an ended, broken or empty one does not", [a.storedSignIn(last({ expires: Math.floor(t / 1000) }), t),
    a.storedSignIn(last({ expires: "x" }), t), a.storedSignIn(last({ session: "" }), t), a.storedSignIn(null, t),
    a.storedSignIn("{", t), a.storedSignIn("null", t)].every((x) => x === null));
  st = { m: new Map(), getItem(k) { return this.m.has(k) ? this.m.get(k) : null; }, setItem(k, v) { this.m.set(k, String(v)); }, removeItem(k) { this.m.delete(k); } };
  a.storeSignIn(st, "sess", exp);
  check("F-LW-22: the sign-in stores the session with the hosting's expiry", a.storedSignIn(st.getItem(a.LAST), t) === "sess");
  a.storeSignIn(st, null);
  check("F-LW-22: no session takes it out", !st.m.has(a.LAST));
  a.storeSignIn({ setItem() { throw new Error("blocked"); }, removeItem() { throw new Error("blocked"); } }, "sess", exp);   // a private window
  check("F-LW-22: the page stores it at the sign-in, signs a visit in with it, and Sign out takes it out first",
    src.includes("if (lasting) storeSignIn(lasting, session, r.expires);") &&
    /function signOut\(\) \{\s*signingOut = true;[^\n]*\n\s*storeSignIn\(lasting, null\);/.test(src) &&
    src.includes('(arrival.kind === "none" || arrival.kind === "device" || arrival.kind === "checkout") && (kept || stored)') &&
    src.includes("if (e && e.status === 401 && session === stored) storeSignIn(lasting, null);") &&
    /ev\.key === LAST && !ev\.newValue && session && !signingOut\) \{ session = null;/.test(src) &&
    (src.match(/localStorage/g) || []).length === 1);
}
// the checkout opens in its own tab (this tab keeps its sign-in); its tab comes back to a line, never a sign-in alone
r = a.readReturn("?order=0649c34008d66ea5", null);
check("back from a paid checkout says where to carry on", r.kind === "checkout" && !r.left && /another tab, carry on there\.$/.test(W.backFromCheckout[0]));
check("Publish's checkout link opens in its own tab; Try has none (trying is free)", (readFileSync(path.join(out, "assets/apps.js"), "utf8")
  .match(/href: s\.checkout_url, target: "_blank", rel: "noopener"/g) || []).length === 1);
check("back from a closed checkout says it was not paid", a.readReturn("?order=0649c34008d66ea5&left=1", null).left === true);
check("the sign-in returns to My apps", new URL(a.authorizeUrl("Iv1.x", "st", "ch")).searchParams.get("redirect_uri") === "https://developer.ivendnext.com/apps");

// 3. J2-02: the word the name suggests (web.code_from's rule)
check("derived from the name's first word", a.suggestWord("Acme Retail Solutions") === "acme");
check("letters and digits only, at most 12", a.suggestWord("Über-Store 9 Ltd") === "berstore" && a.suggestWord("abcdefghijklmnop x") === "abcdefghijkl");
check("nothing when it cannot start with a letter", a.suggestWord("9to5 Stores") === "");

// 4. the page: its own policy, its one script
const csp = (page.match(/http-equiv="Content-Security-Policy" content="([^"]+)"/) || [])[1] || "";
check("the page's own content policy reaches only this site and the hosting", csp.includes("connect-src 'self' https://hosting.ivendnext.app") && !csp.includes("'unsafe"));
check("its one script, none of the site's others", page.includes("assets/apps.js") && !page.includes("assets/search.js") && !page.includes("assets/analytics.js"));
check("without script the page says what it is", page.includes("Sign in to make, try and publish your apps."));
// J5-14: after Accept the app is yours, with its hosting's checkout; going home must not clear it (walk, 2026-11-01)
check("Accept says the app is yours, with its hosting's checkout",
  a.acceptedWords("acme_member_till", { hosting: { orders: [{ checkout_url: "https://checkout.stripe.com/c/pay/x" }] } }) ===
    "ACME MEMBER TILL is yours. Give your card for its hosting from the next month: https://checkout.stripe.com/c/pay/x" &&
  a.acceptedWords("acme_member_till", { hosting: { orders: [] } }) === "ACME MEMBER TILL is yours.");
const src = readFileSync(path.join(out, "assets/apps.js"), "utf8");
check("Terms §13: My apps' first screen shows the tick when the company is due, and Accept records it",
  src.includes("if (who.terms_due) box.appendChild(vTerms());") &&
  src.includes('call("POST", "/terms", { schedule_version: who.schedule_version })') &&
  src.includes("if (!tick.checked) { say(WORDS.tickTerms, true); render(); return; }") &&
  src.includes('call("GET", "/whoami").then(function (w) { if (w.terms_due !== who.terms_due) { who = w; render(); } }, function () {});'));
check("Accept's words are said after going home, which clears the last message",
  /go\("home"\);[^\n]*\n\s*say\(acceptedWords\(o\.app, r\)\);\s*\n\s*render\(\);/.test(src));


// ── EASY3a: the list, New app's gallery, Name, Made, Settings, the app's page ──
const G = a.G;
const INSIDE_WORDS = /event feed|\bcontainer\b|byte for byte|extension point|CHECK GREEN|\bmanifest\b/i;
check("ivn login's code survives setting up the company", src.includes("data = { deviceCode: root.sessionStorage.getItem(CODE)"));
const index = JSON.parse(readFileSync(path.join(out, "samples/index.json"), "utf8"));
const catalogue = JSON.parse(readFileSync(path.join(out, "catalogue.json"), "utf8"));
const plan = require(path.join(out, "assets/plan.js"));
const by = Object.fromEntries(index.samples.map((s) => [s.name, s]));

check("J2-05: the empty list and New app", G.noApps === "You have no apps yet." && G.newApp === "New app");
check("J1-03: the search's label and the three tabs", G.search === "Search by sample (S23, checkout limits) or by what your customer asked" &&
  JSON.stringify(G.tabs.map((t) => t[1])) === JSON.stringify(["By industry", "By what it does", "By recipe"]));
check("J1-05: the App library's twelve industries", a.INDUSTRIES.length === 12 && a.INDUSTRIES.includes("Distribution and warehousing"));
check("J1-06: the doors' plain words, as the row's examples", a.doorWords("Check before payment") === "A check when the cashier presses Pay" &&
  a.doorWords("Till key") === "A key the cashier taps" && a.doorWords("Manifest") === "Your own lists and forms in Desk" &&
  a.doorWords("Desk action") === "A button in Desk" && a.doorWords("Event feed") === "Something that happens after each sale" &&
  a.doorWords("Document check") === "A check before a back-office document is submitted");   // never a till sale (guide chapter 9)
const doors = [...new Set(index.samples.filter((s) => a.tickable(s) && s.door).map((s) => s.door))];
check("J1-06: every door a sample has is said in plain words", doors.every((d) => a.DOOR_WORDS[d]), doors.filter((d) => !a.DOOR_WORDS[d]).join(", "));

let f = a.search(index, catalogue, "S23");
check("J1-13: S23 is first, once", f.samples[0].name === "s23_till_guard" && f.samples.filter((s) => s.name === "s23_till_guard").length === 1);
f = a.search(index, catalogue, "checkout limits");
check("J1-13: checkout limits finds S23 first", f.samples[0] && f.samples[0].name === "s23_till_guard");
f = a.search(index, catalogue, "no more than 50 of one item");
check("J1-04: a need in the customer's words finds its sample, with the need it serves", f.samples.length > 0 &&
  Object.values(f.forNeeds).flat().some((n) => /50/.test(n)), JSON.stringify(f.samples.map((s) => s.name)));
check("J1-04: each sample once", f.samples.length === new Set(f.samples.map((s) => s.name)).size);
f = a.search(index, catalogue, "zzqx flibbertigibbet");
check("J1-03: no match says so, with Ask for it", f.none && G.none + G.ask === "No sample or need matches these words. Try other words, or ask for it: Ask for it");
f = a.search(index, catalogue, "");
check("J1-08: with no words every sample is a card, the configuration packs apart, never ticked",
  f.samples.length === index.samples.filter((s) => a.tickable(s)).length && f.packs.every((s) => s.config_pack) && f.packs.length >= 2);
const desk = catalogue.find((c) => c.door === "configure");
f = a.search(index, catalogue, desk.asks);
check("J1-08: a Configure need is listed under Set in Desk first, never a card", f.desk.some((c) => c.id === desk.id) && G.desk === "Set in Desk first: no app needed");
const nope = catalogue.find((c) => c.status === "not-yet");
f = a.search(index, catalogue, nope.asks);
check("J1-09: a need not yet possible is under Cannot be built today", f.cannot.some((c) => c.id === nope.id) && G.cannot === "Cannot be built today: ");
check("J1-09: Claim a need's words", G.claim === "Claim a need: we hold back from it for 90 days while you build it.");
check("J1-12, Ask for it opens the public Tell us what is missing page with the need's words, never the members-only form",
  a.askUrl(nope) === a.ASK_PAGE + "#open-a-form" && !a.askUrl(nope).includes("partner-feedback") &&
  a.CLAIM_FORM === "/roadmap.html#claim-a-need" &&
  src.includes("writeText(askWords(c, words))") && G.askCopied === "Your need's words are copied: paste them as the form's title.");
const formed = catalogue.find((c) => (c.request_forms || []).length);
check("J1-12: a need whose card names its form opens that form", a.askUrl(formed) === formed.request_forms[0].url);
check("J1-11: the shortlist and the gallery label a need the same way, every card",
  catalogue.every((c) => plan.needKind(c) === a.needKind(c)) && JSON.stringify(plan.KIND_WORDS) === JSON.stringify(a.KIND_WORDS) &&
  JSON.stringify(Object.values(a.KIND_WORDS)) === JSON.stringify(["Built as an app", "Set in Desk", "Cannot be built today"]));
check("J1-02: the shortlist's button and the line beside it", plan.START === "Start an app from these needs" &&
  plan.START_HINT === "Opens New app on My apps with these samples ticked. Needs set in Desk are listed, not added." &&
  plan.startHref([{ id: "a-b" }, { id: "c" }]) === "apps.html?needs=a-b,c");
check("J1-09 on the shortlist: the line, as the row", plan.cannotLine(nope) === "Cannot be built today: " + nope.asks + ". " + plan.instead(nope));

const built = catalogue.find((c) => a.needKind(c) === "app" && a.needSamples(c).some((n) => by[n] && !by[n].config_pack));
const fn = a.fromNeeds(index, catalogue, [built.id, desk.id, nope.id, "no-such-need"]);
check("J1-02: the shortlist's needs tick their samples, list the Desk one, keep the one that cannot be built apart",
  fn.ticks.length > 0 && fn.desk[0].id === desk.id && fn.cannot[0].id === nope.id && fn.built[0].id === built.id);
check("J1-02, J1-14: what the address brought", JSON.stringify(a.readStart("?needs=a-b,cc")) === JSON.stringify({ needs: ["a-b", "cc"], sample: "" }) &&
  a.readStart("?sample=s23_till_guard").sample === "s23_till_guard" && a.readStart("?sample=../x") === null && a.readStart("") === null);
check("J2-05: the bar's words", a.barText([by.s23_till_guard, by.s22_customer_loyalty]) ===
  "2 samples ticked: S23 Checkout limits, S22 Cash-back loyalty." && a.barText([]) === "Tick one or several samples.");
check("J2-06: the name and its line", G.name === "Name your app" && G.appName === "App name" && G.make === "Make the app" &&
  a.recordsStart("ACME MEMBER TILL") === "In Desk its records start with ACME MEMBER TILL." && G.change === "Change" &&
  G.yourNameHint === "Your first word, then one or two words of your own. Installed names never change, so choose with care.");
// J1 DEVSTART: Start blank, the first tile of New app; the same Name, Made and Try a sample's app gets
check("Start blank: its words", G.blank === "Start blank" && G.blankTitle === "My app" && !INSIDE_WORDS.test(G.blankHint) &&
  G.blankHint === "No sample matches the need? Start with an empty app: its page links what you can add, each kind with an example and its recipe. You can add a sample to it later." && !/README/.test(G.blankHint));
check("a blank app's What it covers says so, never an empty list, and says what to do on the page (J6h F21)",
  G.blankCovers === "A blank app: nothing in it yet. Set it up in Desk on your sandbox, then press Capture from a site, or add to it by hand: " &&
  G.canAdd === "what you can add" && G.canAddUrl === "/recipes/manifest-steps.html" && !/README/.test(G.blankCovers) &&
  src.includes('(a.samples || []).length ? p("Built in this app: "') && src.includes(': el("p", {}, G.blankCovers, el("a", { href: G.canAddUrl, text: G.canAdd }), "."));'));
check("Made shows no next button until the app's row is read (never Next: its settings, then Try)",
  /var loaded = data\.app && data\.app\.app === data\.appId;[^\n]*\n\s*if \(!loaded\) \{ box\.appendChild\(p\("Reading the app…"\)\); return box; \}/.test(src));
check("Start blank: Making says a blank app", a.making("My app", 0) === "Making My app, a blank app…");
check("Start blank is the first tile of New app, before the search and every sample card",
  /if \(g\.mode === "new"\) \{ wrap\.appendChild\(blankTile\(\)\); wrap\.appendChild\(siteTile\(\)\); \}[^\n]*\n\s*if \(!site\.index\)/.test(src) &&
  src.indexOf("wrap.appendChild(blankTile())") < src.indexOf("wrap.appendChild(sf)") &&
  src.indexOf("wrap.appendChild(blankTile())") < src.indexOf("wrap.appendChild(sampleCard("));
check("Start blank goes to Name your app with no sample ticked, and Make sends the empty list the hosting makes blank from",
  /function startBlank\(\) \{ g\.ticks = \[\]; g\.blank = true;[^}]*screen = "name";/.test(src) &&
  src.includes("var fallback = g.blank ? G.blankTitle :") && src.includes("var body = { samples: g.ticks, title: title,"));
check("J2-07: Making, and the next step", a.making("ACME MEMBER TILL", 2) === "Making ACME MEMBER TILL from 2 samples…" && G.nextSettings === "Next: its settings");
check("J2-09: the settings' words", G.settingsLede === "Your app's own values, the same for every site. A customer's own account (their wallet) goes in the app's settings in their Desk." &&
  G.addresses === "Outside addresses" && G.secrets === "Secrets your own service needs" &&
  a.settingNote({ required: true, together: ["X"] }) === "Required: Try and publishing wait until it is set. Set both, or neither" &&
  a.settingNote({ required: false, together: [] }) === "Optional: the feature behind it stays off until you set it" &&
  a.isAddress({ name: "HKD_WALLET_URL" }) && !a.isAddress({ name: "HKD_WALLET_SECRET", purpose: "the key your wallet provider gave you" }));
check("J2-10: the app's four buttons and Not yet on any site", a.tryLabel("demo-1.sandbox.ivend.co") === "Try on demo-1.sandbox.ivend.co" &&
  a.tryLabel(null) === "Add a site" && G.publish === "Publish" &&
  G.download === "Download the app folder" && G.addSample === "Add a sample" && G.notOnSite === "Not yet on any site");
check("J3-06: Upload's words", G.upload === "Upload a new version" && G.uploadHint === "Choose the app folder's zip. We check it before we keep it.");
check("J11-02: a version names what, who and how", a.versionLine({ version: "1.1.0", what: "S11 added", by: "Priya", how: "page", sites: [] }) ===
  "1.1.0 (draft) · S11 added · Priya · on the page" &&
  a.versionLine({ version: "1.0.1", what: "upload", by: "dev", how: "ivn", sites: [] }) === "1.0.1 (draft) · upload · dev · ivn push");
check("every draft says it is on no site yet", /no site yet/.test(a.whereWent({ sites: [] })));
check("J6-08: Take it and Not now", G.take === "Take it" && G.notNow === "Not now");
const cv = a.covers({ app: "acme_x", needs: { built: [built.id], desk: [desk.id], cannot: [nope.id], asked: [nope.id] } }, catalogue);
check("J6-12: What it covers, from the needs the app was started from", cv.built[0].id === built.id && cv.desk[0].id === desk.id &&
  a.coversText({ app: "acme_x" }, cv, "2026-11-01").includes("Cannot be built today: " + nope.asks + " (asked 2026-11-01)"));
check("the samples index names each sample by its own title, and each recipe", by.s23_till_guard.short === "Checkout limits" &&
  index.samples.filter((s) => s.recipe).every((s) => s.recipe_title && !/the recipe$/.test(s.recipe_title)));

// the review's folds: the shortlist search runs; the gallery's search keeps its id; a buildable need with no sample shows
const planSrc = readFileSync(path.join(out, "assets/plan.js"), "utf8");
check("the shortlist's search appends its own label element, never the label() function",
  /lab\.htmlFor = box\.id;[\s\S]{0,120}li\.appendChild\(lab\);/.test(planSrc) && !/li\.appendChild\(label\)/.test(planSrc));
check("the gallery's search box has one id, so it keeps its focus", src.includes('q.id = "g-q"') && src.includes('getElementById("g-q")'));
const nos = catalogue.filter((c) => a.needKind(c) === "app" && !a.needSamples(c).some((n) => by[n] && !by[n].config_pack));
check("a need built as an app with no sample is found by its own words, never 'no match'",
  nos.length > 0 && nos.every((c) => { const r = a.search(index, catalogue, c.asks); return !r.none && r.nosample.some((x) => x.id === c.id); }),
  nos.filter((c) => a.search(index, catalogue, c.asks).none).map((c) => c.id).join(", "));
const INSIDE = /event feed|\bcontainer\b|byte for byte|extension point|internal coupon|signature accepted|CHECK GREEN|\bmanifest\b/i;
check("no inside word in a card's When to use it, or in a need's what to do instead",
  index.samples.every((s) => !INSIDE.test(s.when_to_use || "")) && catalogue.filter((c) => a.needKind(c) === "cannot").every((c) => !INSIDE.test(a.instead(c))));
check("the samples' short titles start with a capital", index.samples.every((s) => /^[A-Z0-9"]/.test(s.short)));
check("By recipe: every recipe a sample's needs cite", index.samples.every((s) => Array.isArray(s.recipes) && (!s.recipe || s.recipes[0].path === s.recipe)));
check("EASY1NOTES: purposes, the folded command code, a way back", W.peopleWhy && W.tokensWhy && W.handOverWhy && W.commandQ === "Signing in a command?" &&
  !src.includes('{ open: data.deviceCode ? "" : null }'));

// the walk's folds (2026-11-01)
check("a plain button carries the site's plain style", src.includes('"site-btn site-btn-ghost"') && !src.includes('"site-btn ghost"'));
// EASY3a part 3: Try (J4-01, J4-02, J4-05, §3b; SITEPICK); the doors' own words are the hosting's tests
const T = a.T;
check("J4-01: no key is pasted: nothing has a key, secret or Check box, and nothing calls a connect door",
  T.keyHint === undefined && T.key === undefined && T.check === undefined && !src.includes("/sandbox/connect"));
const parts = a.noSandboxParts("Add a site: any iVendNext site's address. No site yet? Request one.");
check("J4-01: with no site, Request one is the link", parts.join("") === "Add a site: any iVendNext site's address. No site yet? Request one." &&
  parts[1] === "Request one");
check("SITEPICK: the button names the site before the press, and Change opens one list: where it is, the company's other sites, another",
  T.change === "Change" && T.here === "Where this app is now" && T.others === "Your company's other sites" &&
  T.another === "Another site…" && T.removeList === "Remove from my list" && src.includes("function vPick(app)") &&
  src.includes('call("POST", "/sites", {})') && src.includes('call("POST", "/sites/remove", { site: site, mine: true })'));
check("SITEPICK: the list is shown in one place: the home page's sandbox panel is gone", !src.includes("vSandbox") &&
  !src.includes('"/sandbox"') && T.yourSandbox === undefined);
check("SITEPICK: the finished screen says where it went, with Open Desk and Open the till, the app's address, and a shelf key to copy",
  T.openDesk === "Open Desk" && T.openTill === "Open the till" && T.appAddress === "Your app's address: " &&
  src.includes("card(s.installed_on") && src.includes("copyRow(s.shelf_key)") && src.includes("if (s.press) box.appendChild(res);"));
check("SITEPICK: Publish sends to the sites typed, and + Add another site stays: a company's own site gets each version by Try",
  a.U.ownSites === undefined && !src.includes("form.ticks") && a.U.addSite === "+ Add another site" &&
  a.U.onSandboxOnly === "Tried, not yet published");
check("SITEPICK: a typed site the doors refused goes back to the list, never Try again with the same address",
  src.includes("data.trySite && !listed ? button(T.change") && src.includes('call("POST", "/sites/remove", { site: site, mine: true }).then(function (r) { data.sites = r; data.where = null;'));
check("J4-02: the sections as the hosting drew them, in order, each with its lines", a.SECTIONS.join("|") ===
  "New in Desk|Who can use it|Changes to what you already have|Print layouts|Connects outside your site" &&
  a.consentSections({ sections: [{ title: "Who can use it", lines: [] }, { title: "New in Desk", lines: ["x"] }, { title: "Other", lines: ["y"] }] })
    .map((x) => x.title).join() === "New in Desk,Other" &&
  T.changes === "What installing it changes" && T.wording === "Show the exact wording");
check("J4-02: Try is one press: the install starts with the site's own fingerprint, no tick, no plan, no checkout",
  T.installTry === undefined && !src.includes("tick_first") && !src.includes('name: "try-plan"') &&
  /call\("POST", "\/try\/install", \{ app: app, sha: c\.sha, site: c\.site \}\)/.test(src));
check("J4-05: Test again; a try is asked again until done or stopped", T.testAgain === "Test again" &&
  a.tryRunning({ step: "build" }) && !a.tryRunning({ step: "done" }) && !a.tryRunning({ step: "stopped" }) && !a.tryRunning({}));
check("J4-05, W227: every Try press tries again (a finished try's Installed may be old); a running try is followed, not restarted",
  src.includes("if (tryRunning(s)) { data.trySite = s.site || data.trySite; render(); pollTry(); return; }") &&
  /pollTry\(\); return; \}\n(?:\s*\/\/[^\n]*\n)*\s*return startTry\(app\);/.test(src) && !src.includes("offerAgain"));
check("J5-15: the plan's lines as the row writes them, nothing added", !src.includes("perMonth") && T.plan === "Per month");
check("J2-10: the four buttons are on: Try on ⟨site⟩ and Publish open their screens", src.includes("var tryB = button(data.sites ? tryLabel(def) : G.tryIt, function () { if (def) openTry(a.app, def);") &&
  src.includes("tryB.disabled = !data.sites;") &&
  src.includes("button(G.publish, function () { openPublish(a.app); }") && !src.includes("pubB.disabled = true"));

check("M14: a refused new try leaves no last try's lines under the refusal (walk 2026-11-02)", src.includes("function (e) { data.tryS = null; throw e; }"));

// EASY3a part 4: Publish and keep it going (the page's own words; a door's words are shown as given, §0b rule 8)
const U = a.U;
check("J5-01, J5-19: the customer's sites and the own-site line", U.toCustomer === "To a customer" && U.toEveryone === "To everyone" &&
  U.sitesLabel === "The customer's site addresses" && U.addSite === "+ Add another site");
check("J7-01: the card's fields", U.title === "Title" && U.oneLine === "One line" && U.whatItDoes === "What it does" &&
  U.industries === "Industries" && U.price === "Price" && U.free === "Free" && U.withKey === "With a key: retailers ask you" &&
  U.setUp === "How to set it up" && U.guide === "Guide link" && U.send === "Send for listing" &&
  U.guideHint === "Any https page: your repository's README is enough.");
check("J7-01: an industry id in the gallery's words", a.industryWords("hardware-and-diy") === "Hardware and DIY" &&
  a.industryWords("grocery") === "Grocery" && a.industryWords("thrift-and-resale") === "Thrift and resale");
check("J12-01: after Go back the republish is followed on Publish, with each administrator's message (review MAJOR 3)",
  src.includes("data.backMessages = r.messages; openPublish(data.appId);"));
check("J6-01, J13-01, J10-01, J6-06, J12-01, J13-03, J7-07: the labels", U.whereRuns === "Where it runs" &&
  U.removeSite === "Remove this site" && U.serviceRuns === "Where the service runs" && U.itsAddress === "Its https address" &&
  U.logs === "Logs" && U.search === "Search" && U.downloadLogs === "Download" && U.goBack === "Go back to this version" &&
  U.goBackBtn === "Go back" && U.cancel === "Cancel at month end" && U.makeKey === "Make a key");
const vs = [{ version: "1.0.0", sites: ["a"] }, { version: "1.0.1", sites: ["a"] }, { version: "1.1.0", sites: [] }];
check("J12-01: Go back shows only on a version that reached a site and is not the newest such",
  a.canGoBack(vs, vs[0]) && !a.canGoBack(vs, vs[1]) && !a.canGoBack(vs, vs[2]) && !a.canGoBack([vs[0]], vs[0]));
check("J6-06: the log downloads as the lines shown, one per line", a.logFile("x", ["b", "a"]) === "b\na\n" && a.logFile("x", []) === "");
check("J11-02: a version made with the command reads ivn", a.versionLine({ version: "1.1.0", what: "S11 added", by: "ci", how: "ivn_cmd", sites: [] })
  === "1.1.0 (draft) · S11 added · ci · ivn");
check("J4-01: no Desk key picture: nobody makes a key for their sandbox", !existsSync(path.join(out, "assets/desk_api_access.jpg")) &&
  !src.includes("desk_api_access"));
check("J7-01: Pictures, up to four, by the App library's picture rules", U.pictures === "Pictures" &&
  a.pictureType({ type: "image/png", size: 1000 }) === "png" && a.pictureType({ type: "image/webp", size: 300 * 1024 }) === "webp" &&
  a.pictureType({ type: "image/png", size: 300 * 1024 + 1 }) === null && a.pictureType({ type: "image/svg+xml", size: 10 }) === null &&
  src.includes("4 - cd.pictures.length") && src.includes('"/publish/picture"') &&
  U.picturesOnly.replace("{n}", "2") === "Only the first 2 were added: a card has up to four." &&
  U.pictureBad.startsWith("Not added: {name} is not"));
const cb = a.cardBody({ title: "T", summary: "S", what: ["a", " "], industries: ["grocery"], price: "free", setup: ["x"], guide: "g",
                        pictures: [{ sha256: "c", type: "webp", w: 2400, h: 1350, name: "shot.png" }] });
check("J7-01: Send for listing carries the card's fields and each picture as the library knows it",
  JSON.stringify(cb.pictures) === JSON.stringify([{ sha256: "c", type: "webp", w: 2400, h: 1350 }]) && cb.what.length === 1 &&
  cb.guide === "g" && cb.price === "free");
const big = new Uint8Array(20000).map((_, i) => (i * 7) & 255);
check("J7-01: a picture's bytes reach the hosting as standard base64", a.b64(big) === Buffer.from(big).toString("base64"));
check("J7-05: a listed app's Publish opens on To everyone; an open form keeps its tab; any other app on To a customer",
  a.pubOpensOn(null, "customer", { listed: true }) === "everyone" && a.pubOpensOn({}, "customer", { listed: true }) === "customer" &&
  a.pubOpensOn(null, "everyone", { listed: false }) === "customer");
check("K176: a plan goes only where one was asked: a form kept from an earlier look never overrides the plan in force",
  a.pubPlan(false, { plan: "starter" }, { plan: "standard" }) === "standard" && a.pubPlan(true, { plan: "starter" }, {}) === "starter" &&
  a.pubPlan(false, { plan: "starter" }, {}) === undefined);
check("K176: the Pay button says the door's amount, and today's words without one",
  a.payLabel({ pay: "Pay $49 a month with your card" }) === "Pay $49 a month with your card" && a.payLabel({}) === a.payWords());
check("EASY1NOTES: our own teams' checkout says no charge", a.payWords(true) === "Confirm in Stripe: no charge" &&
  a.payWords(false) === "Pay with your card");
check("the draft line goes once Publish is opened", /function openPublish\(app\) \{[\s\S]{0,200}data\.added = null;/.test(src));
check("J6-06: each log line wraps, never cut", src.includes('"class": "log-lines"'));
check("J5-16: where it runs is read afresh each time the app's page opens", /function openApp\(app\) \{\s*data\.where = null; data\.whereAsked = null;/.test(src));
check("J5-15 (K173): Where it runs offers the plans and changes the plan from the next month",
  src.includes('call("POST", "/plan", { app: app, plan: pick })') && src.includes("w.plan_line"));
check("J4-01: no key box anywhere", !src.includes("check.disabled"));
check("J8-13: a try that stops offers Try again under its words, one press", src.includes(
  "button(T.tryAgain, function (ev) { ev.target.disabled = true; data.tryS = null; startTry(data.appId); })"));
// ── EASYLOOK: what two people who had not read the spec stalled on ──
check("MAKEEASY: the title starts as the ticked samples' titles, shortened only past 60 characters (F9)",
  a.defaultTitle(["Checkout limits"]) === "Checkout limits" &&
  a.defaultTitle(["Bin locations", "Below list price"]) === "Bin locations and Below list price" &&
  a.defaultTitle(["Bin locations", "Below list price", "A third sample with a long title of its own"]) === "Bin locations and 2 more");
check("MAKEEASY: a long title stays inside the field's 60 characters", a.defaultTitle(["x".repeat(40), "y".repeat(50)]) === "x".repeat(40) + " and 1 more" &&
  a.defaultTitle(["x".repeat(90)]).length === 60);
check("MAKEEASY: a refusal stands under the name, and the door answers the name as it is typed (F1, F4, item 7)",
  src.includes('box.appendChild(bad);   // a refusal stands under the field') && src.includes('data.nameBad = e.message') &&
  src.includes('{ title: name.value.trim() || fallback, samples: g.ticks }') && !src.includes("defaultName"));
check("MAKEEASY: browsing, the cards with ticks come before the lists with none", src.indexOf("found.samples.forEach(function (s) { wrap.appendChild(sampleCard(s, forNeeds[s.name])); });") < src.indexOf("if (!g.q.trim() && !fn) apart();"));
check("MAKEEASY: a second press never makes a second app", src.includes("make.disabled = !!(data.made && data.made.making)"));
check("MAKEEASY: a name past three words gets no records-start line beside its refusal", src.includes('start.textContent = past ? "" : recordsStart(prefix)'));
check("MAKEEASY: an expert's name past three words is said as it is typed (F2)", G.threeWords ===
  "A name is one to three words of letters and digits, each starting with a letter: ACME BINS.");
const byHand = index.samples.filter((s) => s.by_hand).map((s) => s.name.split("_")[0]).sort();
check("MAKEEASY: the eight with no manifest are not offered with a tick (F6)",
  byHand.join() === ["s10", "s12", "s13", "s29", "s30", "s6", "s7", "s9"].sort().join() && index.samples.filter((s) => s.config_pack).length === 2);
const handFound = a.search(index, catalogue, "");
check("MAKEEASY: they stand apart from the cards, with the packs apart again", handFound.hand.length === 8 &&
  handFound.samples.every((s) => a.tickable(s)) && handFound.packs.every((s) => s.config_pack) &&
  handFound.samples.length + handFound.hand.length + handFound.packs.length === index.samples.length);
check("MAKEEASY: searching for one finds it in the same list", a.search(index, catalogue, "S6").hand.length === 1 && a.search(index, catalogue, "S6").samples.length === 0);
check("MAKEEASY: a need never ticks one", a.fromNeeds(index, catalogue, catalogue.map((c) => c.id)).ticks.every((n) => a.tickable(by[n])));
const cvApp = { samples: ["s23_till_guard", "s51_refund_rules"], needs: { built: ["cap", "feed"], desk: [], cannot: [], asked: [] } };
const cvCat = [{ id: "cap", asks: "No more than 50", sample: "samples/s23_till_guard" }, { id: "feed", asks: "Hears about every sale" }];
const cvL = a.covers(cvApp, cvCat);
check("EASYLOOK: What it covers never says Built for a need with no sample in the app (08)",
  cvL.built.map((c) => c.id).join() === "cap" && cvL.tobuild.map((c) => c.id).join() === "feed" &&
  a.coversText({ app: "x_y" }, cvL, "2026-11-02").includes("From its recipe, not a sample: Hears about every sale") &&
  !a.coversText({ app: "x_y" }, cvL, "2026-11-02").includes("Built in this app: Hears"));
check("EASYLOOK: a sample added later is named in What it covers, and in the customer's copy (33)", a.coversText({ app: "x_y" }, cvL, "2026-11-02").includes("Also in this app: s51_refund_rules") && cvL.extra.join() === "s51_refund_rules");
const vs3 = [{ version: "1.0.0", sites: ["a"] }, { version: "1.0.1", sites: [] }, { version: "1.1.0", sites: ["a"] }, { version: "1.2.0", sites: [] }];
check("EASYLOOK: a draft a later version replaced leaves the list; the newest draft stays (33)",
  a.versionsShown(vs3).map((v) => v.version).join() === "1.0.0,1.1.0,1.2.0" &&
  a.versionsShown([{ version: "1.0.0", sites: [] }, { version: "1.0.1", sites: [] }]).length === 2);
check("EASYLOOK: a version's line does not say upload twice (27)", a.versionLine({ version: "1.0.1", what: "upload", by: "sam", how: "upload", sites: [] }) === "1.0.1 (draft) · upload · sam");
check("EASYLOOK: the wait says how long, and to keep the page open: the steps run while it asks", /about 4 minutes/.test(a.T.wait) && /Keep this page open/.test(a.T.wait) && /about 3 minutes/.test(a.U.wait) && a.U.publishing === "Publishing…");
check("EASYLOOK: Add a sample's bar asks for one (29)", a.barText([], "add") === "Tick the sample to add." && a.barText([], "new") === "Tick one or several samples.");
check("EASYLOOK: the settings' footnote no longer says you never type secrets under the secrets' boxes (065)", !G.settingsLede.includes("you never type"));
check("EASYLOOK: Hand over says which word it wants (073)", a.WORDS.toWhich.startsWith("Their company's first word"));
check("EASYLOOK: a refusal keeps the company form's tick and the suggested word (11, 133); Try has no tick or plan to keep",
  !src.includes("data.tryAgree") && !src.includes("data.tryPlan") && src.includes("data.coTick") && /suggestWord\(data\.coName\)/.test(src));
check("EASYLOOK: pressing clears the last refusal and says it started (12)", src.includes("data.tryPress = true") && src.includes("data.pubPress = true"));
check("EASYLOOK: a publish that stops keeps the form and its addresses (20, 085)", src.includes("if (r.stop) { openPublish(data.appId); return; }"));
check("an app made with nothing to fill goes straight to Try: no Next press between Made and Try (walk 11-03)",
  src.includes("box.appendChild(none ? button(data.sites ? tryLabel(def) : G.tryIt, function () { data.made = null; if (def) openTry(data.appId, def);"));
check("SITEPICK walk: the list says Your company's sites when the app is on none yet, a typed address survives a redraw, and a site the company added can come off the list from either group",
  a.T.ours === "Your company's sites" && src.includes("here.length ? T.others : T.ours") && src.includes("inp.value = data.typed || \"\";") &&
  src.includes("data.typed = inp.value;") && src.includes('" " + (x.state || x.version || "") + " ", added(x.site)'));
check("EASYLOOK: a finished try leads on to Publish (14)", /if \(s\.done\) \{[\s\S]{0,2800}button\(G\.publish, function \(\) \{ openPublish\(data\.appId\); \}\)/.test(src));
check("EASYLOOK: home puts the apps before the sandbox and the command (134)", src.includes("var out = el(\"div\", {}, box, list, tail)"));
check("EASYLOOK: Settings is offered only when the app has some (07)", src.includes("(a.settings || []).length ? button(\"Settings\""));
check("EASYLOOK: a failed press never leaves Starting on the page", /data\.tryPress = false; fail\(e\)/.test(src) && /data\.pubPress = false; fail\(e\)/.test(src));
check("EASYLOOK: one app's publish form never shows on another's", src.includes("(data.pubForm || {}).app !== app"));
check("EASYLOOK: Cancel stays reachable: a paid try that stopped still has a way to stop paying", src.includes("more.appendChild(vCancel(a.app));"));
check("EASYLOOK: a shortlist's gallery does not say every sample is below (A02)", G.ledeNeeds.startsWith("These samples") && src.includes("g.fromNeeds && !g.every ? G.ledeNeeds"));
check("EASYLOOK: a sandbox with nothing on it is not listed where the app runs (A05)", src.includes("s.customer || s.state || s.version"));
check("EASYLOOK: Upload is one button, its file box hidden (08)", src.includes('hidden: ""') && src.includes("file.click()"));
check("MYSITES: My sites says how Try installs on each site, a stale key in the hosting's words", a.siteHow({ route: "ours" }) === a.S.how.ours &&
  a.siteHow({ route: "own" }) === a.S.how.own && a.siteHow({ route: "shelf" }) === a.S.how.shelf && a.siteHow({ route: "own", live: true }) === a.S.how.live &&
  a.siteHow({ route: "shelf", stale: "The key for x no longer signs in: add it again." }).startsWith("The key for x"));
check("MYSITES: Try's list leaves out a customer's live site", a.trySites({ company: [{ site: "a" }, { site: "b", live: true }] }).map((x) => x.site).join() === "a");
check("MYSITES: ticking a live site on Publish fills the first empty box, unticking takes it out",
  a.tickLive([""], "shop.acme.example", true).join() === "shop.acme.example" && a.tickLive(["x.example", "shop.acme.example"], "shop.acme.example", false).join() === "x.example" &&
  a.tickLive(["shop.acme.example"], "shop.acme.example", false).join() === "");
check("MYSITES: the key's line says where it is made (the Settings tab), never on Administrator, and that both may be left empty",
  /User record, its Settings tab, API Access, Generate Keys/.test(a.S.keyHint) && /not on Administrator/.test(a.S.keyHint) && /its Settings tab/.test(a.S.keyHint) && !/Optional/.test(a.S.keyHint) &&
  /Leave both empty/.test(a.S.keyHint));   // J6f F9: never reads as if the secret were optional
check("J6f F3, J6 F19: a site where the company holds the key gets no hand-off message, installed yet or not; others keep theirs, and the shelf line shows only while one waits",
  (() => {
    const shelf = "Published means waiting on the customer's shelf: it is installed only when their administrator installs it.";
    const st = { version: "1.0.1", published: shelf, lines: ["Checked.", shelf],
                 send: [{ site: "k.acme.example", message: "m1" }, { site: "other.example", message: "m2" }],
                 install_now: [{ site: "shop.acme.example", key_address: "k.acme.example", installed: false }] };
    const mixed = a.handOff(st, {}).map((m) => m.site).join() === "other.example" && a.pubLines(st, {}).length === 2;
    st.send = [st.send[0]];
    const keyedOnly = a.handOff(st, {}).length === 0 && a.pubLines(st, {}).join() === "Checked.";
    return mixed && keyedOnly && src.indexOf("(s.install_now || []).forEach(function (x) { box.appendChild(vInstallNow(") <
      src.indexOf("(handOff(s, data.inst || {}) || []).forEach(");
  })());
check("J6f F5: the header's My apps (apps.html while the address reads /apps) goes home without a reload; # links and other pages do not",
  a.toThisPage("apps.html", "https://developer.ivendnext.com/apps") && a.toThisPage("/apps.html", "https://developer.ivendnext.com/apps.html") &&
  !a.toThisPage("#", "https://developer.ivendnext.com/apps") && !a.toThisPage("first_app.html", "https://developer.ivendnext.com/apps") &&
  !a.toThisPage("apps.html#x", "https://developer.ivendnext.com/apps") && !a.toThisPage("https://www.ivendnext.com/apps", "https://developer.ivendnext.com/apps") &&
  src.includes("ev.defaultPrevented") && src.includes('button(G.backToApps, function () { data.made = null; go("home"); }, true)'));
check("J6f F6: Making… is not drawn on Made", !/function vMade\(\) \{[\s\S]{0,200}data\.made\.making/.test(src));
check("J6f F7: a blank app that carries entries says what it carries",
  a.blankCarries(["custom_fields", "workflows"]) === "Started blank. It carries: custom fields, workflows." &&
  src.includes(": (a.kinds || []).length ? p(blankCarries(a.kinds)) : el(\"p\", {}, G.blankCovers"));
check("J6f F8: Try on names the site by its label", src.includes('G.tryOn.replace("{site}", siteName(site))') &&
  src.includes("return hit && hit.label ? hit.label : site;"));
check("MYSITES: the page's doors, a secret box that does not echo, one press for a sandbox, and logins kept on this screen only",
  ["/sites/add", "/sites/label", "/sites/default", "/sandbox/get", "/sandbox/logins", "/publish/install"].every((d) => src.includes('"' + d + '"')) &&
  src.includes('el("input", { type: "password", autocomplete: "off", "aria-label": S.secret })') && src.includes("ev.target.disabled = true;   // one press, one sandbox") &&
  src.includes("data.shownLogins = null; data.addForm = null; go(\"home\")"));
check("MYSITES: home opens My sites, and Try's Change list opens it too", src.includes('button(S.open, function () { go("sites"); }, true)') &&
  src.includes('button(S.open, function () { data.pick = null; go("sites"); }, true)'));
check("MYSITES: Install now shows the site's own words before the press", src.includes("consentSections(inst).forEach") && src.includes("ask({ sha: inst.sha })"));
check("MYSITES: Install now's state is per site and version: words read first, one press, then installing, then done",
  a.instKey("s", "1.0.1") !== a.instKey("s", "1.0.0") && a.installState(undefined, false) === "read" &&
  a.installState({ reading: true }) === "wait" && a.installState({ sha: "a", sections: [] }) === "ask" &&
  a.installState({ step: "installing" }) === "wait" && a.installState({ done: true }) === "done" && a.installState({}, true) === "done");
check("MYSITES: a refused Install now brings its button back, and a refused Add keeps what was typed",
  src.includes("if (body.sha) delete data.inst[k]; else data.inst[k] = { refused: true };") && src.includes("data.addForm = data.addForm ||"));
check("J6j: Install now draws an update's list and the exact wording as Try does, by one shared function",
  (src.match(/updateList\(/g) || []).length === 3 && src.includes("updateList(box, inst, function (t)") &&
  src.includes("updateList(what, c, function (t)") && src.includes("box.appendChild(head(T.updates))") &&
  src.includes('if (c.wording) box.appendChild(el("details", {}, el("summary", { text: T.wording })'));
check("J6l: Remove this app sits under More for anyone of the company, reads what goes, removes with one press, then goes home; a refusal shows its words in place",
  a.U.removeApp === "Remove this app" && src.includes("more.appendChild(vRemoveApp(a.app));") &&
  !/if \(who\.role === "owner"\) more\.appendChild\(vRemoveApp/.test(src) &&
  src.includes('call("POST", "/app/remove", { app: app })') && src.includes('call("POST", "/app/remove", { app: app, go: true })') &&
  src.includes('data.removeApp = null; data.app = null; data.appId = null; data.cancel = null; data.pick = null;') &&
  src.includes('go("home"); say(r.words); render();') && src.includes("if (!d.open) { data.removeApp = null; return; }") &&
  src.includes("data.where = null; data.whereAsked = null; data.removeApp = null;") &&
  (src.match(/data\.removeApp = \{ app: app, words: e\.message \}/g) || []).length === 2);
{   // J6j, drawn: a stand-in document, so the check reads what the screen gets, not the source's text (review)
  const node = (tag) => ({ tag, kids: [], attrs: {}, textContent: "", setAttribute(k, v) { this.attrs[k] = v; },
                           appendChild(c) { this.kids.push(c); return c; } });
  const text = (n) => (n.textContent || "") + n.kids.map(text).join("");
  const had = globalThis.document;
  globalThis.document = { createElement: node, createTextNode: (t) => ({ tag: "#text", kids: [], textContent: t }) };
  const box = node("div");
  a.updateList(box, { changes: ["New list Bins", "Changed print format Receipt"], wording: "The exact wording." },
               (t) => { const h = node("h4"); h.textContent = t; return h; });
  const empty = node("div");
  a.updateList(empty, { changes: [], wording: "" }, () => node("h4"));
  globalThis.document = had;
  check("J6j: the update's list is drawn under its heading, then the exact wording folded; nothing for an update with none",
    box.kids.map((k) => k.tag).join() === "h4,ul,details" && text(box.kids[0]) === a.T.updates &&
    box.kids[1].kids.map(text).join("|") === "New list Bins|Changed print format Receipt" &&
    text(box.kids[2]) === a.T.wording + "The exact wording." && empty.kids.length === 0);
}
check("W227 F-OP-22: a refused read of the words waits for a press of Install now, never asks again by itself",
  a.installState({ refused: true }) === "again" && a.installState({ refused: true }, true) === "done" &&
  src.includes('state === "again"') && src.includes("button(S.installNow, function () { delete data.inst[k]; render(); })"));
check("SANDBOXPOLICY: Get a sandbox for one of our developers with none; Ask for another sandbox opens the request form with the hosting's words for a company the partner portal did not make; a newcomer is offered the form",
  src.includes('if (sites.sandbox === "get") out.appendChild(el("p", {}, button(S.getSandbox, get)));') &&
  src.includes('} else if (sites.sandbox === "ask") {') && src.includes('el("a", { href: FORM, target: "_blank", rel: "noopener", "class": "site-btn", text: S.askSandbox })') &&
  src.includes('var FORM = "https://www.ivendnext.com/developers/sandbox/";') && src.includes("var offer = sandboxOffer(sites, function (ev) {") && src.includes('if (sites.sandbox === "get") box.appendChild(offer);') &&
  src.indexOf('if (sites.sandbox === "get") box.appendChild(offer);') < src.indexOf("(sites.company || []).forEach(function (x) {", src.indexOf("var offer")) &&
  a.S.askSandbox === "Ask for another sandbox" && src.includes('sites.sandbox === "request" && (sites.company || []).length && !sites.words') &&
  !src.includes("sites.get_sandbox"));
check("J3: New app's tiles are Start blank, then From a site",
  src.indexOf("wrap.appendChild(blankTile())") < src.indexOf("wrap.appendChild(siteTile())"));
check("J3b: From a site reads the site before the app is named, Next only with something ticked, then Make the app captures what stayed ticked",
  src.includes('g.fromSite = { off: {} }; screen = "fromsite";') && src.includes("fromsite: g && g.fromSite && vFromSite,") &&
  src.includes('call("POST", "/capture/list", app ? { app: app, site: c.site } : { site: c.site })') &&
  src.includes("if ((l.items || []).length && !app) box.appendChild(el(\"p\", {}, button(G.next,") &&
  src.includes("if (ticksOff(c).length < l.items.length) { screen = \"name\"; say(\"\"); } else say(G.captureNone, true);\n      render();") &&
  src.includes("if (!data.sites) loadSites();   // the sites Capture can read") && a.G.captureNone.startsWith("Nothing is ticked") &&
  src.includes('say(G.madeEmpty.replace("{why}", e.message), true); render();') &&
  src.includes('call("POST", "/capture/take", { app: r.app, site: from.site, skip: ticksOff(from) })') &&
  src.indexOf('call("POST", "/new", body)') < src.indexOf("site: from.site, skip: ticksOff(from)") &&
  !src.includes("data.capture = { app: r.app }") && a.ticksOff({ off: { a: true, b: false } }).join() === "a");
check("J3: Capture from a site reads, lists by record type with every item ticked, and captures what stays ticked",
  ["/capture/list", "/capture/take"].every((d) => src.includes('"' + d + '"')) && src.includes("cb.checked = !c.off[it.id];") &&
  src.includes(".filter(function (x) { return x.press; });") && !src.includes("not_read") &&
  src.includes('call("POST", "/capture/take", { app: app, site: c.site, skip: ticksOff(c) })') &&
  a.captureGroups([{ id: "a", type: "Workflow", name: "w" }, { id: "b", type: "Custom Field", name: "f" }, { id: "c", type: "Workflow", name: "v" }])
    .map((x) => x.type + ":" + x.items.length).join() === "Workflow:2,Custom Field:1");
check("W225-SBX: Ask for another sandbox records a request in one press, with an optional line on what it is for; while it waits the page says the day it was asked",
  src.includes('if (sites.sandbox === "ask" && sites.ask_here) {') && src.includes('call("POST", "/sandbox/ask", why ? { "for": why } : {}).then(done') &&
  src.includes('if (sites.sandbox === "asked") out.appendChild(p(sites.sandbox_words || ""));') &&
  src.includes("ev.target.disabled = true;   // one press, one request") && a.S.askFor === "What it is for (if you like)");
check("SANDBOXPOLICY: each pool sandbox says the date it goes back to the pool, in the hosting's words", src.includes("if (x.back_words) row.appendChild(p(x.back_words));"));
check("MYSITES: Add a site takes a label, so a customer's live site is labelled live as it is added",
  src.includes('label: lab.value.trim() })') && src.includes("add.appendChild(field(S.label, lab, S.labelHint))"));
check("MYSITES walk W1: Remove from my list says the site is off the list, or that one of ours stays without the added key",
  a.removedWords("shop.acme.example", { company: [] }) === "shop.acme.example is off your list, with the key you added for it." &&
  a.removedWords("demo-2.x", { company: [{ site: "demo-2.x" }] }).startsWith("demo-2.x stays on your list"));
check("no inline style on the page's elements (the policy has no unsafe-inline)", !/\bstyle:\s*"/.test(src));
check("P-04: /hosting forwards to My apps", readFileSync(path.join(out, "hosting.html"), "utf8").includes("url=apps.html") &&
  !existsSync(path.join(out, "assets/hosting.js")));
// W227 (the market walks, 11-14): the developer portal's findings
check("W227 F-FA-15: a point's line is painted by the site's own verdict; a feed with nothing yet is plain, never red, and keeps Publish",
  a.pointClass("cpn_coupons (a check at Pay): Passed: reached, signature accepted, answered in 0.1 s.") === "hosting-ok" &&
  a.pointClass("X Feed (an event feed): Passed: Events waiting: 0 · Last read: 14 Nov 2026 13:00") === "hosting-ok" &&
  a.pointClass("X Feed (an event feed): Inconclusive: Events waiting: 0 · Last read: never No events yet.") === "" &&
  a.pointClass("X Feed (an event feed): Failed: Events waiting: 3 · Last read: never") === "hosting-bad" &&
  a.pointClass("k (a till key): Not tested yet: the time for one test ran out. Press Test again.") === "hosting-bad" &&
  src.includes('return pointClass(l) !== "hosting-bad"; });'));
const vt = [{ version: "1.0.0", sites: [] }, { version: "1.0.1", sites: [], tried: ["cd-03.x"] }, { version: "1.0.2", sites: [] }];
check("W227 F-FA-16: Versions says where each version was tried, and a new upload is on no site yet",
  a.whereWent(vt[1], vt) === "Tried on cd-03.x" && /no site yet/.test(a.whereWent(vt[2], vt)) &&
  a.versionsShown(vt).map((v) => v.version).join() === "1.0.1,1.0.2" && !src.includes("U.onSandboxOnly : whereWent(v)"));
const vt2 = [{ version: "1.0.1", sites: [], tried: ["cd-03.x", "dev-01.x"] }, { version: "1.0.2", sites: ["shop.example"], tried: ["cd-03.x"] },
  { version: "1.0.3", sites: [], shelved: ["acme-test.example"] }, { version: "1.0.4", sites: [], tried: ["cd-03.x"] }];
check("W227 F-FA-16: a version Try replaced on a site leaves that site; one replaced everywhere, never published, leaves the table",
  a.whereWent(vt2[0], vt2) === "Tried on dev-01.x" && a.whereWent(vt2[1], vt2) === "shop.example" &&
  a.whereWent(vt2[2], vt2) === "On acme-test.example's shelf for its administrator" && a.whereWent(vt2[3], vt2) === "Tried on cd-03.x" &&
  a.versionsShown([{ version: "1.0.1", sites: [], tried: ["s"] }, { version: "1.0.2", sites: [], tried: ["s"] }, { version: "1.0.3", sites: [] }])
    .map((v) => v.version).join() === "1.0.2,1.0.3");
const st = { company: [{ site: "cd-05.x" }, { site: "live.x", live: true }], default: "dev-01.x" };
check("W227 F-FA-17: the app's Try names the site this app was tried on, while it is on Try's list; else the default",
  a.triedOn({ tried_on: "cd-05.x" }, st) === "cd-05.x" && a.triedOn({ tried_on: "gone.x" }, st) === null &&
  a.triedOn({ tried_on: "live.x" }, st) === null && !a.triedOn({}, st) && a.triedOn({ tried_on: "cd-05.x" }, null) === null &&
  src.includes("var def = triedOn(a, data.sites) || (data.sites || {}).default;"));
check("W227 F-FA-16: a version on a site's shelf and then tried there says it once",
  ((v) => a.whereWent(v, [v]))({ version: "1.0.1", sites: [], tried: ["x"], shelved: ["x"] }) === "Tried on x");
check("W227 F-OP-9: Install now's state is per app as well as site and version",
  a.instKey("s", "1.0.2", "app_one") !== a.instKey("s", "1.0.2", "app_two") && src.includes("instKey(x.site, version, data.appId)"));
check("W227 F-HOSP-22: a refusal above the window is scrolled into view", src.includes('said.scrollIntoView({ block: "nearest" })'));
check("W227: Download names its file; Add a site says it is checking; Logs says its times are UTC; a redraw waits for a press",
  a.U.downloaded.includes("{file}") && src.includes("r.file ||") && a.S.checking === "Checking your key on {site}\u2026" && a.U.utc === "Times are UTC." &&
  src.includes("if (pressing) { pending = true; return; }"));
// DEMOPACKS: demo data on a sandbox of ours, by the pack
check("DEMOPACKS: the button is on the sandboxes we hand out, never on a customer's live site or one of our demo boxes, and opens that site's packs",
  src.includes('if (x.ours && !x.live && !x.demo) acts.appendChild(el("span", {}, " ", button(DM.open, function () { openDemo(x.site); }, true)));') &&
  a.DM.open === "Demo data" && a.DM.title === "Demo data on {site}");
check("DEMOPACKS: a pack shows only the buttons the hosting says it may press here now, Load first",
  JSON.stringify(a.demoCan({ can: ["remove", "reset", "refresh"] })) === '["reset","refresh","remove"]' && JSON.stringify(a.demoCan({ can: ["load"] })) === '["load"]' &&
  JSON.stringify(a.demoCan({})) === "[]" && a.DM.load === "Load" && a.DM.reset === "Reset" && a.DM.refresh === "Refresh" && a.DM.remove === "Remove");
check("DEMOPACKS: Multi-category comes first, marked as the one to start with",
  a.demoOrder([{ id: "travel-retail", title: "Travel retail" }, { id: "fashion", title: "Fashion" }, { id: "multi-category", title: "Multi-category retail", "default": true }])
    .map((x) => x.id).join() === "multi-category,fashion,travel-retail" && a.DM.first === "Start with this one" &&
  a.demoMark({ "default": true }) === "Start with this one" && a.demoMark({ loaded: true, "default": true }) === "Loaded" && a.demoMark({}) === "" &&
  src.includes('row.appendChild(el("h3", { text: pk.title + (demoMark(pk) ? " \\u00b7 " + demoMark(pk) : "") }));'));
check("FIRSTDAY: a pack whose last load stopped is headed Partly loaded, never Loaded, and offers no logins until it is finished",
  a.demoMark({ loaded: true, partly: true, "default": true }) === "Partly loaded" && a.DM.partly === "Partly loaded" &&
  !a.demoReady({ loaded: true, partly: true }) && a.demoReady({ loaded: true }) && !a.demoReady({}) &&
  src.includes("if (demoReady(pk) && !busy) acts.appendChild(button(DM.logins,"));
check("FIRSTDAY: a pack still loading is headed Loading, never Loaded (its company is on the site from the first stage), and offers no logins yet",
  a.demoMark({ loaded: true, loading: true, "default": true }) === "Loading" && !a.demoReady({ loaded: true, loading: true }));
check("FIRSTDAY: a job's lines are the stages the hosting names, and the builder's own notes are folded under Details",
  a.DM.details === "Details" && src.includes('var fold = el("details", {}, el("summary", { text: DM.details }));') &&
  src.includes('if (d.detailsOpen) fold.setAttribute("open", "");') &&
  src.includes('job.details.forEach(function (l) { fold.appendChild(el("p", { "class": "hint", text: l })); });'));
check("FIRSTDAY: the label box on My sites says what it is for",
  a.S.labelPlaceholder === 'Label, such as "Demo for Acme"' && src.includes('"aria-label": S.label + ": " + x.site, placeholder: S.labelPlaceholder });'));
check("DEMOPACKS: one job at a time, followed until it ends, then the buttons are read afresh",
  a.demoRunning({ step: "running" }) && !a.demoRunning({ step: "done" }) && !a.demoRunning({ step: "stopped" }) && !a.demoRunning(null) &&
  src.includes("if (busy) b.disabled = true;") && src.includes("if (demoRunning(s)) pollDemo(0); else loadDemo();") &&
  src.includes('if (job.stop) run.appendChild(el("p", { "class": "hosting-bad", text: job.stop }));'));
check("DEMOPACKS: the words say what each press does, that a pack lives in its own company, and that a sale rung there goes with it",
  /your own companies, items, users and apps are never touched\./.test(a.DM.why) && /after you install or remove one/.test(a.DM.hints.refresh) &&
  /start of its demo script/.test(a.DM.hints.reset) && /a sale you rang there included/.test(a.DM.hints.remove) &&
  a.DM.yours === "Your own on this site, never touched by a pack: {names}.");
check("DEMOPACKS: Remove asks first and names the company that goes; no other press asks",
  a.demoAsk({ id: "multi-category", title: "Multi-category retail", company: "Demo Retail" }, "remove") ===
    "Remove Multi-category retail? Its company Demo Retail goes with everything in it, a sale you rang there included. This cannot be undone." &&
  ["load", "reset", "refresh"].every((v) => a.demoAsk({ id: "x", title: "X", company: "X Co" }, v) === "") &&
  src.includes("if (ask && !root.confirm(ask)) return;"));
check("DEMOPACKS: a job that stopped while the developer was away is said on its pack, with the button its words name",
  src.includes('if (pk.words) row.appendChild(el("p", { "class": "hint", text: pk.words }));') &&
  JSON.stringify(a.demoCan({ can: ["load", "remove"], loaded: true })) === '["load","remove"]');
console.log(red ? `${red} FAILED` : "ALL PASS");
process.exit(red ? 1 : 0);
