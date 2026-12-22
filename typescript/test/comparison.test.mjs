import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import { once } from "node:events";
import {
  existsSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
  chmodSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, delimiter } from "node:path";

const require = createRequire(import.meta.url);
const wizard = require("../dist/project-wizard.cjs");

function folder(t, prefix) {
  const dir = mkdtempSync(join(tmpdir(), prefix));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  return dir;
}

test("page answers become full URLs on the review site", () => {
  const base = "http://127.0.0.1:3000/";
  assert.deepEqual(wizard.comparePages("", base), [base]);
  assert.deepEqual(wizard.comparePages("pricing, /menu/today pricing", base), [
    "http://127.0.0.1:3000/pricing",
    "http://127.0.0.1:3000/menu/today",
  ]);
  assert.deepEqual(wizard.comparePages("https://example.org/a", base), ["https://example.org/a"]);
  assert.throws(() => wizard.comparePages("http://user:secret@127.0.0.1/", base), /user name or password/);
  const many = Array.from({ length: 11 }, (_, i) => "p" + i).join(",");
  assert.throws(() => wizard.comparePages(many, base), /up to 10 pages/);
});

test("the comparison page keeps page data out of its markup", () => {
  const url = "http://127.0.0.1/</script><script>alert(1)</script>";
  const html = wizard.comparisonPage({
    logo: "",
    diff: true,
    pages: [{ url, label: "/x", views: [] }],
  });
  assert.ok(!html.includes("</script><script>alert(1)"));
  assert.ok(html.includes("\\u003c/script>"));
});

test("the report shows only changed pages and can leave out the Changes view", (t) => {
  const dir = folder(t, "melitra-compare-test-");
  const pages = ["http://127.0.0.1:3000/", "http://127.0.0.1:3000/pricing"];
  writeFileSync(join(dir, "capture.json"), JSON.stringify({ comparison: { pages } }));
  for (const phase of ["before", "after"])
    for (const index of [0, 1])
      for (const view of ["desktop", "mobile"])
        writeFileSync(join(dir, phase + "-" + index + "-" + view + ".webp"),
          phase === "after" && index === 1 ? "changed" : "fixture");
  const previous = process.env.MELITRA_COMPARE_DIFF;
  process.env.MELITRA_COMPARE_DIFF = "0";
  t.after(() => {
    if (previous === undefined) delete process.env.MELITRA_COMPARE_DIFF;
    else process.env.MELITRA_COMPARE_DIFF = previous;
  });
  const report = join(dir, "comparison.html");
  wizard.showComparison(dir, report, false);
  const html = readFileSync(report, "utf8");
  assert.ok(html.includes('"label":"/pricing"'));
  assert.ok(!html.includes('"label":"Home"'));
  assert.ok(html.includes('"diff":false'));
  assert.ok(html.includes("data:image/webp;base64,"));
});

test("an existing report opens without capturing again", { skip: process.platform === "win32" }, (t) => {
  const dir = folder(t, "melitra-compare-open-");
  const bin = folder(t, "melitra-compare-bin-");
  const marker = join(dir, "opened.txt");
  for (const name of ["open", "xdg-open"]) {
    writeFileSync(join(bin, name), "#!/bin/sh\necho \"$1\" > " + JSON.stringify(marker) + "\n");
    chmodSync(join(bin, name), 0o755);
  }
  const path = process.env.PATH;
  process.env.PATH = bin + delimiter + path;
  t.after(() => { process.env.PATH = path; });
  const report = join(dir, "comparison.html");
  writeFileSync(report, "<!doctype html>");
  wizard.finishComparison({ pages: ["http://127.0.0.1:9/"], directory: dir, report });
  assert.equal(readFileSync(marker, "utf8").trim(), report);
  assert.ok(!existsSync(join(dir, "after-0-desktop.webp")));
  // Once opened, exiting the assistant points to the report instead of opening a second tab.
  rmSync(marker);
  wizard.finishComparison({ pages: ["http://127.0.0.1:9/"], directory: dir, report });
  assert.ok(!existsSync(marker));
});

const chrome = [
  process.env.CHROME_PATH,
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
  "/usr/bin/chromium-browser",
].find((p) => p && existsSync(p));

test("an unchanged page captures the same before and after", { skip: !chrome && "Chrome is not installed", timeout: 120000 }, async (t) => {
  // The clock, random numbers and a running animation would differ on every load without freezing.
  // Capture blocks this process, so the page is served from a child process.
  const page = `<!doctype html><style>.spin{width:40px;height:40px;background:#f8a31a;animation:s 1s linear infinite}
    @keyframes s{to{transform:rotate(360deg)}}</style><h1>Fixture</h1><p id=t></p><div class=spin></div>
    <script>t.textContent = new Date().toISOString() + " " + Math.random()</script>`;
  const server = spawn(process.execPath, ["-e", `
    const s = require("node:http").createServer((q, r) => { r.writeHead(200, {"content-type": "text/html"}); r.end(${JSON.stringify(page)}); });
    s.listen(0, "127.0.0.1", () => console.log(s.address().port));`], { stdio: ["ignore", "pipe", "inherit"] });
  t.after(() => server.kill());
  const [port] = await once(server.stdout, "data");
  const url = "http://127.0.0.1:" + String(port).trim() + "/";
  const comparison = wizard.captureBaseline([url]);
  t.after(() => rmSync(comparison.directory, { recursive: true, force: true }));
  wizard.finishComparison(comparison, false);
  for (const view of ["desktop", "mobile"])
    assert.deepEqual(
      readFileSync(join(comparison.directory, "after-0-" + view + ".webp")),
      readFileSync(join(comparison.directory, "before-0-" + view + ".webp")),
    );
  assert.ok(existsSync(comparison.report));
});
