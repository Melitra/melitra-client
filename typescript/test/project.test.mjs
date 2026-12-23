import test from "node:test";
import assert from "node:assert/strict";
import {
  mkdtempSync,
  mkdirSync,
  realpathSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { delimiter, join } from "node:path";
import { tmpdir } from "node:os";
import { execFileSync } from "node:child_process";
import wizardModule from "../dist/project-wizard.cjs";

import { guideFixture } from "./project-guide-fixture.mjs";
const originalFetch = globalThis.fetch;
const previousHome = process.env.HOME;
const reviewHome = mkdtempSync(join(tmpdir(), "melitra-review-home-"));
test.before(() => {
  process.env.HOME = reviewHome;
  globalThis.fetch = async url => {
    assert.match(url, /^https:\/\/api\.melitra\.com\/v1\/cli\/project-review-guide\/1\/(general|webdev)$/);
    return Response.json(guideFixture(url.split("/").at(-1)));
  };
});
test.after(() => {
  globalThis.fetch = originalFetch;
  if (previousHome === undefined) delete process.env.HOME;
  else process.env.HOME = previousHome;
  rmSync(reviewHome, {recursive: true, force: true});
});

test("a custom Multi named WebDevMulti cannot receive the built-in questions", async t => {
  const root = mkdtempSync(join(tmpdir(), "custom-guide-"));
  t.after(() => rmSync(root, {recursive: true, force: true}));
  execFileSync("git", ["init", "-q", root]);
  const answers = ["4", "WebDevMulti", ""];
  const requests = [];
  t.mock.method(globalThis, "fetch", async url => {
    requests.push(url);
    return Response.json(guideFixture("webdev"));
  });
  await assert.rejects(wizardModule.wizard({projectPath: root, cli: ["unused"],
    ask: async prompt => { assert.ok(answers.length, prompt); return answers.shift(); },
  }), /project_guide_unavailable/);
  assert.deepEqual(requests, ["https://api.melitra.com/v1/cli/project-review-guide/1/general"]);
  assert.equal(answers.length, 0);
});

test("project selection previews offline and sends only confirmed files to the chosen flow", async (t) => {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "multi-project-")));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  execFileSync("git", ["init", "-q", root]);
  mkdirSync(join(root, "assets"));
  for (const file of [
    "README.md",
    "DEVELOP.md",
    "AGENTS.md",
    "architecture.md",
    "assets/brand logo.svg",
    "UX design-chat.txt",
    "extra.txt",
  ])
    writeFileSync(join(root, file), file);
  execFileSync("git", ["-C", root, "add", "."]);
  const log = join(root, "calls.jsonl");
  const client = join(root, "client.cjs");
  writeFileSync(
    client,
    `require("node:fs").appendFileSync(${JSON.stringify(log)},JSON.stringify(process.argv.slice(2))+"\\n");
    console.log(JSON.stringify({workspace_id:"ws_test",answer:"Align the icon."}));`,
  );
  const run = async (input, preview = false) => {
    await wizardModule.wizard({
      projectPath: root,
      preview,
      cli: [process.execPath, client],
      close() {},
      ask: async (prompt) => {
        assert.ok(input.length, prompt);
        return input.shift();
      },
    });
    assert.deepEqual(input, []);
  };
  await run(["1", "", "1", "1", "1", "1", "s"], true);
  await run([
    "2",
    "",
    "3",
    "https://example.org/design",
    "1",
    "1",
    "Review the header", "", "",
    "n",
  ]);
  assert.throws(() => readFileSync(log), { code: "ENOENT" });
  await run([
    "2",
    "",
    "3",
    "https://example.org/design",
    join(root, "assets/brand logo.svg").replaceAll(" ", "\\ "),
    "'" + join(root, "UX design-chat.txt") + "'",
    "Review the header", "Warm and handmade", "Returning mobile users",
    "y",
  ]);
  await run(["3", "New Multi", "1", "s", "/answers", "1", "extra.txt",
    "/back", "1", "s", "s", "s", "y"]);
  const [review, create, sources] = readFileSync(log, "utf8")
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line));
  assert.deepEqual(review.slice(0, 2), ["templates", "WebDevMulti"]);
  assert.match(review[2], /Desired visual aesthetic: Warm and handmade\nAudience: Returning mobile users/);
  assert.deepEqual(review.slice(3), [
    "--file",
    join(root, "assets/brand logo.svg"),
    "--file",
    join(root, "UX design-chat.txt"),
    "--website",
    "https://example.org/design",
    "--json",
  ]);
  assert.deepEqual(create, ["build", "create", "New Multi", "--json"]);
  assert.deepEqual(sources, [
    "build",
    "sources",
    "ws_test",
    join(root, "extra.txt"),
    join(root, "DEVELOP.md"),
    "--max-credits",
    "2",
    "--json",
  ]);
});

