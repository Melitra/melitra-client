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
  comparePage?: boolean;
};

export async function projectWizard(location?: string, preview = false) {
  const review = await wizard.main(location, preview, [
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
        let comparison;
        if (review.comparePage) {
          comparison = await wizard.comparisonSetup(review.cwd, ask);
          if (comparison === "/menu") return "/menu";
          if (comparison) console.log("The assistant will link the finished comparison in its reply.");
        }
        const started = await launchTeam(
          host,
          [multi],
          review.task + (comparison?.handoff ?? ""),
          guided,
          close,
        );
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
