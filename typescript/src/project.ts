import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import { promptReader, type InputFrame } from "./prompt.js";
import { session } from "./session.js";
import { launchTeam, type Member } from "./team.js";
import { showReply } from "./reply.js";
import { label, paint, progress } from "./terminal.js";

const wizard = createRequire(import.meta.url)("./project-wizard.cjs");
type Ask = (message: string, frame?: InputFrame) => Promise<string>;
type Review = {
  cwd: string;
  reviewer: Member;
  question: string;
  feedback: string;
  task: string;
  resumeId?: string;
  comparePage?: boolean;
  pages?: string[];
};

// The Multi sees only the end of each assistant reply, so shared code must be short.
export const shareCode = (multi: string) =>
  "\nYour replies are shared with " + multi + ", which sees only the last 2,500 characters of each reply. " +
  "When " + multi + " asks to see project code, end your reply with the most relevant excerpts and their file paths, " +
  "within that limit. Never share secrets, credentials or environment files.";

// Offer a new branch so the Multi's changes stay apart from work already on the current one.
export async function offerBranch(goal: string, ask: Ask) {
  const git = (...args: string[]) => spawnSync("git", args, { encoding: "utf8" });
  const current = git("branch", "--show-current");
  const branch = current.status === 0 ? current.stdout.trim() : "";
  if (!branch) return;
  const pending = git("status", "--porcelain").stdout.split("\n").filter(Boolean).length;
  console.log("Changes will go on branch " + branch +
    (pending ? ", which has " + pending + " uncommitted file" + (pending === 1 ? "" : "s") : "") + ".");
  const name = "multi/" + (goal.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40).replace(/-+$/, "") || "review");
  const question = "Put the changes on a new branch, " + name + "? [y/N] ";
  if (!/^y(es)?$/i.test((await ask(question, { hint: question.trim(), footer: "y new branch · Enter stay" })).trim())) return;
  const result = git("switch", "-c", name);
  console.log(result.status === 0
    ? "Switched to " + name + "." + (pending ? " Uncommitted files came along." : "")
    : "Could not create the branch: " + ((result.stderr || "").trim() || name));
}

export async function projectWizard(location?: string, preview = false, resume?: string) {
  const review = resume ? wizard.loadReview(resume) : await wizard.main(location, preview, [
    process.execPath,
    process.argv[1],
  ]);
  if (!review) return;
  const reader = promptReader(() => [[], ""]);
  try {
    await continueReview(
      review,
      reader.question,
      () => reader.rl.close(),
      false,
    );
  } finally {
    reader.rl.close();
  }
}

export function guidedProject(ask: Ask, chooseFolder = false): Promise<Review | "/menu" | "/ask" | undefined> {
  return wizard.wizard({
    cli: [process.execPath, process.argv[1]],
    ask,
    guided: true,
    chooseFolder,
  });
}

export async function continueReview(
  review: Review,
  ask: Ask,
  close: () => void,
  guided: boolean,
  display = true,
) {
  const multi = review.reviewer;
  if (display) {
    console.log(paint(multi.name + " feedback", "gold", process.stdout));
    await showReply(review.feedback, ask);
  }
  console.log("Multiplayer session · " + multi.name + " · " + review.cwd);
  console.log(
    "1  Open Claude Code with this feedback\n2  Open Codex with this feedback\n3  Stay in Melitra with the Multi",
  );
  let choice: string;
  do {
    choice = (await ask("Choose a participant [3], or q to finish: ", { hint: "Choose a participant [3], or q to finish: ", footer: "Enter Multi only · q finish · /menu" }))
      .trim()
      .toLowerCase();
  } while (!["", "1", "2", "3", "q", "/menu"].includes(choice));
  if (choice === "q" || choice === "/menu") return choice;
  const original = process.cwd();
  try {
    process.chdir(review.cwd);
    if (choice === "1" || choice === "2") {
      const host = choice === "1" ? "claude" : "codex";
      if (guided) progress(5);
      const out = process.stdout;
      console.log("\n" + paint("◆ IMPLEMENTATION", "gold", out) + " · " +
        paint(label(process.cwd()), "mint", out));
      const assistant = host === "claude" ? "Claude Code" : "Codex";
      console.log(paint(assistant + " will receive the question and feedback, implement the applicable changes here, and run project checks.", "mint", out));
      console.log(paint(label(multi.name) + " can review each shared turn for ", "purple", out) +
        paint("one credit.", "gold", out) + "\n");
      const consent = (await ask("Proceed with implementation? [y/N] ", { hint: "Proceed with implementation? [y/N]", footer: "y start · Enter decline · /menu" })).trim();
      if (consent === "/menu") return consent;
      if (/^y(es)?$/i.test(consent)) {
        await offerBranch(review.question, ask);
        let task = review.task;
        const share = "Let " + assistant + " share short code excerpts with " + label(multi.name) + " when asked? [y/N] ";
        if (/^y(es)?$/i.test((await ask(share, { hint: share.trim(), footer: "y share · Enter keep code private" })).trim()))
          task += shareCode(multi.name);
        let comparison;
        if (review.comparePage) {
          comparison = await wizard.comparisonSetup(review.cwd, ask, review.pages ?? []);
          if (comparison === "/menu") return "/menu";
          if (comparison) console.log("The assistant will link the finished comparison in its reply.");
        }
        if (review.resumeId) console.log("Resume this feedback: melitra project --resume " + review.resumeId);
        const started = await launchTeam(
          host,
          [multi],
          task + (comparison?.handoff ?? ""),
          guided,
          close,
        );
        if (started === false) process.exitCode = 1;
        if (!started && review.resumeId)
          console.error("[handoff_incomplete] To reopen the saved feedback without another project review, run melitra project --resume " + review.resumeId);
        if (started && comparison) wizard.finishComparison(comparison);
      }
      return;
    }
    close();
    await session("template/" + multi.revision_id, undefined, [
      { role: "user", content: review.question },
      { role: "assistant", content: review.feedback },
    ]);
  } finally {
    process.chdir(original);
  }
}