test("starts from the enclosing checkout and explains how to get one outside Git", async (t) => {
  const tmp = mkdtempSync(join(tmpdir(), "checkout-first-"));
  const previous = process.cwd();
  t.after(() => {
    process.chdir(previous);
    rmSync(tmp, { recursive: true, force: true });
  });
  process.chdir(tmp);
  const options = {
    preview: true,
    cli: ["unused-client"],
    ask: async () => assert.fail("unexpected prompt"),
  };
  await assert.rejects(
    wizardModule.wizard(options),
    /git clone.*\n.*cd my-project/,
  );
  execFileSync("git", ["init", "-q"]);
  writeFileSync("README.md", "Example");
  execFileSync("git", ["add", "README.md"]);
  mkdirSync("src");
  process.chdir("src");
  const prompts = [];
  await wizardModule.wizard({
    ...options,
    ask: async (message) => {
      prompts.push(message);
      return "";
    },
  });
  assert.match(prompts[0], /Choose a Multi/);
  assert.match(prompts[1], /What to review/);
  assert.match(prompts[2], /Enter = 1, s = skip/);
});

test("developer reviews and builds preview a local commit and attach its summary after consent", async (t) => {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "multi-decisions-")));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const git = (...args) => execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
  git("init", "-q");
  for (const file of ["docs/decisions/timeout.md", "docs/postmortems/outage.md"]) {
    mkdirSync(join(root, file, ".."), { recursive: true });
    writeFileSync(join(root, file), "file body excluded from commit summary");
  }
  git("add", ".");
  git("-c", "user.name=Fixture", "-c", "user.email=example@example.org",
    "-c", "commit.gpgsign=false", "commit", "-qm", "Bound retries after an outage");
  const sha = git("rev-parse", "HEAD");
  const log = join(root, "attachments.jsonl");
  const client = join(root, "client.cjs");
  writeFileSync(client, `
    const fs = require("node:fs");
    const args = process.argv.slice(2);
    const summary = args.find(a => a.endsWith("commit-${sha}.md"));
    fs.appendFileSync(${JSON.stringify(log)}, JSON.stringify({args, summary, body:summary && fs.readFileSync(summary, "utf8")})+"\\n");
    console.log(JSON.stringify({workspace_id:"ws",answer:"Looks good"}));
  `);
  const lines = [];
  t.mock.method(console, "log", (...args) => lines.push(args.join(" ")));
  const run = async entries => {
    await wizardModule.wizard({ projectPath: root, cli: [process.execPath, client], close() {},
      ask: async message => {
        assert.ok(entries.length, message);
        return entries.shift();
      } });
    assert.deepEqual(entries, []);
  };
  await run(["1","","3","s","s","s","1","1","Review this incident","n"]);
  assert(lines.some(l => l.includes("timeout.md · Decision record")));
  assert(lines.some(l => l.includes("outage.md · Incident review")));
  await run(["4","My Multi","","3","s","s","s","s","deadbeef",sha.slice(0,12),"Review it","n"]);
  assert(lines.some(l => l.includes("Could not preview that commit locally")));
  assert(lines.some(l => l.includes("Bound retries after an outage") && l.includes("outage.md")));
  assert.throws(() => readFileSync(log), {code:"ENOENT"});
  await run(["4","WebDevMulti","","3","s","s","s","s",sha,"Review it","y"]);
  await run(["3","New Multi","s","s","s","s",sha,"y"]);
  const calls = readFileSync(log,"utf8").trim().split("\n").map(line => JSON.parse(line));
  assert.deepEqual(calls.map(c => c.args[0]), ["templates","build","build"]);
  for (const c of [calls[0],calls[2]]) {
    assert.match(c.body, /Bound retries after an outage/);
    assert.match(c.body, /docs\/postmortems\/outage.md/);
    assert(!c.body.includes("file body excluded"));
    assert.throws(() => readFileSync(c.summary), {code:"ENOENT"});
  }
});

