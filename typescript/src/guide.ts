import { showReply } from "./reply.js";
import { promptReader, waitForReview, type InputFrame } from "./prompt.js";
import { stdout } from "node:process";
import { grant, hasSavedGrant, installations } from "./access.js";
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

import { continueReview, guidedProject } from "./project.js";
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
  } = promptReader((line: string) => [
    suggestion && suggestion.startsWith(line) ? [suggestion] : [],
    line,
  ]);
  const question = (text: string, frame?: InputFrame) => read(paint(text, "purple", stdout), frame);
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
        banner("Main menu · " + (hasSavedGrant() ? "Saved sign-in" : "Sign-in needed"));
        console.log(
          "  1  Getting started\n  2  Ask a Multi\n  3  Use Multi with my project\n  4  Multiplayer session with Multis and coding assistants\n  5  Check credits\n  q  Quit\n",
        );
        const choice = (await question("Choose an option: ", { hint: "Choose an option: ", footer: "1–5 select · q quit", dock: true })).toLowerCase();
        if (!choice || choice === "q") return;
        if (choice === "3") {
          const review = await guidedProject(question);
          if (review === "/ask") { screen = "ask"; continue; }
          if (review === "/menu") continue;
          if (review && await continueReview(review, question, () => rl.close(), false) === "/menu") continue;
          return;
        }
        if (choice === "5") {
          await balance();
          continue;
        }
        if (choice === "4") {
          console.log(
            "  1  Work in Claude Code or Codex with your Multis\n  2  Chat in Melitra and invite participants",
          );
          const host = await question("Choose a session [1], or /menu: ");
          if (host === "2") {
            rl.close();
            return chat();
          }
          if (host === "/menu") continue;
          if (host && host !== "1") {
            status("Choose a listed session.");
            continue;
          }
          screen = "host";
        } else if (choice === "2") screen = "ask";
        else if (choice === "1") screen = "guide";
        else {
          status("Choose 1 through 5, or q to quit.");
          continue;
        }
      }
      const guided = screen === "guide";
      if (guided) banner("Getting started · " + (hasSavedGrant() ? "Saved sign-in" : "Sign-in needed"));
      if (!grant()) {
        if (guided) progress(0);
        status("Sign-in opens in your browser.");
        const answer = await question(
          "Press Enter to sign in, /menu for options, or q to quit: ",
          { hint: "Press Enter to sign in, /menu for options, or q to quit: ", footer: "Enter sign in · q quit · /menu", dock: true },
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
        console.log("Current folder · " + JSON.stringify(process.cwd()));
        let pick: string;
        do {
          pick = (await question("Which project would you like to review? ", {
            hint: "Which project would you like to review?",
            footer: "Enter this folder · p change folder · a Ask without a project · /menu",
          })).trim().toLowerCase();
        } while (!["", "p", "a", "ask", "/menu"].includes(pick));
        if (pick === "/menu") { screen = "menu"; continue; }
        if (pick === "a" || pick === "ask") { screen = "ask"; continue; }
        const review = await guidedProject(question, pick === "p");
        if (review === "/ask") { screen = "ask"; continue; }
        if (review === "/menu") { screen = "menu"; continue; }
        if (!review) return;
        progress(4);
        if (await continueReview(review, question, () => rl.close(), true) === "/menu") {
          screen = "menu";
          continue;
        }
        return;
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
        const input = await question("Multi number [1], or q to quit: ", { hint: "Multi number [1], or q to quit: ", footer: "Enter select · q quit" });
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
      suggestion = label(choice.suggested_prompt ?? "");
      const prompt = await question("Ask a question (1 credit) ❯ ", {
        hint: suggestion || "Ask " + label(choice.name) + " a question",
        footer: (suggestion ? "Tab use suggestion · " : "") + "Enter send (1 credit) · empty Enter finish",
      });
      suggestion = "";
      if (!prompt) return;
      if (prompt === "/menu") {
        screen = "menu";
        continue;
      }
      console.log(("✓ Question · " + label(prompt)).slice(0, stdout.columns || 80));
      const answer = await waitForReview(label(choice.name), () =>
        invokeTemplate(choice, prompt, true),
      );
      console.log("✓ Feedback ready");
      await showReply(answer.answer, question);
      await balance();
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
