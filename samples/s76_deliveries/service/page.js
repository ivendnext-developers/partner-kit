/* S76 — the driver's page. It holds no secret: the retailer's Desk opens it with a signed context in the address's
   fragment (#ctx=…), which the page sends once to its own server and takes out of the address bar; the server answers
   with a session of its own, kept for this tab only. A proof is kept on this phone, under the driver who recorded it,
   before it is sent, and taken off only once the server has kept it (or refused it, with the reason shown): with no
   signal at the door the driver carries on with the next stop, and it goes when the signal is back (or with "Send again"). The shape is S66's page. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var OPEN = "Open Today's deliveries again: reload this page, and sign in if it asks.";
  var KEY_T = "dlv:t", KEY_UNSENT = "dlv:unsent";
  var state = { t: null, user: "", stops: [], stop: null, outcome: null, photo: null, signed: false };

  function text(el, words) { el.textContent = words == null ? "" : String(words); return el; }
  function make(tag, cls, words) { var el = document.createElement(tag); if (cls) el.className = cls; if (words != null) text(el, words); el.dir = "auto"; return el; }
  function show(id, on) { $(id).hidden = !on; }
  function note(words) { text($("note"), words || ""); show("note", !!words); if (words) $("note").scrollIntoView({ block: "nearest" }); }

  function post(verb, body) {
    body.t = state.t;
    var stop = new AbortController(), late = setTimeout(function () { stop.abort(); }, 30000);   // a weak signal: give up, keep it, try later
    return fetch("/dlv/api/" + verb, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body), credentials: "omit", cache: "no-store", signal: stop.signal })
      .then(function (r) { return r.json().catch(function () { return { state: "unavailable" }; }); })
      .catch(function () { return { state: "unavailable" }; })
      .then(function (a) { clearTimeout(late); return a; });
  }
  function trouble(a) {
    if (a.state === "late" || a.state === "not_set_up" || a.state === "no_driver") { note(a.why || OPEN); return true; }
    if (a.state === "unavailable" || a.state === "unknown") { note(a.why || "No signal: what you record is kept on this phone and goes when the signal is back."); return true; }
    return false;
  }

  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function day(iso) { var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || ""); return m ? (+m[3]) + " " + MONTHS[+m[2] - 1] + " " + m[1] : (iso || ""); }
  function who(s) { return s.customer_name || s.customer || ""; }
  function taken(outcome) { return outcome === "Delivered" || outcome === "Refused in part"; }   // goods handed over: proof of who took them

  /* ── opening ── */
  function start() {
    var m = /(?:^#|&)ctx=([^&]+)/.exec(location.hash || "");
    if (m) { history.replaceState(null, "", location.pathname); return post("open", { ctx: decodeURIComponent(m[1]) }).then(opened); }
    var kept = sessionStorage.getItem(KEY_T);
    if (kept) { try { return opened(JSON.parse(kept)); } catch (e) { /* fall through */ } }
    note(OPEN);
  }
  function opened(a) {
    if (a.state === "no_user" || a.state === "unknown") { note(OPEN); return; }
    if (trouble(a)) return;
    sessionStorage.setItem(KEY_T, JSON.stringify(a));
    state.t = a.t; state.user = a.user;
    if (window.ivnKit) { ivnKit.applyTheme(a.theme); ivnKit.applyDir(a.lang); }
    text($("sub"), a.driver + " · " + day(a.today));
    unsentBar();
    load().then(sendWaiting);
  }

  /* ── the day's stops: read from the server, drawn from what the page last read when there is no signal ── */
  function load() {
    return post("stops", {}).then(function (a) {
      if (a.state === "ok") { state.stops = a.stops || []; note(""); }
      else if (!state.stops.length) { trouble(a); return; }
      else trouble(a);
      draw();
    });
  }
  function draw() {
    show("stop", false); show("back", false);
    var box = $("stops"); box.textContent = "";
    if (!state.stops.length) box.appendChild(make("p", "dlv-muted", "No delivery run is planned for you today. If you expected one, ask your planner whether it is submitted."));
    var unsent = unsentAll();
    state.stops.forEach(function (s, i) {
      var p = s.proof, waiting = unsent[state.user + "|" + s.stop];
      var b = make("button", "ivn-btn dlv-item" + (p ? (p.outcome === "Delivered" ? " is-done" : " is-back") : "")); b.type = "button";
      b.appendChild(make("span", "dlv-item-title", (i + 1) + ". " + who(s)));
      b.appendChild(make("span", "dlv-item-sub", (s.address || "").split("\n")[0]));
      if (s.hours) b.appendChild(make("span", "dlv-item-sub", "Booked for " + s.hours));
      b.appendChild(make("span", "dlv-item-sub", waiting ? waiting.body.outcome + " · not sent yet" : p ? p.outcome + (p.received_by ? " · " + p.received_by : "") : s.items.map(function (it) { return it.qty + " × " + it.item_name; }).join(", ")));
      b.addEventListener("click", function () { openStop(s); });
      box.appendChild(b);
    });
    show("list", true);
  }

  /* ── one stop ── */
  function openStop(s) {
    state.stop = s; state.outcome = null; clearPad(); note("");
    show("list", false); show("back", true); show("stop", true);
    text($("s-who"), who(s));
    var where = $("s-where"), map = mapOf(s.address); where.textContent = "";
    if (map) { var go = make("a", null, s.address); go.href = map; where.appendChild(go); } else text(where, s.address || "");
    text($("s-hours"), s.hours ? "Booked for " + s.hours : ""); show("s-hours", !!s.hours);
    var call = $("s-call"); call.textContent = "";
    var phone = s.phone || "";
    if (phone) { var a = make("a", "ivn-btn dlv-big", "Call " + phone); a.href = "tel:" + phone.replace(/[^\d+]/g, ""); call.appendChild(a); }
    else if (s.contact) call.appendChild(make("span", "dlv-muted", s.contact));
    var ul = $("s-items"); ul.textContent = "";
    s.items.forEach(function (it) { var li = make("li"); li.appendChild(make("span", null, it.item_name)); li.appendChild(make("span", null, it.qty + (it.uom === "Nos" ? "" : " " + it.uom))); ul.appendChild(li); });
    var pl = $("part-lines"); pl.textContent = "";
    s.items.forEach(function (it) {
      var li = make("li"); li.appendChild(make("span", null, it.item_name + " (" + it.qty + ")"));
      var inp = document.createElement("input"); inp.type = "number"; inp.min = "0"; inp.max = String(it.qty); inp.step = "any";
      inp.className = "ivn-input"; inp.dataset.row = it.row; inp.value = "0"; li.appendChild(inp); pl.appendChild(li);
    });
    $("received-by").value = (s.proof && s.proof.received_by) || ""; $("reason").value = ""; $("note-in").value = "";
    photo(null, s.proof && taken(s.proof.outcome) ? "Saved with its signature or photo. Take one again only to replace it." : "");
    var closed = (s.proof && s.proof.closed) || "";
    kept(closed ? s.proof : null); show("outcomes", !closed);
    pick(!closed && s.proof ? s.proof.outcome : null);
    if (closed) note(closed);
  }
  /* a stop the store has taken over: what was kept, and nothing to save */
  function kept(p) {
    var box = $("kept"); box.textContent = ""; show("kept", !!p);
    if (!p) return;
    [p.outcome, p.received_by && "Taken by " + p.received_by, p.reason && "Why: " + p.reason, p.note]
      .concat((p.back || []).map(function (b) { return "Came back: " + b.qty + " × " + b.item_name; }))
      .forEach(function (words) { if (words) box.appendChild(make("p", "dlv-kept", words)); });
  }
  /* the phone's own maps app: an app's address, which the frame lets a tap open (a web page in a new tab it does not) */
  function mapOf(address) {
    var q = encodeURIComponent(String(address || "").replace(/\s*\n\s*/g, ", ")), ua = navigator.userAgent;
    return !q ? "" : /iPhone|iPad/.test(ua) ? "maps://?q=" + q : /Android/.test(ua) ? "geo:0,0?q=" + q : "";
  }
  function photo(b64, words) {
    if (b64) note("");
    state.photo = b64; text($("photo-words"), words); show("photo-view", !!b64);
    if (b64) $("photo-view").src = "data:image/jpeg;base64," + b64;
  }
  function pick(outcome) {
    note(""); state.outcome = outcome;
    Array.prototype.forEach.call(document.querySelectorAll(".dlv-out"), function (b) { b.setAttribute("aria-pressed", String(b.dataset.outcome === outcome)); });
    show("f-delivered", taken(outcome)); show("f-part", outcome === "Refused in part");
    show("f-reason", outcome === "Refused in part" || outcome === "Not delivered"); show("save", !!outcome);
  }
  Array.prototype.forEach.call(document.querySelectorAll(".dlv-out"), function (b) { b.addEventListener("click", function () { pick(b.dataset.outcome); }); });

  /* ── the signature: drawn with a finger, sent as a small PNG ── */
  var pad = $("pad"), ctx2 = pad.getContext("2d"), drawing = false;
  function clearPad() { ctx2.fillStyle = "#fff"; ctx2.fillRect(0, 0, pad.width, pad.height); state.signed = false; }
  function at(e) { var r = pad.getBoundingClientRect(); return [(e.clientX - r.left) * pad.width / r.width, (e.clientY - r.top) * pad.height / r.height]; }
  pad.addEventListener("pointerdown", function (e) { drawing = true; var p = at(e); ctx2.beginPath(); ctx2.moveTo(p[0], p[1]); pad.setPointerCapture(e.pointerId); });
  pad.addEventListener("pointermove", function (e) { if (!drawing) return; var p = at(e); ctx2.lineWidth = 3; ctx2.lineCap = "round"; ctx2.strokeStyle = "#111"; ctx2.lineTo(p[0], p[1]); ctx2.stroke(); if (!state.signed) { state.signed = true; note(""); } });
  pad.addEventListener("pointerup", function () { drawing = false; });
  $("clear").addEventListener("click", clearPad);

  /* ── the photo: at most 1,280 pixels, under 760,000 characters as sent (with the signature, under 1 MB a call) ── */
  $("take").addEventListener("click", function () { $("camera").value = ""; $("camera").click(); });
  $("camera").addEventListener("change", function () {
    var f = this.files && this.files[0]; if (!f) return;
    shrink(f).then(function (b64) { photo(b64, "Photo taken"); })
      .catch(function () { note("Take the photo again: it could not be read."); });
  });
  function shrink(file) {
    return new Promise(function (ok, fail) {
      var img = new Image(), url = URL.createObjectURL(file);
      img.onload = function () {
        var side = 1280, quality = 0.75, out = "";
        for (var i = 0; i < 6; i++) {
          var w = img.naturalWidth, h = img.naturalHeight, k = Math.min(1, side / Math.max(w, h));
          var c = document.createElement("canvas"); c.width = Math.round(w * k); c.height = Math.round(h * k);
          c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
          out = c.toDataURL("image/jpeg", quality).split(",")[1];
          if (out.length < 760000) break;
          side = Math.round(side * 0.8); quality = Math.max(0.5, quality - 0.05);
        }
        URL.revokeObjectURL(url); ok(out);
      };
      img.onerror = function () { URL.revokeObjectURL(url); fail(); };
      img.src = url;
    });
  }

  /* ── saving: what the door needs is checked here, so a proof kept with no signal is one the server will take ── */
  function body() {
    var s = state.stop, b = { stop: s.stop, outcome: state.outcome, note: $("note-in").value };
    if (taken(state.outcome)) {
      b.received_by = $("received-by").value;
      if (state.signed) b.signature = pad.toDataURL("image/png").split(",")[1];
      if (state.photo) b.photo = state.photo;
    }
    if (state.outcome !== "Delivered") b.reason = $("reason").value;
    if (state.outcome === "Refused in part") {
      b.lines = Array.prototype.map.call(document.querySelectorAll("#part-lines input"), function (i) { return { row: i.dataset.row, qty: +i.value || 0 }; });
    }
    return b;
  }
  function missing(b) {
    if (taken(b.outcome) && !String(b.received_by || "").trim()) return "Type the name of the person who took the goods.";
    if (taken(b.outcome) && !b.signature && !b.photo && !(state.stop.proof && taken(state.stop.proof.outcome))) return "Take the signature or a photo.";
    if (b.outcome !== "Delivered" && !b.reason) return "Pick why.";
    if (b.outcome === "Refused in part" && !b.lines.some(function (x) { return x.qty > 0; })) return "Set how many of each refused line came back.";
    return "";
  }
  $("stop").addEventListener("input", function () { note(""); });      // answered: the words asking for it go
  $("save").addEventListener("click", function () {
    if (!state.stop || !state.outcome) return;
    var b = body(), why = missing(b);
    if (why) { note(why); return; }
    keepUnsent(b);                                   // kept first: a hang, a closed tab or a run-out page loses nothing
    $("save").disabled = true;
    send(b).then(function (a) {
      $("save").disabled = false;
      if (a.state === "saved") { dropUnsent(b.stop); note(""); load(); return; }
      if (a.state === "refused") { dropUnsent(b.stop); note(a.why); return; }
      unsentBar(); trouble(a); draw();
    });
  });
  function send(b) { return post("record", JSON.parse(JSON.stringify(b))); }

  /* ── proofs not sent yet: kept on this phone, under the driver who recorded them, until the server answers ── */
  function stored() { try { return JSON.parse(localStorage.getItem(KEY_UNSENT) || "{}"); } catch (e) { return {}; } }
  function save(u) { try { localStorage.setItem(KEY_UNSENT, JSON.stringify(u)); return true; } catch (e) { return false; } }
  function unsentAll() { var all = stored(), mine = {}; Object.keys(all).forEach(function (k) { if (all[k].user === state.user) mine[k] = all[k]; }); return mine; }
  function keepUnsent(b) {
    var u = stored(); u[state.user + "|" + b.stop] = { user: state.user, body: b };
    if (!save(u)) {
      delete u[state.user + "|" + b.stop].body.photo;
      if (!save(u)) note("The phone is full: this stop is not kept. Send it now or free some space.");
      else note("The phone is full: the photo was not kept. Take it again when you send.");
    }
  }                                                  // the bar shows once a send has failed, not while one is on its way
  function dropUnsent(stop) { var u = stored(); delete u[state.user + "|" + stop]; save(u); unsentBar(); }
  function unsentBar() {
    var n = Object.keys(unsentAll()).length;
    text($("unsent-words"), n === 1 ? "1 stop is not sent yet." : n + " stops are not sent yet.");
    show("unsent", n > 0);
  }
  function sendKept() {
    var u = unsentAll(), names = {}, refused = [], stopped = null;
    state.stops.forEach(function (s) { names[s.stop] = who(s); });
    $("resend").disabled = true;
    Object.keys(u).reduce(function (p, k) {
      return p.then(function () {
        if (stopped) return;
        var kept = unsentAll()[k];                     // as it is now: the driver may have saved this stop again
        if (!kept) return;
        return send(kept.body).then(function (a) {
          var same = JSON.stringify(unsentAll()[k]) === JSON.stringify(kept);      // not saved again meanwhile
          if (a.state === "saved") { if (same) dropUnsent(kept.body.stop); }
          else if (a.state === "refused") { if (same) dropUnsent(kept.body.stop); refused.push((names[kept.body.stop] || "A stop") + ": " + a.why); }
          else stopped = a;
        });
      });
    }, Promise.resolve()).then(function () {
      $("resend").disabled = false;
      if ($("stop").hidden) return load();             // a stop being filled in stays open
    }).then(function () {
      if (refused.length) note("Not kept: " + refused.join(" · "));
      else if (stopped) trouble(stopped);
    });
  }
  $("resend").addEventListener("click", sendKept);
  /* by itself: when the signal is back, when the phone is unlocked, and every minute (a weak signal tells the page nothing);
     not while a stop is being filled in, so what comes back is read on the list */
  function sendWaiting() { if (state.t && $("stop").hidden && !$("resend").disabled && Object.keys(unsentAll()).length) return sendKept(); }
  window.addEventListener("online", sendWaiting);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) sendWaiting(); });
  setInterval(sendWaiting, 60000);

  $("back").addEventListener("click", function () { note(""); load().then(sendWaiting); });
  start();
})();