test("Getting Started discovers with either local host and submits the edited selection", async (t) => {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "discovery-")));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  execFileSync("git", ["init", "-q", root]);
  for (const name of ["architecture.md", "unused.md", "new.md"])
    writeFileSync(join(root, name), name);
  const rows = ["architecture.md", "unused.md", "../outside", "missing.md"].map(path => ({path, reason: "Decision record"}));
  const mock = `#!/usr/bin/env node
const fs = require("node:fs");
const args = process.argv.slice(2);
if (process.cwd() !== ${JSON.stringify(root)} || !args.at(-1).includes("Review my design")) process.exit(9);
const data = ${JSON.stringify(JSON.stringify(rows))};
if (args.includes("exec")) fs.writeFileSync(args[args.indexOf("-o")+1], data);
else console.log(data);
`;
  const originalPath = process.env.PATH;
  process.env.PATH = root + ":" + originalPath;
  t.after(() => { process.env.PATH = originalPath; });
  const client = join(root, "client.cjs");
  writeFileSync(client, 'require("node:fs").writeFileSync("sent.json", JSON.stringify(process.argv.slice(2))); console.log(JSON.stringify({answer:"Reviewed"}));');
  for (const [host, pick] of [["claude", "1"], ["codex", "2"]]) {
    writeFileSync(join(root, host), mock, { mode: 0o755 });
    const answers = ["1", "", pick, "Review my design", "2", "new.md", "", "y"];
    await wizardModule.wizard({projectPath:root, cli:[process.execPath, client], guided:true,
      ask: async prompt => { assert.ok(answers.length, prompt); return answers.shift(); }});
    const sent = JSON.parse(readFileSync(join(root, "sent.json")));
    assert.deepEqual(sent.filter((_, i) => sent[i-1] === "--file"), [join(root, "architecture.md"), join(root, "new.md")]);
    assert.match(sent[2], /Review my design/);
    assert.equal(answers.length, 0);

    const webRows = [
      {path: "theme.css", reason: "Design system · checkout spacing", style: "Clean and minimal."},
      {path: "logo.svg", reason: "Icons, images and logos · checkout header", audience: "Unselected suggestion"},
      {path: "handoff.md", reason: "Design decisions · mobile header decision"},
    ];
    for (const {path} of webRows) writeFileSync(join(root, path), path);
    writeFileSync(join(root, host), mock.replace(JSON.stringify(JSON.stringify(rows)), JSON.stringify(JSON.stringify(webRows)))
      .replace('!args.at(-1).includes("Review my design")',
        '!["Review checkout", "Target: checkout", "Design system", "Icons, images and logos", "Design decisions"].every(term => args.at(-1).includes(term))'));
    const webAnswers = ["2", "checkout", pick, "Review checkout", "2", "", "", "", "y"];
    await wizardModule.wizard({projectPath:root, cli:[process.execPath, client], guided:true,
      ask: async prompt => { assert.ok(webAnswers.length, prompt); return webAnswers.shift(); }});
    const webSent = JSON.parse(readFileSync(join(root, "sent.json")));
    assert.deepEqual(webSent.slice(0, 2), ["templates", "WebDevMulti"]);
    assert.deepEqual(webSent.filter((_, i) => webSent[i-1] === "--file"), [join(root, "theme.css"), join(root, "handoff.md")]);
    assert.match(webSent[2], /Desired visual aesthetic: Clean and minimal/);
    assert.doesNotMatch(webSent[2], /Unselected suggestion/);
    assert.deepEqual(webAnswers, []);
  }
});

