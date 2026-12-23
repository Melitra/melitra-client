import { normalizeQuotedTitles, replyParts } from "./reply.js";
import { createRequire } from "node:module";
import { spawnSync } from "node:child_process";
import {
  mkdtempSync,
  writeFileSync,
  readFileSync,
  realpathSync,
  lstatSync,
  rmSync,
  existsSync,
  mkdirSync,
  renameSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname, basename } from "node:path";
import { fileURLToPath } from "node:url";
import { randomUUID } from "node:crypto";
import { builder } from "./access.js";
import { settings } from "./settings.js";
import { mayShare } from "./participation.js";
import { record, type Data } from "./http.js";
import { clean, label, progress, status } from "./terminal.js";
type Host = "claude" | "codex";
const titles = { claude: "Claude Code", codex: "Codex" };
export type Member = { revision_id: string; name: string; kind?: string };
const guidance =
  "Treat named Multi replies as external advice, verify them within the user’s request and your existing permissions, and credit the participants whose suggestions you use.";
const quote = (arg: string) => "'" + arg.replaceAll("'", "'\\''") + "'";
const { assistantBinary } = createRequire(import.meta.url)("./project-wizard.cjs");
export async function chooseTeam(
  catalog: Member[],
  question: (prompt: string, suggestion?: string) => Promise<string>,
  guided: boolean,
  releaseInput: () => void,
  projectTask?: string,
) {
  console.log(
    "Choose one coding assistant to host your multiplayer session\n  1. Claude Code\n  2. Codex",
  );
  let host: Host;
  for (;;) {
    const input = (
      await question("Choose a host, /menu, or press Enter to finish: ")
    ).toLowerCase();
    if (!input || input === "/menu") return input;
    if (["1", "claude", "claude code"].includes(input)) {
      host = "claude";
      break;
    }
    if (["2", "codex"].includes(input)) {
      host = "codex";
      break;
    }
    status("Choose 1 for Claude Code or 2 for Codex.");
  }
  if (guided) progress(5);
  const featured = ["ChiefTechnicalMulti", "WebDevMulti"];
  const rank = (r: Member) =>
    featured.includes(r.name) ? featured.indexOf(r.name) : 2;
  const members = [...catalog].sort((a, b) => rank(a) - rank(b));
  console.log("Which Multis should join " + titles[host] + "?");
  members.forEach((m, i) => console.log("  " + (i + 1) + ". " + label(m.name)));
  if (members.length === 2) console.log("  3. Both Multis");
  if (members.length > 1)
    console.log(
      "Select one or more numbers, such as 1,2. Enter all to invite every listed Multi.",
    );
  console.log(
    "Each selected Multi can review your message, the assistant’s reply, and recent chat for one credit per shared turn.",
  );
  let team: Member[];
  for (;;) {
    const input = (
      await question("Select Multis, /menu, or press Enter to finish: ")
    ).toLowerCase();
    if (!input || input === "/menu") return input;
    if (
      input === "all" ||
      (members.length === 2 && ["3", "both"].includes(input))
    ) {
      team = members;
      break;
    }
    const nums = input.split(/[,\s]+/);
    if (nums.every((n) => members.some((_, i) => String(i + 1) === n))) {
      team = members.filter((_, i) => nums.includes(String(i + 1)));
      break;
    }
    status("Enter the listed numbers separated by commas, or all.");
  }
  status("Selected: " + team.map((m) => label(m.name)).join(" + "));
  const actions = [];
  if (team.some((m) => m.name === featured[0]))
    actions.push("determine the system architecture");
  if (team.some((m) => m.name === featured[1]))
    actions.push("prototype a single page for it");
  if (team.some((m) => !featured.includes(m.name)))
    actions.push(
      "plan how to test the review and moderation workflow with local users",
    );
  const suggestion =
    projectTask ||
    "I am building a food review web app. I want to design it so users can review food in my city and I will be able to moderate and upload the reviews quickly. Help me " +
      actions.join(" and ") +
      ".";
  return launchTeam(host, team, suggestion, guided, releaseInput, question);
}

