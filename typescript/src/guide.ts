import { showReply } from "./reply.js";
import { promptReader } from "./prompt.js";
import { stdout } from "node:process";
import { grant, installations } from "./access.js";
import { invokeTemplate, run, templates } from "./commands.js";
import { login } from "./login.js";
import {
  banner,
  clean,
  label,
  paint,
  progress,
  showCredits,
  status,
  working,
} from "./terminal.js";

import { chooseTeam } from "./team.js";
type Screen = "guide" | "ask" | "menu" | "host";
export async function interactive(
  start: Screen,
  chat: (id?: string) => Promise<void>,
) {
  let screen = start;
  let suggestion = "";
  const {
    rl,
    closed,
    question: read,
  } = promptReader((line) => [
    suggestion && suggestion.startsWith(line) ? [suggestion] : [],
    line,
  ]);
  const question = (text: string) => read(paint(text, "purple", stdout));
  const teamPrompt = async (message: string, draft?: string) => {
    suggestion = draft ?? "";
    if (suggestion)
      console.log(
        "Type your task or press Tab to use the suggestion.\nEnter starts the session. Leave empty to finish.\n" +
          paint(suggestion, "muted", stdout),
      );
    try {
      return await question(message);
    } finally {
      suggestion = "";
    }
  };
  async function balance() {
    try {
      showCredits(await run("credits"));
    } catch {
      status("Credit balance unavailable. Run melitra credits to check again.");
    }
  }
  try {
    while (!closed.signal.aborted) {
      if (screen === "menu") {
        banner("Main menu");
        console.log(
          "  1  Ask one Multi\n  2  Work in Claude Code or Codex with your Multis\n  3  Chat in Melitra and invite Multis or a coding assistant\n  4  Check credits\n  5  Getting-started guide\n  q  Quit\n",
        );
        const choice = (await question("Choose an option: ")).toLowerCase();
        if (!choice || choice === "q") return;
        if (choice === "4") {
          await balance();
          continue;
        }
        if (choice === "3") {
          rl.close();
          return chat();
        }
        if (!["1", "2", "5"].includes(choice)) {
          status("Choose 1 through 5, or q to quit.");
          continue;
        }
        screen = choice === "1" ? "ask" : choice === "2" ? "host" : "guide";
      }
      const guided = screen === "guide";
      if (guided) banner("Getting started");
      if (!grant()) {
        if (guided) progress(0);
        status("Sign-in opens in your browser.");
        const answer = await question(
          "Press Enter to sign in, /menu for options, or q to quit: ",
        );
        if (answer.toLowerCase() === "q") return;
        if (answer === "/menu") {
          screen = "menu";
          continue;
        }
        if (answer) continue;
        await login();
        status(paint("✓ Signed in to Melitra", "mint"));
      }
      if (guided) {
        progress(1);
        await balance();
      }
      if (screen === "ask" && installations().length) {
        const local = installations();
        console.log("  1. Browse pre-built Multis");
        local.forEach((r, i) =>
          console.log("  " + (i + 2) + ". " + label(r.name) + " (installed)"),
        );
        const pick = await question("Choose a Multi [1], or /menu: ");
        if (pick === "/menu") {
          screen = "menu";
          continue;
        }
        if (pick && pick !== "1") {
          const item = local[Number(pick) - 2];
          if (!item) {
            status("Choose a listed Multi.");
            continue;
          }
          const prompt = await question("Your question, or /menu: ");
          if (prompt && prompt !== "/menu")
            await showReply(
              (
                await run("ask", undefined, item.id, {
                  prompt,
                  formatted: true,
                })
              ).response,
              question,
            );
          screen = "menu";
          continue;
        }
      }
      const catalog = await working("Listing published templates", templates);
      if (!catalog.length) {
        status("No published templates available.");
        return;
      }
      if (screen === "host") {
        if (
          (await chooseTeam(catalog, teamPrompt, false, () => rl.close())) ===
          "/menu"
        ) {
          screen = "menu";
          continue;
        }
        return;
      }
      status("Choose a pre-built Multi");
      catalog.forEach((row, i) =>
        console.log(
          "  " +
            (i + 1) +
            ". " +
            label(row.name) +
            (row.description ? " — " + label(row.description) : ""),
        ),
      );
      let choice;
      for (;;) {
        const input = await question("Multi number [1], or q to quit: ");
        if (input.toLowerCase() === "q") return;
        if (input === "/menu") break;
        choice = catalog[Number(input || "1") - 1];
        if (choice) break;
        status("Choose a number from 1 to " + catalog.length + ", or q.");
      }
      if (!choice) {
        screen = "menu";
        continue;
      }
      if (guided) progress(2);
      suggestion = label(choice.suggested_prompt ?? "");
      if (suggestion)
        console.log(
          "Type a question or press Tab to use the suggestion.\nEnter sends (1 credit). Leave empty to finish.\n" +
            paint(suggestion, "muted", stdout),
        );
      const prompt = await question(
        suggestion
          ? "❯ "
          : "Ask a question (1 credit), or press Enter to finish: ",
      );
      suggestion = "";
      if (!prompt) return;
      if (prompt === "/menu") {
        screen = "menu";
        continue;
      }
      const answer = await working("Asking " + label(choice.name), () =>
        invokeTemplate(choice, prompt, true),
      );
      await showReply(answer.answer, question);
      if (guided) progress(3);
      await balance();
      if (
        guided &&
        (await chooseTeam(catalog, teamPrompt, true, () => rl.close())) !==
          "/menu"
      )
        return;
      screen = "menu";
    }
  } catch (e) {
    if (
      !(closed.signal.aborted && e instanceof Error && e.name === "AbortError")
    )
      throw e;
  } finally {
    rl.close();
  }
}
