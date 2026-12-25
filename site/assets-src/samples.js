/* site/assets-src/samples.js — the Samples page's filters: words, job, industry and way in.
 *
 * A card shows when it matches all four; a sample for every industry shows under each industry. A group with no card left
 * hides, with its line in On this page, and a group's count follows the filter. With an industry chosen, the samples that
 * name it come first in each group, before the ones for every industry. The choice is kept in the page's address
 * (?q=&job=&industry=&way=), so a link opens the same list, and the count beside each choice is what it would show with the
 * other choices as they are. A sample with a planning tool has a second card under Planning; it is counted once. The cards
 * carry what is matched in data- attributes (site/gallery.py). Nothing is sent or stored. Without script the form stays
 * hidden and every sample shows. site/test_finder.mjs runs this file in node.
 */
(function (root) {
  "use strict";
  var EVERY = "every industry";
  var KEYS = [["job", "sf-job", "job"], ["industry", "sf-ind", "industry"], ["door", "sf-door", "way"]];   // filter key, its select, its name in the address

  function matches(card, f) {                 // card {text, door, job, industries}, filter {words, job, industry, door}
    var words = (f.words || "").trim().toLowerCase().split(/\s+/).filter(Boolean);
    return (!f.industry || card.industries.indexOf(f.industry) >= 0 || card.industries.indexOf(EVERY) >= 0) &&
      (!f.job || card.job === f.job) &&
      (!f.door || card.door === f.door) &&
      words.every(function (w) { return card.text.indexOf(w) >= 0; });
  }

  function count(cards, f) {                  // the samples a filter shows: a sample with two cards is one
    var seen = {}, n = 0;
    cards.forEach(function (c) { if (matches(c, f) && !seen[c.sn]) { seen[c.sn] = 1; n++; } });
    return n;
  }

  function query(f) {                         // the address's part for a filter, "" for none
    var parts = [];
    if ((f.words || "").trim()) parts.push("q=" + encodeURIComponent(f.words.trim()));
    KEYS.forEach(function (k) { if (f[k[0]]) parts.push(k[2] + "=" + encodeURIComponent(f[k[0]])); });
    return parts.length ? "?" + parts.join("&") : "";
  }

  function wire(doc, loc, hist) {
    var form = doc.getElementById("sample-filters");
    if (!form) return;
    form.hidden = false;
    var q = doc.getElementById("sf-q"), out = doc.getElementById("sf-count"), none = doc.getElementById("sf-none");
    var picks = KEYS.map(function (k) {
      var el = doc.getElementById(k[1]);
      return { key: k[0], name: k[2], el: el, options: [].slice.call(el.options || []).map(function (o) { return { o: o, label: o.textContent }; }) };
    });
    var nodes = [].slice.call(doc.querySelectorAll(".card.sample"));
    var cards = nodes.map(function (c) {
      return { sn: c.getAttribute("data-sn"), job: c.getAttribute("data-job"), text: c.getAttribute("data-text"),
               door: c.getAttribute("data-door"), industries: c.getAttribute("data-ind").split("|") };
    });
    var groups = [].slice.call(doc.querySelectorAll(".sgroup")).map(function (g) {
      var a = doc.querySelector ? doc.querySelector('.toc a[href="#' + g.getAttribute("data-group") + '"]') : null;
      return { g: g, line: a && a.parentNode };
    });
    if (loc && loc.search) {                  // a link that carries a choice opens on it
      var given = {};
      loc.search.replace(/^\?/, "").split("&").forEach(function (p) {
        var i = p.indexOf("=");
        if (i > 0) try { given[p.slice(0, i)] = decodeURIComponent(p.slice(i + 1).replace(/\+/g, " ")); } catch (e) { /* a bad escape: no choice */ }
      });
      if (given.q) q.value = given.q;
      picks.forEach(function (p) {
        if (p.options.some(function (x) { return x.o.value === given[p.name]; })) p.el.value = given[p.name];
      });
    }
    function chosen() {
      var f = { words: q.value };
      picks.forEach(function (p) { f[p.key] = p.el.value; });
      return f;
    }
    function run(e) {
      var f = chosen(), n = count(cards, f);
      nodes.forEach(function (c, i) {
        c.hidden = !matches(cards[i], f);
        if (c.classList) c.classList.toggle("own", !!f.industry && cards[i].industries.indexOf(f.industry) >= 0);   // site.css puts these first
      });
      groups.forEach(function (x) {
        var shown = x.g.querySelectorAll(".card.sample:not([hidden])").length, c = x.g.querySelector(".gcount");
        x.g.hidden = !shown;
        if (x.line) x.line.hidden = !shown;
        if (c) c.textContent = shown;
      });
      picks.forEach(function (p) {            // beside each choice, what it would show with the others as they are
        p.options.forEach(function (x) {
          var g = chosen();
          g[p.key] = x.o.value;
          x.o.textContent = x.label + " (" + count(cards, g) + ")";
        });
      });
      out.textContent = n + (n === 1 ? " sample" : " samples");
      none.hidden = n > 0;
      if (e && hist && hist.replaceState && loc) hist.replaceState(null, "", loc.pathname + query(f) + (loc.hash || ""));
    }
    form.addEventListener("input", run);
    form.addEventListener("change", run);
    form.addEventListener("submit", function (e) { e.preventDefault(); });
    if (root.addEventListener) root.addEventListener("pageshow", function () { run(); });     // what the browser put back on Back
    run();
    return run;
  }

  if (typeof module === "object" && module.exports) {
    module.exports = { matches: matches, count: count, query: query, wire: wire };
  } else if (root.document) {
    wire(root.document, root.location, root.history);
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