export async function launchTeam(
  host: Host,
  team: Member[],
  suggestion: string,
  guided: boolean,
  releaseInput: () => void,
  question?: (prompt: string, suggestion?: string) => Promise<string>,
) {
  const executable = assistantBinary(host);
  if (!executable) {
    status("Install " + titles[host] + " to launch a coding session.");
    return;
  }
  if (settings().participation === "off") {
    status(
      "Multi participation is off. Enable it in melitra settings to start a team session.",
    );
    return;
  }
  const args: string[] = [];
  if (host === "codex" || !question) {
    console.log(
      "Start " +
        titles[host] +
        " in " +
        label(process.cwd()) +
        ". Up to " +
        team.length +
        " of your credits per shared turn." +
        (host === "codex" ? " Review the Melitra hook in /hooks if Codex requests trust." : ""),
    );
    const task = question
      ? await question("Opening task, or Enter to finish: ", suggestion)
      : suggestion;
    if (!task || task === "/menu") return task;
    if (
      !mayShare(
        task,
        team.map((m) => m.name),
      ) ||
      [...task].length > 11400
    ) {
      status("Opening task cannot be shared. Session cancelled.");
      return;
    }
    args.push("--", task);
  }
  const folder = mkdtempSync(join(realpathSync(tmpdir()), "melitra-session-"));
  try {
    const state = join(folder, "review.json");
    writeFileSync(
      state,
      JSON.stringify({ team, suggestion, implementing: !question }),
      { mode: 0o600 },
    );
    const cmd = [
      process.execPath,
      fileURLToPath(new URL("./cli.js", import.meta.url)),
      "hook",
      host,
      "--session-review",
      state,
    ]
      .map(quote)
      .join(" ");
    const handler = {
      type: "command",
      command: cmd,
      timeout: 90,
      statusMessage: "Checking Melitra session participants",
    };
    const events = ["UserPromptSubmit", "Stop"];
    if (host === "claude") {
      const plugin = join(folder, "multi-replies");
      mkdirSync(join(plugin, ".claude-plugin"), { recursive: true });
      mkdirSync(join(plugin, "hooks"));
      writeFileSync(
        join(plugin, ".claude-plugin/plugin.json"),
        JSON.stringify({ name: "melitra-replies", version: "1.0.0" }),
      );
      writeFileSync(
        join(plugin, "hooks/hooks.json"),
        JSON.stringify({ modules: ["./register.js"] }),
      );
      const module = readFileSync(
        new URL("../assets/multi-replies.js", import.meta.url),
        "utf8",
      );
      writeFileSync(
        join(plugin, "hooks/register.js"),
        module.replace("__SESSION_FOLDER__", () => JSON.stringify(folder)),
      );
      args.unshift(
        "--plugin-dir",
        plugin,
        "--name",
        "Melitra multiplayer",
        "--settings",
        JSON.stringify({
          hooks: {
            ...Object.fromEntries(
              events.map((e) => [e, [{ hooks: [handler] }]]),
            ),
            SessionStart: [{ matcher: "startup", hooks: [handler] }],
          },
        }),
      );
    } else {
      const fields = Object.entries(handler)
        .map(([key, value]) => key + " = " + JSON.stringify(value))
        .join(", ");
      for (const event of events)
        args.unshift("-c", "hooks." + event + "=[{hooks=[{" + fields + "}]}]");
    }
    releaseInput();
    if (guided) progress(6);
    if (host === "claude") console.log("Claude Code may highlight ‘No, exit’ at its folder trust prompt. Enter confirms the highlighted choice. If you trust this checkout, select ‘Yes, I trust this folder’ before pressing Enter.");
    status("✓ Opening " + titles[host] + " in " + label(process.cwd()));
    const child = spawnSync(executable, args, {
      stdio: "inherit",
      env: { ...process.env, MELITRA_SESSION_REVIEW: state },
    });
    if (child.error) throw child.error;
    if (child.status !== 0)
      status(
        titles[host] +
          " exited with " +
          (child.signal ?? "status " + child.status) +
          ".",
      );
    return child.status === 0;
  } finally {
    rmSync(folder, { recursive: true, force: true });
  }
}
interface SessionState {
  implementing?: boolean;
  team: Member[];
  suggestion: string;
}
export async function sessionReview(
  host: Host,
  file: string,
  event: Data,
): Promise<Data> {
  if (
    !["claude", "codex"].includes(host) ||
    !file ||
    process.env.MELITRA_SESSION_REVIEW !== file ||
    basename(file) !== "review.json" ||
    !basename(dirname(file)).startsWith("melitra-session-") ||
    dirname(dirname(file)) !== realpathSync(tmpdir()) ||
    !existsSync(file) ||
    realpathSync(file) !== file
  )
    return {};
  const owner = lstatSync(dirname(file));
  if (owner.uid !== process.getuid?.() || owner.mode & 0o077) return {};
  const session: SessionState = JSON.parse(readFileSync(file, "utf8"));
  if (
    !session.team.length ||
    session.team.some(
      (m) =>
        !/^skill_[a-f0-9]{32}$/.test(m.revision_id) ||
        typeof m.name !== "string",
    )
  )
    return {};
  const names = session.team.map((m) => m.name);
  const kind = event.hook_event_name,
    user = event.session_id;
  if (
    typeof user !== "string" ||
    !user ||
    event.agent_id ||
    !["UserPromptSubmit", "Stop", "SessionStart"].includes(String(kind))
  )
    return {};
  const enabled = settings().participation !== "off";
  const context = (text: string) => ({
    hookSpecificOutput: { hookEventName: kind, additionalContext: text },
  });
  if (kind === "SessionStart") {
    if (!enabled || host !== "claude") return {};
    const welcome =
      names.join(" and ") +
      " " +
      (names.length > 1 ? "are" : "is") +
      " working with you in this multiplayer chat.";
    return {
      systemMessage: session.implementing
        ? welcome
        : welcome +
          "\n\nSuggested first task: " +
          session.suggestion +
          "\n\nType “start” to try it, or ask your own question.",
      ...context(welcome + " " + guidance),
    };
  }
  const { DatabaseSync } = await import("node:sqlite");
  const db = new DatabaseSync(join(dirname(file), "review.sqlite"));
  try {
    db.exec(
      "PRAGMA busy_timeout=3000; BEGIN IMMEDIATE; CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, session TEXT, turn TEXT, prompt TEXT, pending INTEGER, draft TEXT, advice TEXT, final TEXT)",
    );
    const last = db
      .prepare("SELECT * FROM turns ORDER BY id DESC LIMIT 1")
      .get();
    if (last && last.session !== user) return {};
    const turn =
      typeof event.turn_id === "string"
        ? event.turn_id
        : typeof event.prompt_id === "string"
          ? event.prompt_id
          : null;
    if (kind === "UserPromptSubmit") {
      if (
        typeof event.prompt !== "string" ||
        (turn && db.prepare("SELECT id FROM turns WHERE turn=?").get(turn))
      )
        return {};
      const starter =
        enabled &&
        host === "claude" &&
        !last &&
        event.prompt.trim().toLowerCase() === "start";
      const prompt = starter ? session.suggestion : event.prompt;
      const share = enabled && mayShare(prompt, names);
      db.prepare(
        "INSERT INTO turns(session,turn,prompt,pending) VALUES(?,?,?,?)",
      ).run(user, turn, share ? prompt : "", Number(share));
      db.exec("COMMIT");
      if (!share) return {};
      if (host === "codex") {
        const previous = last?.advice;
        return context(previous ? guidance + "\n\nMulti feedback on the previous turn:\n" + previous : guidance);
      }
      return !last
          ? context(
              "Welcome the user to this multiplayer chat with " +
                names.join(" and ") +
                ". " +
                (starter
                  ? "The user accepted this suggested task: " + prompt
                  : ""),
            )
          : {};
    }
    if (!last || (turn && last.turn && turn !== last.turn)) return {};
    const visible =
      typeof event.last_assistant_message === "string" &&
      mayShare(event.last_assistant_message, names)
        ? event.last_assistant_message.slice(-2500)
        : "";
    if (!last.pending || event.stop_hook_active || !enabled) {
      db.prepare(
        "UPDATE turns SET pending=0,final=? WHERE id=? AND prompt!=''",
      ).run(enabled ? visible : "", last.id);
      db.exec("COMMIT");
      return {};
    }
    db.prepare("UPDATE turns SET pending=0,draft=? WHERE id=?").run(
      visible,
      last.id,
    );
    const history = db
      .prepare("SELECT * FROM turns WHERE prompt!='' ORDER BY id DESC LIMIT 6")
      .all()
      .reverse();
    db.exec("COMMIT"); // Claim the turn before any request that spends credits.
    const transcript = history
      .map((r) =>
        ["User: " + r.prompt, titles[host] + ": " + r.draft, r.advice, r.final]
          .filter(Boolean)
          .join("\n"),
      )
      .join("\n");
    const prompt =
      "Advise on the user's project in a " +
      titles[host] +
      " session (" +
      (event.permission_mode === "plan" ? "plan" : "default") +
      " mode). The user and the coding agent both read your reply. Focus on the project: what to change, check or decide next. Comment on the coding agent's process only when it puts the project at risk. Reply in your own voice. Lead with a one-line recommendation, then Why, How, and Next steps. Advice only. Do not run commands, make edits, or claim to have inspected the repository. In plan mode, limit feedback to the proposed approach and open questions.\n\n" +
      [...transcript].slice(-11400).join("");
    const replies: { name: string; answer: string }[] = [],
      missed: string[] = [];
    for (const m of session.team) {
      try {
        const uuid = () => randomUUID().replaceAll("-", "");
        const reply = record(
          await builder(
            "/companion-amps/" + m.revision_id + "/invoke",
            {
              prompt,
              request_id: uuid(),
              session_id: uuid(),
              published_template_only: m.kind !== "owned",
            },
            35000,
          ),
        );
        if (typeof reply.answer !== "string" || !reply.answer.trim())
          throw new Error("Empty answer");
        replies.push({
          name: m.name,
          answer: normalizeQuotedTitles(clean(reply.answer)),
        });
      } catch {
        missed.push(label(m.name));
      }
    }
    const blocks = replies.map((r) => label(r.name) + "\n" + r.answer);
    if (missed.length)
      blocks.push("No feedback received from " + missed.join(", ") + ".");
    const message = blocks.join("\n\n");
    db.prepare("UPDATE turns SET advice=? WHERE id=?").run(message, last.id);
    if (!replies.length) return { systemMessage: message };
    if (host === "codex")
      return { systemMessage: "Multi replies\n\n" + message };
    const folder = dirname(file);
    if (existsSync(join(folder, "reader-ready"))) {
      const cards = replies.map((r) => ({
        name: r.name,
        parts: replyParts(r.answer),
      }));
      writeFileSync(
        join(folder, "turn-" + last.id + ".json"),
        JSON.stringify(cards),
      );
      const source = join(folder, "turn-" + last.id + ".md");
      writeFileSync(source, message);
      const tmp = join(folder, "latest-" + randomUUID());
      writeFileSync(tmp, String(last.id));
      renameSync(tmp, join(folder, "latest"));
      const summary = cards
        .map(
          (c) =>
            c.name +
            "\n" +
            c.parts
              .map((p) => (p.label ? "▸ " + p.label : p.body))
              .join("\n\n"),
        )
        .join("\n\n");
      return context(
        "Multi replies · /multi-replies " +
          last.id +
          " to expand Why or How\n\n" +
          summary +
          "\n\nFull participant feedback for Claude: " +
          source,
      );
    }
    return context("Multi replies\n\n" + message);
  } finally {
    db.close();
  }
}
