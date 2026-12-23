#!/usr/bin/env node
import { createRequire } from "node:module";
import { diagnosticsEnabled } from "./diagnostics.js";
import { showReply, terminalReplies } from "./reply.js";
import { parseArgs } from "node:util";
import { session } from "./session.js";
import { history } from "./history.js";
import { stdin, stdout, stderr } from "node:process";
import { readFileSync } from "node:fs";

import { run, askTemplate, hostedMultis, InputRequired } from "./commands.js";
import { builder, grant, installations } from "./access.js";
import { login, logout } from "./login.js";
import { record, type Data } from "./http.js";

import { multiplayer } from "./multiplayer.js";
import { sessionReview } from "./team.js";
import { version } from "./version.js";
import { changeSetting } from "./settings.js";
import { projectWizard } from "./project.js";
import { interactive } from "./guide.js";
import { clean, label, paint, showCredits, status } from "./terminal.js";

const help = `Melitra Multi for Node.js

A Multi is an AI agent shaped by a person's expertise and judgment.

First commands
  melitra           Open the getting-started guide, main menu, or installed Multi chat
  melitra project [PATH] [--preview-only]  Select project sources for a Multi
  melitra project --resume ID  Reopen saved feedback without another paid review
  melitra get-started  Ask a question, review your project and enter multiplayer
  melitra menu      Ask a Multi, check credits, or revisit the guide
  melitra login     Sign in with your Melitra account in the browser
  melitra list      See pre-built, custom, and installed Multis

Commands
  melitra login | logout | credits
  melitra settings [participation MODE | multi NAME | diagnostics on|off | reset] [--project]
  melitra list                         List hosted templates and installed Multis
  melitra templates [NAME "Question"] [--website URL] [--file PATH]  Ask on your own credits
  melitra build sources NAME FILE... --max-credits N
  melitra use access --plugin FILE.zip [--name NAME]
  melitra use access [ID] < private-token.txt
  melitra use list | forget ID | request ID "Question"
  melitra ask [--multi NAME] ["Question" | -] [--stdin]
  melitra ask "Question" [--website URL] [--file PATH] [--diff] [--preview-only]
  melitra feedback [--log FILE]
  melitra multiplayer create NAME MULTI MULTI | list | remove NAME
  melitra ask --multiplayer NAME --max-credits N "Question"
  melitra history [list | show ID | delete ID]
  melitra session [--multi NAME | --resume ID]       Chat with an installed Multi
  melitra build list | create NAME | status NAME | scorecard NAME | share NAME

Use --json for machine-readable results or --events for progress on stderr.`;
async function display(result: Data) {
  if (typeof result.response === "string" || typeof result.answer === "string")
    await showReply(result.response ?? result.answer);
  else if (Array.isArray(result.multis) || Array.isArray(result.templates)) {
    const rows = (result.multis ?? result.templates) as Data[];
    for (const row of rows) {
      let line = label(row.name);
      if (row.description) line += " — " + label(row.description);
      if (row.kind === "template") line += " · hosted template · your credits";
      else if (row.kind === "owned") line += " · your custom Multi · your credits";
      else if (row.id && row.name !== row.id)
        line += " (" + label(row.id) + ")";
      console.log(line);
    }
    if (result.multis && !rows.some((r) => r.kind === "template" || r.kind === "owned"))
      status(
        "To see pre-built Multis available to your account, run melitra login, then melitra templates.",
      );
    else if (!rows.length) status("No published templates available.");
  } else if (typeof result.prompt === "string" && result.cost === 0) {
    if (typeof result.website_url === "string") console.log("Website: " + clean(result.website_url));
    console.log(clean(result.prompt));
  }
  else if (result.remaining != null) showCredits(result);
  else console.log(JSON.stringify(result, null, 2));
}
async function main() {
  const args = process.argv.slice(2);
  const alias: Record<string, string> = {
    "--submit-feedback": "feedback",
    "--login": "login",
    "--list": "list",
  };
  if (Object.hasOwn(alias, args[0])) args[0] = alias[args[0]];
  const { values: v, positionals: p } = parseArgs({
    args,
    allowPositionals: true,
    options: {
      help: { type: "boolean", short: "h" },
      version: { type: "boolean" },
      project: { type: "boolean" },
      resume: { type: "string" },
      pr: { type: "string" },
      commit: { type: "string" },
      multiplayer: { type: "string" },
      board: { type: "string" },
      synthesize: { type: "string" },
      "max-credits": { type: "string" },
      log: { type: "string" },
      "session-review": { type: "string" },
      json: { type: "boolean" },
      events: { type: "boolean" },
      multi: { type: "string" },
      amp: { type: "string" },
      name: { type: "string" },
      plugin: { type: "string" },
      stdin: { type: "boolean" },
      website: { type: "string" },
      file: { type: "string", multiple: true },
      diff: { type: "boolean" },
      "preview-only": { type: "boolean" },
    },
  });
  const [command, step, name, prompt] = p;
  if (v.help || command === "help") {
    console.log(help);
    return;
  }
  if (command === "demo") {
    if (step !== "chowder" || name) throw new Error("Use melitra demo chowder.");
    return createRequire(import.meta.url)("./chowder-demo.cjs").run();
  }
  if (command === "project") {
    if (v.resume !== undefined && (!v.resume || step || v["preview-only"]))
      throw new Error("Use melitra project --resume ID on its own.");
    return projectWizard(step, v["preview-only"], v.resume);
  }
  if (v.version) {
    console.log("melitra " + version);
    return;
  }
  if (v.website !== undefined && (!v.website.trim() || !["ask", "templates"].includes(command) ||
      v.pr || v.commit || v.diff || v.multiplayer || v.board || (command === "templates" && !step)))
    throw new Error("Use --website URL with a single Multi ask or named template.");
  if (command === "multiplayer" || command === "pedalboard")
    return multiplayer(step, name, p.slice(3));
  if (v.board && v.multiplayer)
    throw new Error("Specify one multiplayer session.");
  if ((v.board || v.multiplayer) && (command !== "ask" || v.multi || v.amp))
    throw new Error("Use --multiplayer with ask and omit --multi.");
  const buildSources = command === "build" && step === "sources";
  if ((v.synthesize || (v["max-credits"] && !buildSources)) && !(v.board || v.multiplayer))
    throw new Error("Use --synthesize and --max-credits with --multiplayer.");
  if (command === "feedback" || command === "submit-feedback") {
    if (p.length !== 1)
      throw new Error("Pipe feedback on stdin or supply --log FILE.");
    if (!v.log && stdin.isTTY)
      status(
        "Paste feedback or logs for Melitra support. Remove secrets first. Press Ctrl+D on a new line to send.",
      );
    const message = readFileSync(v.log ?? 0, "utf8").trim();
    if (!message || [...message].length > 20000)
      throw new Error("Send between 1 and 20,000 characters.");
    const result = record(
      await builder(
        "/v1/issue-reports",
        { message, page: "/cli/" + version },
        30000,
      ),
    );
    if (result.status !== "sent")
      throw new Error("Melitra did not confirm receipt of your feedback.");
    status("Feedback sent to Melitra support.");
    return;
  }
  if (v.log) throw new Error("--log requires feedback.");
  if (v["session-review"] || command === "hook") {
    if (
      command !== "hook" ||
      !["claude", "codex"].includes(step) ||
      !v["session-review"] ||
      p.length !== 2
    )
      throw new Error("Invalid session hook.");
    const output = await sessionReview(
      step as "claude" | "codex",
      v["session-review"],
      JSON.parse(readFileSync(0, "utf8")),
    );
    console.log(JSON.stringify(output));
    return;
  }
  if (command === "settings" || command === "configs") {
    if (p.length > 3 || (v.amp && v.multi))
      throw new Error("Unexpected settings arguments.");
    const s = changeSetting(step, name, v.multi ?? v.amp, v.project ?? false);
    const diagnostics = diagnosticsEnabled() ? "on" : "off";
    if (v.json) console.log(JSON.stringify({ ...s, diagnostics }));
    else {
      console.log(
        "Participation · " +
          s.participation +
          " (" +
          s.participationSource +
          ")",
      );
      console.log(
        "Multi · " + (s.amp ?? "Automatic") + " (" + s.ampSource + ")",
      );
      console.log("CLI diagnostics  " + diagnostics);
    }
    return;
  }
  if (v.resume && (command !== "session" || v.multi || v.amp))
    throw new Error("Use --resume ID with session and no selector.");
  if (command === "history") {
    if (p.length > 3) throw new Error("Unexpected arguments.");
    return history(step, name);
  }
  if (v.project) throw new Error("--project requires settings.");
  if (v.multi && v.amp) throw new Error("Specify one Multi selector.");
  if ((v.multi || v.amp) && !["ask", "session"].includes(command))
    throw new Error("--multi requires ask or session.");
  if ((v.name || v.plugin) && !(command === "use" && step === "access"))
    throw new Error("--name and --plugin require use access.");
  if (
    ((v.file && command !== "templates" && !buildSources && !(command === "use" && step === "request")) || v.diff || v.pr || v.commit || v["preview-only"]) &&
    command !== "ask"
  )
    throw new Error("Context flags require ask.");
  if (v.stdin && command !== "ask") throw new Error("--stdin requires ask.");
  const max = (
    {
      login: 1,
      logout: 1,
      credits: 1,
      list: 1,
      templates: 3,
      ask: 2,
      session: 1,
      menu: 1,
      build: buildSources ? Infinity : step === "list" ? 2 : 3,
      use: step === "list" ? 2 : step === "request" ? 4 : 3,
    } as Record<string, number>
  )[command];
  if (max !== undefined && p.length > max)
    throw new Error("Unexpected positional argument.");
  if (command === "get-started") return interactive("guide", session);
  if (command === "menu" || !command) {
    if (!stdin.isTTY || !stdout.isTTY) {
      console.log(help);
      return;
    }
    if (command === "menu" || grant()) return interactive("menu", session);
    if (!installations().length) return interactive("guide", session);
    if (installations().length > 1) return interactive("menu", session);
    return session(installations()[0].id);
  }
  if (command === "session") return session(v.multi ?? v.amp, v.resume);
  if (command === "login") {
    await login();
    status(paint("✓ Signed in to Melitra", "mint"));
    if (stdin.isTTY && stdout.isTTY && !v.json && !v.events)
      return interactive("guide", session);
    return;
  }
  if (command === "logout") {
    await logout();
    console.log("Signed out.");
    return;
  }
  let result: Data;
  const pipe = () => {
    if (stdin.isTTY) throw new InputRequired("Pipe input on stdin.");
    return readFileSync(0, "utf8");
  };
  if (command === "templates") {
    if ((step || v.file) && !name && !v.website)
      throw new InputRequired("Supply a question for the template.");
    result = step
      ? await askTemplate(
          step,
          name === "-" ? pipe() : name ?? "Review this website.",
          terminalReplies() && !v.json && !v.events,
          v.file,
          v.website,
        )
      : {
          templates: (await hostedMultis()).map(
            ({ name, revision_id, description }) => ({
              name,
              revision_id,
              description,
            }),
          ),
        };
  } else {
    const question = command === "ask" ? step ?? (v.website && !v.stdin ? "Review this website." : undefined) : prompt;
    const needPipe =
      (command === "ask" && (v.stdin || !question || question === "-")) ||
      (command === "use" &&
        ((step === "access" && !v.plugin) ||
          (step === "request" && prompt === "-")));
    result = await run(
      command,
      command === "ask" ? undefined : step,
      command === "ask" ? (v.multi ?? v.amp) : name,
      {
        formatted: terminalReplies() && !v.json && !v.events,
        board: v.multiplayer ?? v.board,
        synthesize: v.synthesize,
        maxCredits: Number(v["max-credits"] ?? 0),
        pr: v.pr,
        commit: v.commit,
        files: buildSources ? [...p.slice(3), ...(v.file ?? [])] : v.file,
        website: v.website,
        diff: v.diff,
        previewOnly: v["preview-only"],
        prompt: question,
        stdin: needPipe ? pipe() : undefined,
        plugin: v.plugin,
        multiName: v.name,
        onEvent: (event) => {
          if (v.events) stderr.write(JSON.stringify(event) + "\n");
        },
      },
    );
  }
  if (v.json || v.events) console.log(JSON.stringify(result));
  else await display(result);
}
main().catch((error) => {
  process.exitCode = error instanceof InputRequired ? 3 : 1;
  const message = clean(error instanceof Error ? error.message : error);
  stderr.write(
    (process.argv.includes("--json") || process.argv.includes("--events")
      ? JSON.stringify({ event: "error", code: process.exitCode, message })
      : message) + "\n",
  );
});
