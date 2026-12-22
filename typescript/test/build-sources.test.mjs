import assert from "node:assert/strict";
import {copyFileSync, mkdtempSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import test from "node:test";

test("Build imports both PDFs and text, checks the budget and queues the three selected sources", async t => {
  const home = mkdtempSync(join(tmpdir(), "melitra-build-files-"));
  const previous = process.env.HOME;
  process.env.HOME = home;
  t.after(() => { process.env.HOME = previous; rmSync(home, {recursive:true, force:true}); });
  const {storeGrant} = await import("../dist/access.js");
  const {run} = await import("../dist/commands.js");
  storeGrant("mbc_" + "a".repeat(43), "melitra-desktop-" + "b".repeat(64));
  const files = ["one.pdf","two.pdf","notes.txt"].map(name => join(home,name));
  for (const file of files.slice(0,2)) copyFileSync(new URL("../../tests/fixtures/source-note.pdf", import.meta.url),file);
  writeFileSync(files[2],"Third source");
  const ws = {id:"ws_" + "1".repeat(32),name:"Sample"};
  const companion = {id:"artifact_" + "2".repeat(32),name:"amp-companion.json",source_queue_enabled:true,text:'{"stage":"sources","sources":[]}'};
  const uploads=[], queued=[];
  t.mock.method(globalThis, "fetch", async(url, options) => {
    const path = new URL(url).pathname;
    if (path.endsWith("/access")) return Response.json({authorized:true, compute_mode:"melitra"});
    if (path.endsWith("/credits")) return Response.json({plan:"basic"});
    if (path.endsWith("/workspaces")) return Response.json([ws]);
    if (path.endsWith("/artifacts") && options.method === "GET") return Response.json([companion]);
    if (path.endsWith(companion.id)) return Response.json(companion);
    if (path.endsWith("/artifacts")) {
      uploads.push(JSON.parse(options.body));
      return Response.json({id:"artifact_" + String(uploads.length).padStart(32,"0")});
    }
    if (path.endsWith("/process")) { queued.push(path); return Response.json({status:"source_pending"}); }
    throw Error("Unexpected endpoint " + path);
  });
  await assert.rejects(run("build","sources","Sample",{files,maxCredits:2}), /at least 3/);
  assert.equal(uploads.length,0);
  assert.equal((await run("build","sources","Sample",{files,maxCredits:3})).queued,3);
  for(const row of uploads.slice(0,2)) assert.match(row.text,/First page: sample intake.[\s\S]+Second page: sample review./);
  assert.equal(uploads[2].text,"Third source");
  assert.equal(queued.length,3);
});
