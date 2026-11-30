// Frontend safety checks: run with `node --test tests/test_frontend.test.cjs`
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");

const src = fs.readFileSync(path.join(__dirname, "..", "app", "static", "js", "app.js"), "utf8");
const grab = (name) => src.match(new RegExp(`function ${name}\\([\\s\\S]*?\\n}\\n`))[0];
const { esc, proxyMediaUrl } = new Function(`${grab("esc")}${grab("proxyMediaUrl")}; return { esc, proxyMediaUrl };`)();

const decodeEntities = (s) =>
  s.replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");

test("esc escapes all HTML-significant characters including single quotes", () => {
  assert.strictEqual(esc(`<a href="x" onclick='y'>&`), "&lt;a href=&quot;x&quot; onclick=&#39;y&#39;&gt;&amp;");
});

test("proxied media URLs contain only inert characters", () => {
  const p = proxyMediaUrl("https://pbs.twimg.com/a.jpg?x='+alert(1)+'*!~");
  assert.match(p, /^\/api\/media\?url=[A-Za-z0-9%._-]*$/);
});

test("crafted image URL cannot break out of the inline onerror handler", () => {
  let fired = false;
  const alert = () => { fired = true; };
  const handler = decodeEntities(`if('${esc(proxyMediaUrl("https://x.com/a.jpg?q='+alert(1)+'"))}'){}`);
  new Function("alert", handler)(alert);
  assert.strictEqual(fired, false);
});

test("proxied URL round-trips to the original", () => {
  const raw = "https://pbs.twimg.com/media/abc.jpg?format=jpg&name=small(1)";
  assert.strictEqual(decodeURIComponent(proxyMediaUrl(raw).split("url=")[1]), raw);
});
