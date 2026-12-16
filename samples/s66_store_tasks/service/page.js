/* S66 — the store's checklist page. It holds no secret: the retailer's Desk opens it with a signed context in the
   address's fragment (#ctx=…), which the page sends once to its own server and takes out of the address bar; the
   server answers with a session of its own, kept for this tab only. Every answer is a call to the server, which grades
   it and writes it under the signed-in user's name. An answer that could not be sent is kept on this phone and sent
   again with "Send again". */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var KEY_T = "tsk:t", KEY_STORE = "tsk:store", KEY_UNSENT = "tsk:unsent";
  var state = { t: null, mode: "run", user: "", stores: [], store: null, run: null };

  function text(el, words) { el.textContent = words == null ? "" : String(words); return el; }
  function make(tag, cls, words) { var el = document.createElement(tag); if (cls) el.className = cls; if (words != null) text(el, words); el.dir = "auto"; return el; }
  function show(id, on) { $(id).hidden = !on; }
  /* a line of words and links: a string is text, an element is placed as it is */
  function line(cls, parts) {
    var p = make("p", cls);
    parts.forEach(function (x) { if (x) p.appendChild(typeof x === "string" ? document.createTextNode(x) : x); });
    return p;
  }
  /* the page sits in Desk's frame and may not open the window (partner_page.md): the words name the place (KITAPPSOWED3) */
  var TODO_PLACE = "your To Do list (search To Do in iVendNext)";
  function note(words) {
    text($("note"), words || ""); show("note", !!words);
    if (words) $("note").scrollIntoView({ block: "nearest" });   /* a refusal after a tap at the bottom of a long list */
  }

  function post(verb, body) {
    body.t = state.t;
    return fetch("/tsk/api/" + verb, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body), credentials: "omit", cache: "no-store" })
      .then(function (r) { return r.json().catch(function () { return { state: "unavailable" }; }); })
      .catch(function () { return { state: "unavailable" }; });
  }

  function trouble(a) {
    if (a.state === "late") { note(a.why || "Your page ran out. Open Checklists again: your answers are kept."); return true; }
    if (a.state === "not_set_up" || a.state === "unavailable" || a.state === "unknown") {
      note(a.why || "iVendNext did not answer. Tap Send again."); return true;
    }
    return false;
  }

  /* a date as every reader reads it, 10 Dec 2026, never the database's 2026-12-10 (the supermarket walk) */
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function day(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    return m ? (+m[3]) + " " + MONTHS[+m[2] - 1] + " " + m[1] : (iso || "");
  }

  /* ── opening ── */
  var asked = (function () { var q = /[?&]run=([^&#]+)/.exec(location.search || ""); return q ? decodeURIComponent(q[1]) : ""; })();
  function start() {
    var m = /(?:^#|&)ctx=([^&]+)/.exec(location.hash || "");
    if (m) {
      history.replaceState(null, "", location.pathname);
      return post("open", { ctx: decodeURIComponent(m[1]) }).then(opened);
    }
    var kept = sessionStorage.getItem(KEY_T);
    if (kept) { try { return opened(JSON.parse(kept)); } catch (e) { /* fall through */ } }
    note("Open Checklists again from iVendNext. If this stays, ask your manager to check its setup.");
  }

  function opened(a) {
    if (a.state === "no_user") { note("This page needs the signed-in user: ask your manager to send the user on the page."); return; }
    if (a.state === "unknown") { note("Open Checklists again from iVendNext. If this stays, ask your manager to check its setup."); return; }
    if (trouble(a)) return;
    sessionStorage.setItem(KEY_T, JSON.stringify(a));
    state.t = a.t; state.mode = a.mode; state.user = a.user; state.stores = a.stores || [];
    state.today = a.today;
    if (window.ivnKit) { ivnKit.applyTheme(a.theme); ivnKit.applyDir(a.lang); }
    text($("title"), a.mode === "certify" ? "Certify checklists" : "Checklists");
    text($("sub"), day(a.today));
    unsentBar();
    if (a.open_run) return openRun(a.open_run);
    if (asked) return openRun(asked);           /* *Answer this checklist* on the run's form (TSKDESKDOOR) */
    if (a.store) return openStore(a.store);     /* 0.3.0: iVendNext Handheld sends the store its user chose */
    var kept = localStorage.getItem(KEY_STORE);
    if (kept && state.stores.indexOf(kept) >= 0) return openStore(kept);
    if (state.stores.length === 1) return openStore(state.stores[0]);   /* one store: nothing to pick */
    pickStore();
  }

  function pickStore() {
    show("today", false); show("run", false); show("back", false);
    var box = $("stores"); box.textContent = "";
    if (!state.stores.length) { note("No checklist is open in any store today."); return; }
    state.stores.forEach(function (s) {
      var b = make("button", "ivn-btn tsk-item", s); b.type = "button";
      b.addEventListener("click", function () { localStorage.setItem(KEY_STORE, s); openStore(s); });
      box.appendChild(b);
    });
    show("pick", true);
  }

  function openStore(store) {
    state.store = store; note("");
    /* the heading a run put up goes back to the page's own (KITAPPSOWED3: Back kept the run's heading and banner) */
    text($("title"), state.mode === "certify" ? "Certify checklists" : "Checklists"); text($("sub"), day(state.today));
    show("pick", false); show("run", false); show("back", false);
    text($("store-name"), store);
    post("runs", { store: store }).then(function (a) {
      if (trouble(a)) return;
      var box = $("runs"); box.textContent = "";
      if (!a.runs.length) box.appendChild(make("p", "ivn-muted", "No checklist is open in this store today."));
      a.runs.forEach(function (r) {
        var b = make("button", "ivn-btn tsk-item"); b.type = "button";
        b.appendChild(make("span", "tsk-item-title", r.template));
        var due = (r.due || "").slice(11, 16);
        var words = day(r.run_date) + (due ? " · due " + due : "") + " · " + (r.status === "Certified" ? "certified" : "open") +
          " · " + (r.score || 0) + " %" + (r.findings ? " · " + r.findings + (r.findings === 1 ? " finding" : " findings") : "");
        b.appendChild(make("span", "tsk-item-sub", words));
        b.addEventListener("click", function () { openRun(r.name); });
        box.appendChild(b);
      });
      show("today", true);
    });
  }

  /* ── one run ── */
  function openRun(name) {
    note("");
    post("run", { run: name }).then(function (a) {
      if (trouble(a)) return;
      if (a.state === "refused") { note(a.why); return; }
      drawRun(a.run);
    });
  }

  function drawRun(run) {
    state.run = run;
    if (run.store) state.store = run.store;      /* opened by its door: Back lands on this run's store (KITAPPSOWED3) */
    show("pick", false); show("today", false); show("run", true); show("back", !!state.store || state.stores.length > 0);
    text($("title"), run.template); text($("sub"), run.store + " · " + day(run.run_date));
    var answered = run.rows.filter(function (r) { return r.result; }).length;
    var words = answered + " of " + run.rows.length + " answered · score " + run.score + " %";
    if (run.findings) words += " · " + run.findings + (run.findings === 1 ? " finding" : " findings");
    if (run.status === "Certified") words += " · certified" + (run.certified_by ? " by " + run.certified_by : "");
    else {
      /* the line that says she is finished: every starred item answered (KITAPPSOWED's re-walk: no Done anywhere) */
      var starred = run.rows.some(function (r) { return r.required; });
      var left = run.rows.filter(function (r) { return r.required && !r.result; }).length;
      if (left) words += " · " + left + " starred left";
      else if (answered && answered === run.rows.length) words += " · The checklist is done.";
      else if (starred) words += " · Every starred item is answered: the checklist is done.";
    }
    text($("progress"), words);
    var list = $("rows"); list.textContent = "";
    run.rows.forEach(function (r) { list.appendChild(drawRow(run, r)); });
    var left = run.missing || [];
    if (state.mode === "certify" && run.status !== "Certified" && left.length)    /* the step is not offered yet: say why */
      note("Not yet: " + left.length + (left.length === 1 ? " required item has" : " required items have") + " no answer: " +
           left.slice(0, 5).join(", ") + (left.length > 5 ? " and " + (left.length - 5) + " more" : "") + ".");
    show("sign", state.mode === "certify" && run.status !== "Certified" && !left.length);
    text($("certify-run"), run.name);   /* Desk's frame may not open the window: the words name the place (partner_page.md) */
    show("sign-desk", !run.legacy); show("sign-here", !!run.legacy);   /* a retailer still on 0.1.2 certifies here, as before */
  }

  function drawRow(run, r) {
    var li = make("li", "tsk-q" + (r.result === "Finding" ? " is-finding" : r.result ? " is-done" : ""));
    var head = make("p", "tsk-q-text", r.question + (r.required ? " *" : ""));
    li.appendChild(head);
    if (r.range) li.appendChild(make("p", "tsk-q-range", "In order: " + r.range));
    var closed = run.status === "Certified";
    var act = make("div", "tsk-q-act");
    if (r.kind === "Yes or no") {
      ["Yes", "No"].forEach(function (v) {
        var b = make("button", "ivn-btn tsk-yn", v); b.type = "button"; b.disabled = closed;
        b.setAttribute("aria-pressed", r.answer === v ? "true" : "false");
        b.addEventListener("click", function () { send(run, r, v); });
        act.appendChild(b);
      });
    } else if (r.kind === "Number" || r.kind === "Text") {
      var input = make("input", "ivn-input tsk-in"); input.disabled = closed;
      /* a phone's number pad has no minus key: a range below zero (a freezer) gets the full keyboard */
      input.inputMode = r.kind === "Number" && !r.signed ? "decimal" : "text";
      var pending = unsentValue(run.name, r.name);
      input.value = pending != null ? pending : (r.answer || "");
      input.placeholder = r.kind === "Number" ? (r.unit || "Number") : "Answer";
      var save = make("button", "ivn-btn ivn-btn-primary", "Save"); save.type = "button"; save.disabled = closed;
      var go = function () { send(run, r, input.value); };
      save.addEventListener("click", go);
      input.addEventListener("keydown", function (e) { if (e.key === "Enter") go(); });
      act.appendChild(input); act.appendChild(save);
    }
    var cam = make("button", "ivn-btn" + (r.kind === "Photo" ? " ivn-btn-primary" : " ivn-btn-sm"),
      r.photo ? "Photo kept · take again" : r.kind === "Photo" ? "Take photo" : "Add photo");
    cam.type = "button"; cam.disabled = closed;
    cam.addEventListener("click", function () { takePhoto(run, r); });
    act.appendChild(cam);
    li.appendChild(act);
    var by = !r.answered_by ? "" : r.answered_by === state.user ? " Answered by you." : " Answered by " + r.answered_by + ".";
    var who = r.sent_to === state.user ? "you" : (r.sent_to || "its owner");
    var mine = r.sent_to === state.user;
    if (r.result === "Finding") {
      /* what happens next, as the owner's to-do says it (tsk.py), the finding and the to-dos one tap away (KITAPPSOWED3) */
      li.appendChild(line("tsk-q-res tsk-q-found", ["Not in order. Finding ", r.finding || "",
        mine ? " is on " : " is on the to-do list of " + who + ", who fixes it.",
        mine ? TODO_PLACE : "", mine ? ": fix it, then Actions, Resolve on it, or close the to-do." : ""]));
      if (by) li.appendChild(make("p", "tsk-q-by", by.trim()));
    } else if (r.result) {
      li.appendChild(make("p", "tsk-q-res", "In order." + by));
      /* a finding stays with its owner, even when the item is answered again in order */
      if (r.finding) li.appendChild(line("tsk-q-res tsk-q-found", ["Finding ", r.finding || "",
        mine ? " is still open: Actions, Resolve on it once it is fixed." : " is still open with " + who + "."]));
    }
    if (isUnsent(run.name, r.name)) li.appendChild(make("p", "tsk-q-unsent", "Not sent yet"));
    return li;
  }

  function send(run, r, value) {
    keepUnsent(run.name, r.name, value, true);   /* kept first, in case the send never returns; shown only if it fails */
    return post("answer", { run: run.name, row: r.name, answer: value }).then(function (a) { answered(run, r, a); });
  }

  function answered(run, r, a) {
    if (a.state === "saved") { dropUnsent(run.name, r.name); note(""); drawRun(a.run); return; }
    if (a.state === "refused") { dropUnsent(run.name, r.name); note(a.why); if (a.run) drawRun(a.run); return; }
    unsentBar(); trouble(a); if (state.run) drawRun(state.run);
  }

  /* ── photos: made at most 1,600 pixels wide, as a JPEG ── */
  function takePhoto(run, r) {
    var input = $("camera");
    input.value = "";
    input.onchange = function () {
      var f = input.files && input.files[0];
      if (!f) return;
      note("Sending the photo…");
      shrink(f).then(function (b64) {
        return post("photo", { run: run.name, row: r.name, image: b64 });
      }).then(function (a) {
        if (a.state === "unavailable") { note("The photo was not sent. Take it again when you have a connection."); return; }
        answered(run, r, a);
      }).catch(function () { note("Take the photo again: it could not be read."); });
    };
    /* a browser says nothing when no camera or file picker opens: say first what should open */
    note("Take a photo, or pick one from your files.");
    input.click();
  }

  /* at most 1,280 pixels on its longer side, then smaller until it is under 880,000 characters as sent: the hosting
     takes at most 1 MB a call */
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
          if (out.length < 880000) break;
          side = Math.round(side * 0.8); quality = Math.max(0.5, quality - 0.05);
        }
        URL.revokeObjectURL(url);
        ok(out);
      };
      img.onerror = function () { URL.revokeObjectURL(url); fail(); };
      img.src = url;
    });
  }

  /* ── answers not sent yet: kept on this phone, under the person who gave them, until they are ── */
  function stored() { try { return JSON.parse(localStorage.getItem(KEY_UNSENT) || "{}"); } catch (e) { return {}; } }
  function unsentAll() {   /* this person's only: on a shared handheld the next person never sends them as theirs */
    var all = stored(), mine = {};
    Object.keys(all).forEach(function (k) { if (all[k].user === state.user) mine[k] = all[k]; });
    return mine;
  }
  function keepUnsent(run, row, v, quiet) { var u = stored(); u[state.user + "|" + run + "|" + row] = { user: state.user, run: run, row: row, answer: v }; localStorage.setItem(KEY_UNSENT, JSON.stringify(u)); if (!quiet) unsentBar(); }
  function dropUnsent(run, row) { var u = stored(); delete u[state.user + "|" + run + "|" + row]; localStorage.setItem(KEY_UNSENT, JSON.stringify(u)); unsentBar(); }
  function unsentValue(run, row) { var e = unsentAll()[state.user + "|" + run + "|" + row]; return e ? e.answer : null; }
  function isUnsent(run, row) { return unsentValue(run, row) != null; }
  function unsentBar() {
    var n = Object.keys(unsentAll()).length;
    text($("unsent-words"), n === 1 ? "1 answer is not sent yet." : n + " answers are not sent yet.");
    show("unsent", n > 0);
  }
  $("resend").addEventListener("click", function () {
    var u = unsentAll();
    Object.keys(u).reduce(function (p, k) {
      return p.then(function () {
        return post("answer", { run: u[k].run, row: u[k].row, answer: u[k].answer }).then(function (a) {
          if (a.state === "saved" || a.state === "refused") dropUnsent(u[k].run, u[k].row);
          if (a.state === "saved" && state.run && a.run.name === state.run.name) drawRun(a.run);
          else if (a.state === "refused") note(a.why);
          else if (a.state !== "saved") trouble(a);
        });
      });
    }, Promise.resolve());
  });

  /* ── certification: the run's own Certify step in Desk (0.2.0); on a retailer still on 0.1.2, here, as before ── */
  $("certify").addEventListener("click", function () {
    var run = state.run;
    if (!run) return;
    $("certify").disabled = true;
    post("certify", { run: run.name, note: $("sign-note").value }).then(function (a) {
      $("certify").disabled = false;
      if (a.state === "saved") { note("Certified."); drawRun(a.run); return; }
      if (a.state === "refused") { note(a.why); if (a.run) drawRun(a.run); return; }
      trouble(a);
    });
  });

  $("back").addEventListener("click", function () {
    if (state.store) openStore(state.store); else pickStore();
  });
  $("change-store").addEventListener("click", function () { localStorage.removeItem(KEY_STORE); state.store = null; pickStore(); });

  start();
})();
