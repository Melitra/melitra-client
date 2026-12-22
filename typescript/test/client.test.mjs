import test from "node:test";
import assert from "node:assert/strict";
import { multi, MelitraError } from "../dist/index.js";

const reply = {
  response: "answer",
  model: "model",
  request_id: "req",
  configuration_version: "rev",
  conversation_id: "thread",
};
const id = "a".repeat(32);
function mock(t, ...responses) {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, opts) => {
    calls.push({ url, opts, body: opts.body && JSON.parse(opts.body) });
    const [body, status = 200] = responses.shift();
    return Response.json(body, { status });
  });
  return calls;
}
test("Multi asks once, commits successful turns, and recovers accepted results by job ID", async (t) => {
  const calls = mock(
    t,
    [reply],
    [{ job_id: id, status: "completed" }, 202],
    [{ job_id: id, status: "completed", result: reply }],
  );
  const client = multi("Reviewer", { apiKey: "dev" });
  assert.equal((await client.ask("hello")).text, "answer");
  assert.equal((await client.ask("and now?")).requestId, "req");
  assert.equal(client.lastJobId, id);
  assert.equal(calls.length, 3);
  assert.equal(calls[1].body.conversation_id, "thread");
  assert.deepEqual(calls[1].body.messages.slice(0, 2), [
    { role: "user", content: "hello" },
    { role: "assistant", content: "answer" },
  ]);
  assert.match(calls[1].body.messages[2].content, /Melitra response guide/);
  assert.equal(calls[2].url, "https://api.melitra.com/v1/jobs/" + id);
  client.close();
  await assert.rejects(client.ask("closed"), MelitraError);
});
test("failed requests leave history unchanged and never retry generation", async (t) => {
  const calls = mock(t, [{}, 429], [reply]);
  const client = multi("Reviewer", { apiKey: "dev" });
  await assert.rejects(
    client.ask("first"),
    (e) => e instanceof MelitraError && e.statusCode === 429,
  );
  await client.ask("second");
  assert.equal(calls.length, 2);
  assert.equal(calls[1].body.messages.length, 1);
  assert.equal(calls[0].opts.redirect, "manual");
});
test("vanilla requests remain independent", async (t) => {
  const calls = mock(t, [reply], [reply]);
  const client = multi("Reviewer", { apiKey: "dev", variant: "vanilla" });
  await client.ask("a");
  await client.ask("b");
  assert.deepEqual(calls[1].body.messages, [{ role: "user", content: "b" }]);
  assert.equal(calls[1].body.conversation_id, undefined);
});
test("report calibrations bind revision and Studio uses canonical endpoints", async (t) => {
  const report = {
    id: "report_" + id,
    revision: 1,
    summary: { id: "s", text: "summary" },
    comments: [],
    next_steps: [],
  };
  const calls = mock(
    t,
    [report],
    [{ report: { ...report, revision: 2 } }],
    [{ id: "ws_" + id }],
  );
  const client = multi("Reviewer", { apiKey: "dev" });
  const saved = await client.review("material");
  await saved.calibrate({ rating: "up", revision: 99 });
  assert.equal(calls[1].body.revision, 1);
  assert.equal(saved.toJSON().revision, 2);
  await client.bootstrap();
  assert.deepEqual(calls[2].body, { name: "Reviewer" });
});
test("rejects invalid origins before using an API key", () => {
  for (const baseURL of [
    "http://melitra.com",
    "https://user@example.org",
    "https://example.org/path",
  ]) {
    assert.throws(() => multi("Reviewer", { apiKey: "dev", baseURL }));
  }
});
test("pinned grants and caller-funded templates use different credentials and endpoints", async (t) => {
  const { mkdtempSync, writeFileSync, mkdirSync, rmSync } = await import(
    "node:fs"
  );
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const { spawnSync } = await import("node:child_process");
  const home = mkdtempSync(join(tmpdir(), "melitra-interop-"));
  t.after(() => rmSync(home, { recursive: true, force: true }));
  const root = join(home, ".melitra");
  const revision = "skill_" + id,
    parent = "multi_" + id;
  const secret = "amp_trial_" + "z".repeat(43),
    caller = "mbc_" + "c".repeat(43);
  for (const folder of ["access", "multi-ids", "amp-names"])
    mkdirSync(join(root, folder), { recursive: true, mode: 0o700 });
  for (const [path, value] of [
    ["access/" + revision, secret],
    ["amp-names/" + revision, "Reviewer"],
    ["multi-ids/" + revision, parent],
    ["builder-token", caller],
  ]) {
    writeFileSync(join(root, path), value, { mode: 0o600 });
  }
  const asset = join(home, "mark.png");
  writeFileSync(asset, Buffer.from("iVBORw0KGgo=", "base64"));
  const code = `
    import assert from 'node:assert/strict';
    import {multi} from './dist/index.js';
    import {askTemplate, run} from './dist/commands.js';
    const owned = {kind:'owned',available:true,name:'Genius Researcher · 7cb7168b',id:'skill_'+'a'.repeat(24)+'7cb7168b'};
    const calls = [];
    globalThis.fetch = async(url,options)=>{
      calls.push({url,options});
      return Response.json(url.endsWith('/companion-amps') ? {amps:[{kind:'template',available:true,published:true,name:'Template',id:${JSON.stringify(revision)}}, owned, {...owned, available:false, name:'Unavailable'}]} :
        {response:'shared answer',answer:'template answer'});
    };
    assert.equal((await multi('Reviewer').ask('hello')).text,'shared answer');
    assert.equal(calls[0].url,'https://api.melitra.com/v1/multis/${parent}/revisions/${revision}/invoke');
    assert.equal(calls[0].options.headers.Authorization,'Bearer ${secret}');
    assert.equal(calls[0].options.headers['X-Melitra-Caller-Authorization'],'Bearer ${caller}');
    assert.equal((await askTemplate('Template','hello')).answer,'template answer');
    assert.equal(calls[2].options.headers.Authorization,'Bearer ${caller}');
    assert.equal(JSON.parse(calls[2].options.body).published_template_only,true);
    const {multis} = await run('list');
    assert.deepEqual(multis.map(row => [row.name, row.kind]), [['Template','template'], [owned.name,'owned']]);
    assert.equal((await askTemplate(owned.name,'hello',false,[${JSON.stringify(asset)}],'https://example.org/design')).answer,'template answer');
    assert.equal(calls[5].url,'https://api.melitra.com/v1/builder/companion-amps/'+owned.id+'/invoke');
    const body = JSON.parse(calls[5].options.body);
    assert.equal(body.published_template_only,false);
    assert.equal(body.website_url,'https://example.org/design');
    assert.deepEqual(body.attachment,{format:'png',data:'iVBORw0KGgo='});
  `;
  const p = spawnSync(process.execPath, ["--input-type=module", "-e", code], {
    encoding: "utf8",
    env: {
      ...process.env,
      HOME: home,
      MELITRA_API_KEY: "unused",
      MELITRA_BASE_URL: "https://unused.invalid",
    },
  });
  assert.equal(p.status, 0, p.stderr);
});

test("images over 3.75 MB are refused before sending", async (t) => {
  const { attach } = await import("../dist/context.js");
  const { mkdtempSync, writeFileSync, rmSync } = await import("node:fs");
  const { join } = await import("node:path");
  const { tmpdir } = await import("node:os");
  const dir = mkdtempSync(join(tmpdir(), "melitra-image-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const png = Buffer.from("89504e470d0a1a0a", "hex");
  writeFileSync(join(dir, "big.png"), Buffer.concat([png, Buffer.alloc(3_750_001 - png.length)]));
  writeFileSync(join(dir, "ok.png"), Buffer.concat([png, Buffer.alloc(3_750_000 - png.length)]));
  assert.throws(() => attach("Review it.", [join(dir, "big.png")]), /big\.png is larger than 3\.75 MB/);
  assert.doesNotThrow(() => attach("Review it.", [join(dir, "ok.png")]));
});