test("a rejected PNG review preserves CSS and requires fresh consent before resubmission", async t => {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "review-422-")));
  t.after(() => rmSync(root, {recursive:true, force:true}));
  execFileSync("git", ["init", "-q", root]);
  writeFileSync(join(root, "theme.css"), "body { color: navy; }");
  writeFileSync(join(root, "logo.png"), "mock image");
  const client = join(root, "client.cjs");
  writeFileSync(client, `const fs = require('node:fs'), args = process.argv.slice(2);
    fs.appendFileSync('calls', JSON.stringify(args)+'\\n');
    if (args.some(a => a.endsWith('.png'))) { console.error('HTTP 422 · Check the supplied values.'); process.exit(1); }
    console.log(JSON.stringify({answer:'Reviewed'}));`);
  for (const [first, second, expectedCalls] of [["y","n",1], ["y","y",2], ["t","y",1]]) {
    writeFileSync(join(root, "calls"), "");
    const answers = ["2", "", "3", "theme.css", "logo.png", "s", "Review header", "", "", first, second];
    const review = await wizardModule.wizard({projectPath:root, cli:[process.execPath, client],
      ask: async prompt => {assert.ok(answers.length, prompt); return answers.shift();}});
    const calls = readFileSync(join(root, "calls"),"utf8").trim().split("\n").map(line => JSON.parse(line));
    assert.equal(calls.length, expectedCalls);
    if (second === "y") {
      assert.match(calls.at(-1)[2], /source files from a local project checkout/);
      assert.ok(calls.at(-1).includes(join(root, "theme.css")));
      assert.doesNotMatch(JSON.stringify(calls.at(-1)), /logo\.png/);
      assert.doesNotMatch(review.task, /logo\.png/);
      assert.equal(review.question, "Review header");
    }
    assert.deepEqual(answers, []);
  }
});

test("a review without sign-in asks to sign in at the end and sends the same review", async (t) => {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "multi-project-signin-")));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  execFileSync("git", ["init", "-q", root]);
  writeFileSync(join(root, "design-tokens.css"), ":root{--ink:#000}");
  execFileSync("git", ["-C", root, "add", "."]);
  const log = join(root, "calls.jsonl");
  const signedIn = join(root, "signed-in");
  const client = join(root, "client.cjs");
  // Refuses the review until "login" runs, like a client with no saved sign-in.
  writeFileSync(client, `const fs = require("node:fs"), args = process.argv.slice(2);
    fs.appendFileSync(${JSON.stringify(log)}, JSON.stringify(args) + "\\n");
    if (args[0] === "login") { fs.writeFileSync(${JSON.stringify(signedIn)}, ""); process.exit(0); }
    if (!fs.existsSync(${JSON.stringify(signedIn)})) { console.error("Run melitra login to resume."); process.exit(1); }
    console.log(JSON.stringify({answer: "Use the ink token.", reviewer: {name: "WebDevMulti"}}));`);
  const prompts = [];
  const input = ["2", "", "3", "1", "s", "s", "Do the tokens cover the header?", "", "", "y", ""];
  const review = await wizardModule.wizard({
    projectPath: root,
    cli: [process.execPath, client],
    close() {},
    ask: async (prompt) => {
      prompts.push(prompt);
      assert.ok(input.length, prompt);
      return input.shift();
    },
  });
  assert.deepEqual(input, []);
  assert.ok(prompts.at(-1).startsWith("Press Enter to sign in"));
  const calls = readFileSync(log, "utf8").trim().split("\n").map((line) => JSON.parse(line)[0]);
  assert.deepEqual(calls, ["templates", "login", "templates"]);
  assert.equal(review.feedback, "Use the ink token.");
});

