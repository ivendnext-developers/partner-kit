// S24's page run under node: kiosk.js against a small stand-in for the browser, one scan for each answer given, and what
// the page reads after each. Only the parts kiosk.html really has exist here: a part it lacks is null, as in a browser.
//   node page_harness.js '[{"status": "found", ...}, ...]'   →   [{"item": ..., "offer": ..., ...}, ...]
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm");
const dir = path.join(__dirname, "..", "service"), html = fs.readFileSync(path.join(dir, "kiosk.html"), "utf8");
const parts = {};
for (const [tag, id] of html.matchAll(/<[a-z0-9]+ [^>]*?id="([a-z]+)"[^>]*>/g)) {
  parts[id] = { hidden: / hidden[ >]/.test(tag), textContent: "", value: "", on: {}, focus() {}, removeAttribute() {},
                addEventListener(name, f) { this.on[name] = f; } };
}
const answers = JSON.parse(process.argv[2]), out = [];
let now;
vm.runInNewContext(fs.readFileSync(path.join(dir, "kiosk.js"), "utf8"), {
  URLSearchParams, Intl, Date, setTimeout: () => 0, clearTimeout: () => {},
  location: { hash: "#shop=shop.example&kiosk=k3v9q0abcd" }, document: { getElementById: (id) => parts[id] || null },
  fetch: () => Promise.resolve({ json: () => Promise.resolve(now) }),
});
(async () => {
  for (now of answers) {
    parts.scan.value = "4006381333931";
    parts.scan.on.keydown({ key: "Enter", preventDefault() {} });
    await new Promise((done) => setImmediate(done));
    const up = (id) => !parts[id].hidden && !parts.result.hidden;
    out.push({ item: up("item") ? parts.item.textContent : "", offer: up("offer") ? parts.words.textContent : "",
               kept: parts.words.textContent, before: up("before"), note: up("note"), message: parts.message.hidden ? "" : parts.message.textContent });
  }
  console.log(JSON.stringify(out));
})();
