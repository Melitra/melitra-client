// A paced, offline walkthrough for recording. All content is fixture data.
const { stdin, stdout } = require("node:process");
const fs = require("node:fs");
const path = require("node:path");
const { bee, promptReader, waitForReview } = require("./inline-terminal.cjs");

const colors = { gold: 214, mint: 79, purple: 141, muted: 245, navy: 24, cream: 230 };
const color = (text, tone) => process.env.NO_COLOR === undefined && stdout.isTTY
  ? "\x1b[38;5;" + colors[tone] + "m" + text + "\x1b[0m" : text;
const reviews = [
  ["Harbor Spoon", "Waterfront", "4.8", "Briny broth and tender clams."],
  ["North End Kettle", "North End", "4.6", "Peppery, with diced potato."],
  ["Beacon Chowder House", "Beacon Hill", "4.4", "Creamy with a smoky finish."],
];
function comparison() {
  if (process.env.TERM_PROGRAM === "iTerm.app" && !process.env.TMUX && stdout.isTTY) {
    const png = fs.readFileSync(path.join(__dirname, "chowder-comparison.png"));
    stdout.write("\x1b]1337;File=inline=1;width=100%;height=" + Math.max(6, (stdout.rows || 25) - 9) +
      ";preserveAspectRatio=1:" + png.toString("base64") + "\x07\n");
    return;
  }
  const width = Math.min(42, Math.floor(((stdout.columns || 80) - 3) / 2));
  const before = ["BEFORE", "Boston Chowder Log", "All neighborhoods", ""];
  const after = ["AFTER", "≈  Boston Chowder Log", "All neighborhoods ▾", ""];
  for (const [name, neighborhood, rating, note] of reviews) {
    before.push(name, neighborhood + " · Rating " + rating, note, "");
    after.push(neighborhood.toUpperCase(), name.padEnd(Math.max(name.length + 1, width - 5)) + "★ " + rating, note, "");
  }
  const renderAfter = (text, index) => color(text, index === 1 ? "gold" : index % 4 === 0 ? "mint" : "cream");
  if (width < 30) {
    console.log(before.join("\n") + "\n" + after.map(renderAfter).join("\n"));
    return;
  }
  for (let i = 0; i < before.length; i++) {
    console.log(before[i].padEnd(width) + color(" │ ", "muted") + renderAfter(after[i], i));
  }
}

async function run() {
  if (!(stdin.isTTY && stdout.isTTY)) throw Error("Run melitra demo chowder in an interactive terminal.");
  const { question, rl } = promptReader();
  const screen = (name) => {
    stdout.write("\x1b[2J\x1b[H");
    console.log(color("MELITRA  ·  WEBDEVMULTI", "gold") + color("   /   OFFLINE DEMO\n", "muted"));
    console.log(name + "\n");
  };
  async function next(hint = "Press Enter to continue") {
    const answer = await question(hint + " ", { hint, footer: "Enter continue · q quit" });
    return answer.toLowerCase() !== "q";
  }
  try {
    screen("Boston Chowder Log");
    console.log(bee(process.env.NO_COLOR === undefined).join("\n"));
    console.log("\nReview a Boston chowder app, then compare the same page before and after.\n");
    if (!await next("Press Enter to start the walkthrough")) return;
    const sources = [
      ["Design system", "chowder-style-guide.pdf"],
      ["Icons, images and logos", "assets/chowder-bowl.svg"],
      ["Designer conversations", "docs/ux-design-chat.md"],
    ];
    for (const [i, [title, file]] of sources.entries()) {
      screen("◆ SOURCE " + (i + 1) + "/3 · " + title.toUpperCase());
      console.log("Boston Chowder Log · local checkout\n\n  1. " + file + " (suggested)\n");
      if (!await next("Use " + file + "?")) return;
    }
    screen("◆ REVIEW QUESTION");
    console.log("Make the chowder reviews easier to compare by neighborhood and rating.\n");
    if (!await next("Send the sample sources for demo feedback?")) return;
    await waitForReview("WebDevMulti", () => new Promise(resolve => setTimeout(resolve, 3100)));
    screen("✓ Feedback ready");
    console.log(color("Next steps", "mint") + "\n\n  1. Apply the bowl mark and harbor palette from the style guide.\n  2. Put the neighborhood above each restaurant and align the ratings.\n");
    if (!await next("Continue to the Codex handoff?")) return;
    screen("◆ IMPLEMENTATION · boston-chowder");
    console.log(color("Codex will receive the question and WebDevMulti feedback.", "mint"));
    console.log(color("This recording uses a simulated edit of /reviews.", "purple") + "\n");
    const consent = await question("Proceed with the simulated change? [y/N] ", {
      hint: "Proceed with the simulated change? [y/N]", footer: "y apply demo change · Enter decline",
    });
    if (!/^y(es)?$/i.test(consent)) return;
    screen("✓ Demo change applied");
    console.log("Boston Chowder Log · /reviews\nBefore and after captures are ready.\n");
    if (!await next("Show the side-by-side comparison?")) return;
    screen("Boston Chowder Log  ·  /reviews");
    comparison();
    await question("\nPress Enter to finish the recording. ");
  } finally {
    rl.close();
    stdin.pause();
  }
}
module.exports = { run };
if (require.main === module) run().catch(error => {
  if (error.name !== "AbortError") { console.error(error.message); process.exitCode = 1; }
});