test("the review target goes to the assistant, and only local links are read as pages", async (t) => {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "multi-target-")));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  execFileSync("git", ["init", "-q", root]);
  mkdirSync(join(root, "src"));
  writeFileSync(join(root, "src/tokens.css"), ":root{}");
  execFileSync("git", ["-C", root, "add", "."]);
  const input = ["2", "https://example.com/", "the landing page, src/tokens.css", "s", "s", "s"];
  const lines = [];
  t.mock.method(console, "log", (...args) => lines.push(args.join(" ")));
  await wizardModule.wizard({ projectPath: root, preview: true, cli: ["unused"], close() {},
    ask: async (prompt) => { assert.ok(input.length, prompt); return input.shift(); } });
  assert.deepEqual(input, []);
  assert.ok(lines.some((l) => l.startsWith("Use a link to your running app")));
  assert.ok(lines.includes("✓ What to review — the landing page, src/tokens.css"));
  assert.ok(lines.includes("  ✓ What to review · src/tokens.css"));
});

test("long sources are summarized by the assistant and questions stay under 2,000 characters", async (t) => {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "multi-summary-")));
  const originalPath = process.env.PATH;
  t.after(() => { process.env.PATH = originalPath; rmSync(root, { recursive: true, force: true }); });
  execFileSync("git", ["init", "-q", root]);
  mkdirSync(join(root, "src"));
  writeFileSync(join(root, "src/tokens.css"), ":root{--ink:#000}\n".repeat(900));
  writeFileSync(join(root, "src/small.css"), ".a{}");
  execFileSync("git", ["-C", root, "add", "."]);
  // A stand-in Claude Code that records its prompt and returns a summary.
  writeFileSync(join(root, "claude"), `#!/usr/bin/env node
require("node:fs").writeFileSync(${JSON.stringify(join(root, "assistant.txt"))}, process.argv.at(-1));
console.log("Tokens: --ink is #000 at src/tokens.css:1.");`, { mode: 0o755 });
  process.env.PATH = root + delimiter + originalPath;
  const client = join(root, "client.cjs");
  writeFileSync(client, `const fs = require("node:fs"), args = process.argv.slice(2);
    fs.writeFileSync(${JSON.stringify(join(root, "sent.json"))}, JSON.stringify(args.map(a => fs.existsSync(a) ? [a, fs.readFileSync(a, "utf8")] : a)));
    console.log(JSON.stringify({answer: "Use the ink token."}));`);
  const input = ["2", "header in app.tsx", "3", "src/tokens.css, src/small.css", "s", "s", "x".repeat(2001), "Review http://localhost:3000/ on mobile", "Do the tokens cover the header?", "", "", "", "y"];
  const lines = [];
  t.mock.method(console, "log", (...args) => lines.push(args.join(" ")));
  await wizardModule.wizard({ projectPath: root, cli: [process.execPath, client], close() {},
    ask: async (prompt) => { assert.ok(input.length, prompt); return input.shift(); } });
  assert.deepEqual(input, []);
  assert.ok(lines.some((l) => l.startsWith("Keep the review question to 2,000 characters.")));
  assert.match(readFileSync(join(root, "assistant.txt"), "utf8"), /Read only these files: src\/tokens\.css, src\/small\.css/);
  const sent = JSON.parse(readFileSync(join(root, "sent.json"), "utf8"));
  const files = sent.filter((a) => Array.isArray(a));
  assert.equal(files.length, 1);
  assert.match(files[0][1], /^Summary of src\/tokens\.css, src\/small\.css, written by Claude Code\n\nTokens: --ink/);
  assert.match(sent[2], /condenses the checkout files above/);
  assert.ok(lines.some((l) => l.startsWith("Remove the local link from the question.")));
  assert.match(sent[2], /Design system: `src\/tokens\.css`, `src\/small\.css`/);
  assert.match(sent[2], /\nFocus: header in `app\.tsx`\n/);
});
