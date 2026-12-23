import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawn, spawnSync } from "node:child_process";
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
import { guideFixture } from "./project-guide-fixture.mjs";
const cli = fileURLToPath(new URL("../dist/cli.js", import.meta.url));
const fixtureId = "skill_" + "a".repeat(32);
const fakeGrant = "mbc_" + "a".repeat(43);
function fixture(t) {
  const home = mkdtempSync(join(tmpdir(), "melitra-node-guide-"));
  mkdirSync(join(home, ".melitra"), { mode: 0o700 });
  t.after(() => rmSync(home, { recursive: true, force: true }));
  return home;
}
for (const host of ["codex", "claude"])
  test(
    "approved project feedback opens " + host + " with the reviewing Multi",
    { timeout: 10000 },
    async (t) => {
      const home = fixture(t);
      writeFileSync(join(home, ".melitra/builder-token"), fakeGrant, {
        mode: 0o600,
      });
      const web = host === "claude";
      const multi = web ? "WebDevMulti" : "ChiefTechnicalMulti";
      const source = web ? "tokens.css" : "README.md";
      const checkout = host === "claude" ? join(home, "another repo") : home;
      execFileSync("git", ["init", "-q", checkout]);
      writeFileSync(
        join(checkout, source),
        "A project for testing.".repeat(3000),
      );
      execFileSync("git", ["-C", checkout, "add", source]);
      const hostLog = join(home, "host.json");
      writeFileSync(
        join(home, host),
        "#!/usr/bin/env node\nrequire('node:fs').writeFileSync(process.env.HOST_LOG,JSON.stringify({args:process.argv.slice(2),cwd:process.cwd(),team:JSON.parse(require('node:fs').readFileSync(process.env.MELITRA_SESSION_REVIEW)).team}));" + (web ? "process.exit(1);" : ""),
        { mode: 0o700 },
      );
      const mock = join(home, "local-test.mjs");
      writeFileSync(
        mock,
        `
    for(const s of [process.stdin,process.stdout,process.stderr]) Object.defineProperty(s,"isTTY",{value:true});
    for(const s of [process.stdout,process.stderr]) Object.assign(s,{columns:100,rows:32});
    globalThis.fetch=async(url,options)=>{
      if(url.endsWith('/cli/project-review-guide/1/${web ? "webdev" : "general"}'))return Response.json(${JSON.stringify(guideFixture(web ? "webdev" : "general"))});
      if(url.endsWith('/companion-amps'))return Response.json({amps:[{id:'${fixtureId}',name:'${multi}',published:true,available:true,kind:'template',suggested_prompt:'Review my plan.'}]});
      if(url.endsWith('access?stage=login'))return Response.json({authorized:true,compute_mode:'melitra'});
      if(url.endsWith('/credits'))return Response.json({remaining:5,used:1});
      if(url.endsWith('/invoke') && JSON.parse(options.body).published_template_only && JSON.parse(options.body).prompt.startsWith('What should I test?\\nA second line.'))return Response.json({answer:'Here is a review.'});
      if(url.endsWith('/invoke') && JSON.parse(options.body).prompt.includes('[Excerpt ends here]') && [...JSON.parse(options.body).prompt].length <= 12000)return Response.json({answer:'Use the project README.'});
      throw new Error('Unexpected request');
    };`,
      );
      const child = spawn(process.execPath, [cli], {
        cwd: home,
        env: {
          ...process.env,
          HOME: home,
          NO_COLOR: "1",
          TERM: "xterm",
          HOST_LOG: hostLog,
          MELITRA_SUMMARIZE: "0",
          NODE_OPTIONS: "--import=" + mock,
          PATH: home + ":" + process.env.PATH,
        },
        stdio: "pipe",
      });
      t.after(() => child.kill());
      let transcript = "",
        position = 0;
      const prompts = [
        ["Choose an option: ", "1"],
        ["Which project would you like to review?", host === "claude" ? "p" : ""],
        ...(host === "claude" ? [["Paste or drop a local project folder", "missing"],
          ["Could not open a Git checkout there.", '"another repo"']] : []),
        ["Choose a Multi [1]: ", web ? "2" : "1"],
        ["What to review", ""],
        ["Find sources with [", "3"],
        ["(suggested)", "1"],
        ...(web ? [
          ["Which visual asset", "s"], ["Optional: anything that explains why", "s"],
        ] : [
          ["Which guide explains how to build", "s"],
          ["Which instructions should coding", "s"],
          ["Which file explains how the system", "s"],
          ["Which incident or past change", "s"],
        ]),
        [
          "What would you like " + multi + " to review?",
          "Review the README.",
        ],
        ...(web ? [["Which visual direction?", "Neon cyberpunk."], ["Who will use it?", "First-time visitors."]] : []),
        ["Send these sources for feedback using one credit?", "y"],
        ["Choose a participant [3]", host === "codex" ? "2" : "1"],
        ["Proceed with implementation? [y/N]", "y"],
        ["Put the changes on a new branch, multi/review-the-readme?", ""],
        ["share short code excerpts with", "y"],
        ...(web ? [["No running project page found", "s"]] : []),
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
      assert.equal(code, web ? 1 : 0, transcript);
      assert.equal(position, prompts.length);
      assert.match(transcript, /Getting started  ■■■■■■  6\/6 complete/);
      assert.match(
        transcript,
        /1  Getting started\s+2  Ask a Multi\s+3  Use Multi with my project\s+4  Multiplayer session with Multis and coding assistants/,
      );
      assert(
        transcript.indexOf(" shortened: ") >= 0 &&
          transcript.indexOf(" shortened: ") <
            transcript.indexOf("Send these sources for feedback"),
      );
      assert.match(transcript, /─{99}/);
      assert.doesNotMatch(transcript, /[╭╰]─+[╮╯]/);
      assert.ok(transcript.includes("Waiting for " + multi + " · 0s"));
      assert.match(transcript, /✓ Feedback ready/);
      assert.match(transcript, /✓ Opening (Codex|Claude Code) in /);
      assert.doesNotMatch(transcript, /Ask a question \(1 credit\)/);
      assert.match(transcript, /Use the project README/);
      assert.match(transcript, /▄███▄▄████/);
      const { args, cwd, team } = JSON.parse(readFileSync(hostLog, "utf8"));
      assert(transcript.includes("Current folder · " + JSON.stringify(realpathSync(home))));
      assert.equal(realpathSync(cwd), realpathSync(checkout));
      assert.deepEqual(team, [
        {
          name: multi,
          revision_id: fixtureId,
          kind: "template",
        },
      ]);
      assert(args.some((a) => a.includes("UserPromptSubmit")));
      assert(args.some((a) => a.includes("Stop")));
      assert.equal(args.at(-2), "--");
      assert.match(args.at(-1), /Use the project README/);
      if (web) {
        assert.match(args.at(-1), /Desired visual aesthetic: Neon cyberpunk./);
        assert.match(args.at(-1), /Audience: First-time visitors./);
        assert.match(transcript, /◆ DESIRED VISUAL AESTHETIC/);
        assert.match(transcript, /◆ AUDIENCE/);
        assert.match(transcript, /No, exit/);
        assert.match(transcript, /\[handoff_incomplete\].*melitra project --resume/);
      }
      const id = transcript.match(/melitra project --resume ([a-f0-9-]{36})/)[1];
      const resumed = spawnSync(process.execPath, [cli, "project", "--resume", id], {
        cwd: home, env: {...process.env, HOME: home}, input: "q\n", encoding: "utf8", timeout: 5000,
      });
      assert.equal(resumed.status, 0, resumed.stderr);
      assert.match(resumed.stdout, /Use the project README/);
      assert.doesNotMatch(resumed.stdout, /Send these sources for feedback/);
      assert.match(args.at(-1), /Fixture implementation instructions/);
      assert.match(args.at(-1), /last 2,500 characters of each reply/);
      assert.match(transcript, /Changes will go on branch /);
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
    const feedback = await invoke("Stop",{last_assistant_message:"My proposed design."});
    assert.equal(feedback.decision,undefined);
    assert.match(feedback.systemMessage,/Reviewer.*Test the recovery flow/s);
    await invoke("Stop"); await invoke("UserPromptSubmit",{prompt:"Review this plan."});await invoke("Stop");
    const next = await invoke("UserPromptSubmit",{turn_id:"followup",prompt:"Apply the feedback."});
    assert.match(next.hookSpecificOutput.additionalContext,/Test the recovery flow/);
    const second = await invoke("Stop",{turn_id:"followup",last_assistant_message:"Done."});
    assert.equal(second.decision,undefined);
    assert.match(second.systemMessage,/Test the recovery flow/);
    assert.deepEqual(await invoke("UserPromptSubmit",{turn_id:"2",prompt:"Review this plan and keep this private."}),{}); await invoke("Stop",{turn_id:"2"});
    changeSetting("participation","off",undefined,false);
    await invoke("UserPromptSubmit",{turn_id:"3",prompt:"Review this plan."});await invoke("Stop",{turn_id:"3"});
    assert.equal(paid,2);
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
    assert.match(output, /Getting started  □□□□□□  0\/6 complete/);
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
      for(const s of [process.stdout,process.stderr])Object.assign(s,{columns:132,rows:30,getColorDepth:()=>${depth}});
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
      assert(art.includes("Main menu · Sign-in needed"));
      assert(output.includes("\x1b[27;1H"));
      assert(output.includes("─".repeat(131)));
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
