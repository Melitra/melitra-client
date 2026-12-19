import test from "node:test";
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import {
  mkdtempSync,
  mkdirSync,
  writeFileSync,
  readFileSync,
  rmSync,
  realpathSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { once } from "node:events";
import { mayShare } from "../dist/participation.js";
const cli = fileURLToPath(new URL("../dist/cli.js", import.meta.url));
const fixtureId = "skill_" + "a".repeat(32);
const fakeGrant = "mbc_" + "a".repeat(43);
function fixture(t) {
  const home = mkdtempSync(join(tmpdir(), "melitra-node-guide-"));
  mkdirSync(join(home, ".melitra"), { mode: 0o700 });
  t.after(() => rmSync(home, { recursive: true, force: true }));
  return home;
}
test(
  "signed-in guide covers all five Python stages and launches only the selected host",
  { timeout: 10000 },
  async (t) => {
    const home = fixture(t);
    writeFileSync(join(home, ".melitra/builder-token"), fakeGrant, {
      mode: 0o600,
    });
    const hostLog = join(home, "host.json");
    writeFileSync(
      join(home, "codex"),
      "#!/usr/bin/env node\nrequire('node:fs').writeFileSync(process.env.HOST_LOG,JSON.stringify(process.argv.slice(2)));",
      { mode: 0o700 },
    );
    const mock = join(home, "local-test.mjs");
    writeFileSync(
      mock,
      `
    for(const s of [process.stdin,process.stdout,process.stderr]) Object.defineProperty(s,"isTTY",{value:true});
    for(const s of [process.stdout,process.stderr]) Object.assign(s,{columns:100,rows:32});
    globalThis.fetch=async(url,options)=>{
      if(url.endsWith('/companion-amps'))return Response.json({amps:[{id:'${fixtureId}',name:'ChiefTechnicalMulti',published:true,available:true,kind:'template',suggested_prompt:'Review my plan.'}]});
      if(url.endsWith('access?stage=login'))return Response.json({authorized:true,compute_mode:'melitra'});
      if(url.endsWith('/credits'))return Response.json({remaining:5,used:1});
      if(url.endsWith('/invoke') && JSON.parse(options.body).published_template_only && JSON.parse(options.body).prompt.startsWith('What should I test?\\nA second line.'))return Response.json({answer:'Here is a review.'});
      throw new Error('Unexpected request');
    };`,
    );
    const child = spawn(process.execPath, ["--import", mock, cli], {
      env: {
        ...process.env,
        HOME: home,
        NO_COLOR: "1",
        TERM: "xterm",
        HOST_LOG: hostLog,
        PATH: home + ":" + process.env.PATH,
      },
      stdio: "pipe",
    });
    t.after(() => child.kill());
    let transcript = "",
      position = 0;
    const prompts = [
      ["Choose an option: ", "5"],
      ["Multi number [1], or q to quit: ", "1"],
      ["❯ ", "\x1b[200~What should I test?\nA second line.\x1b[201~"],
      ["Choose a host, /menu, or press Enter to finish: ", "2"],
      ["Select Multis, /menu, or press Enter to finish: ", "1"],
      ["Opening task, or Enter to finish: ", "Review my plan."],
    ];
    function chunk(data) {
      transcript += data;
      if (prompts[position] && transcript.includes(prompts[position][0])) {
        child.stdin.write(prompts[position++][1] + "\r");
      }
    }
    child.stdout.on("data", chunk);
    child.stderr.on("data", chunk);
    const [code] = await once(child, "close");
    assert.equal(code, 0, transcript);
    assert.equal(position, prompts.length);
    assert.match(transcript, /Getting started  ■■■■■  5\/5 complete/);
    assert.match(transcript, /Here is a review/);
    assert.match(transcript, /▄███▄▄████/);
    const args = JSON.parse(readFileSync(hostLog, "utf8"));
    assert(args.some((a) => a.includes("hooks.UserPromptSubmit")));
    assert(args.some((a) => a.includes("hooks.Stop")));
    assert.deepEqual(args.slice(-2), ["--", "Review my plan."]);
  },
);
test("team review claims each paid turn once and respects participation off", async (t) => {
  const home = fixture(t);
  const folder = mkdtempSync(join(realpathSync(tmpdir()), "melitra-session-"));
  t.after(() => rmSync(folder, { recursive: true, force: true }));
  const file = join(folder, "review.json");
  writeFileSync(
    file,
    JSON.stringify({
      team: [{ revision_id: fixtureId, name: "Reviewer" }],
      suggestion: "Study the plan.",
    }),
  );
  writeFileSync(join(home, ".melitra/builder-token"), fakeGrant, {
    mode: 0o600,
  });
  const p = spawnSync(
    process.execPath,
    [
      "--input-type=module",
      "-e",
      `
    import assert from "node:assert/strict";
    import {sessionReview} from "./dist/team.js";
    import {changeSetting} from "./dist/settings.js";
    let paid=0;
    globalThis.fetch=async()=>{paid++;return Response.json({answer:"Test the recovery flow."});};
    const invoke=(kind,extra={})=>sessionReview("codex",process.env.MELITRA_SESSION_REVIEW,{session_id:"local",turn_id:"1",hook_event_name:kind,...extra});
    await invoke("UserPromptSubmit",{prompt:"Review this plan."});
    assert.equal((await invoke("Stop",{last_assistant_message:"My proposed design."})).decision,"block");
    await invoke("Stop"); await invoke("UserPromptSubmit",{prompt:"Review this plan."});await invoke("Stop");
    await invoke("UserPromptSubmit",{turn_id:"2",prompt:"Review this plan and keep this private."}); await invoke("Stop",{turn_id:"2"});
    changeSetting("participation","off",undefined,false);
    await invoke("UserPromptSubmit",{turn_id:"3",prompt:"Review this plan."});await invoke("Stop",{turn_id:"3"});
    assert.equal(paid,1);
  `,
    ],
    {
      env: { ...process.env, HOME: home, MELITRA_SESSION_REVIEW: file },
      encoding: "utf8",
    },
  );
  assert.equal(p.status, 0, p.stderr);
});
test("local sharing rules honor named opt-outs and credentials", () => {
  for (const text of [
    "skip @Reviewer",
    "do not involve Reviewer",
    "token=private",
    "keep it local",
  ])
    assert.equal(mayShare(text, ["Reviewer"]), false);
  assert.equal(
    mayShare("Review the proposed architecture.", ["Reviewer"]),
    true,
  );
});
test("saved sessions preserve Python schema and reject stale edits", (t) => {
  const home = fixture(t);
  const p = spawnSync(
    process.execPath,
    [
      "--input-type=module",
      "-e",
      `
    import assert from 'node:assert/strict';
    import {saveSession,loadSession} from './dist/history.js';
    const first=await saveSession('${fixtureId}',[{role:'user',content:'Question'},{role:'assistant',content:'Answer'}]);
    assert.deepEqual(await loadSession(first.id),first);
    await saveSession(first.primary,first.turns,first);
    await assert.rejects(saveSession(first.primary,first.turns,first),/changed/);
  `,
    ],
    { env: { ...process.env, HOME: home }, encoding: "utf8" },
  );
  assert.equal(p.status, 0, p.stderr);
  const ls = spawnSync(process.execPath, [cli, "history"], {
    env: { ...process.env, HOME: home },
    encoding: "utf8",
  });
  assert.match(ls.stdout, /1 Q&A/);
});
test("signed-out guide renders Amplie at normal widths and a compact banner in narrow terminals", async (t) => {
  for (const width of [90, 32]) {
    const home = fixture(t);
    const preload = join(home, "tty.mjs");
    writeFileSync(
      preload,
      `
      for(const s of [process.stdin,process.stdout,process.stderr])Object.defineProperty(s,'isTTY',{value:true});
      for(const s of [process.stdout,process.stderr])Object.assign(s,{columns:${width},rows:30});
      globalThis.fetch=()=>{throw new Error('Unexpected network request');};
    `,
    );
    const child = spawn(process.execPath, ["--import", preload, cli], {
      env: { ...process.env, HOME: home, NO_COLOR: "1", TERM: "xterm" },
      stdio: "pipe",
    });
    t.after(() => child.kill());
    let output = "",
      guided = false,
      menu = false;
    const receive = (chunk) => {
      output += chunk;
      if (!guided && output.includes("q to quit:")) {
        guided = true;
        child.stdin.write("/menu\r");
      }
      if (!menu && output.includes("Choose an option:")) {
        menu = true;
        child.stdin.write("q\r");
      }
    };
    child.stderr.on("data", receive);
    child.stdout.on("data", receive);
    const [code] = await once(child, "close");
    assert.equal(code, 0, output);
    assert.match(output, /▄███▄▄████/);
    assert.match(output.split("Press Enter to sign in")[1], /▄███▄▄████/);
    assert.match(output, /Getting started  □□□□□  0\/5 complete/);
    assert(menu);
  }
});
test("shared multiplayer sessions require a full per-question budget before any paid call", (t) => {
  const home = fixture(t);
  const testCode = `
    import assert from 'node:assert/strict';
    import {install} from './dist/access.js';
    import {multiplayer} from './dist/multiplayer.js';
    import {run} from './dist/index.js';
    for(const c of ['a','b'])install('skill_'+c.repeat(32),'amp_trial_'+c.repeat(43),c);
    multiplayer('create','Team',['a','b']);
    let calls=0;
    globalThis.fetch=async()=>{calls++;return Response.json({response:'reply'});};
    const opts={board:'team',prompt:'Review the plan',synthesize:'a'};
    await assert.rejects(run('ask',undefined,undefined,{...opts,maxCredits:2}),/3 creator credits/);
    assert.equal(calls,0);
    const result=await run('ask',undefined,undefined,{...opts,maxCredits:3});
    assert.equal(calls,3);assert.equal(result.credits_requested,3);assert.equal(result.complete,true);
  `;
  const p = spawnSync(
    process.execPath,
    ["--input-type=module", "-e", testCode],
    { encoding: "utf8", env: { ...process.env, HOME: home } },
  );
  assert.equal(p.status, 0, p.stderr);
});
test(
  "the idle menu displays Amplie with the Python palette before the first keystroke",
  { timeout: 10000 },
  async (t) => {
    for (const [depth, colors] of [
      [24, ["38;2;248;175;42", "38;2;255;231;162", "38;2;137;88;35"]],
      [8, ["38;5;214", "38;5;223", "38;5;94"]],
    ]) {
      const home = fixture(t);
      const preload = join(home, "menu-tty.mjs");
      writeFileSync(
        preload,
        `
      for(const s of [process.stdin,process.stdout,process.stderr])Object.defineProperty(s,"isTTY",{value:true});
      for(const s of [process.stdout,process.stderr])Object.assign(s,{columns:80,rows:30,getColorDepth:()=>${depth}});
    `,
      );
      const env = { ...process.env, HOME: home, TERM: "xterm-256color" };
      delete env.NO_COLOR;
      const child = spawn(
        process.execPath,
        ["--import", preload, cli, "menu"],
        { env, stdio: "pipe" },
      );
      t.after(() => child.kill());
      let output = "",
        art = "",
        quit = false;
      child.stderr.on("data", (data) => {
        art += data;
      });
      child.stdout.on("data", (data) => {
        output += data;
        if (!quit && output.includes("Choose an option:")) {
          quit = true;
          child.stdin.write("q\r");
        }
      });
      const [code] = await once(child, "close");
      assert.equal(code, 0);
      assert(art.includes("Main menu"));
      const goldFill = colors[0].replace("38;", "48;");
      assert(art.includes("\x1b[" + colors[0] + ";" + goldFill + "m▀\x1b[0m"));
      for (const color of colors)
        assert(
          art.includes(color) || art.includes(color.replace("38;", "48;")),
        );
      assert(!art.includes("\x1b[J"));
    }
  },
);
