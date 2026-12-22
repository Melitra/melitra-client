import { version } from "./version.js";
import { stderr, stdout } from "node:process";

import { createRequire } from "node:module";
const { width, bee, colorCode, flight }: {
  width: number;
  bee(color: boolean): string[];
  colorCode(rgb: string, background?: boolean, depth?: number): string;
  flight(art: string[], cols: number, tick: number): string[];
} = createRequire(import.meta.url)("./inline-terminal.cjs");
const tones = {
  gold: "248;163;26",
  mint: "61;219;160",
  muted: "180;180;180",
  purple: "175;135;255",
  track: "70;70;70",
  red: "255;95;95",
};
function enabled(stream: NodeJS.WriteStream = stderr) {
  return (
    stream.isTTY &&
    process.env.TERM !== "dumb" &&
    process.env.NO_COLOR === undefined
  );
}
export function paint(
  text: string,
  tone: keyof typeof tones,
  stream: NodeJS.WriteStream = stderr,
) {
  if (!enabled(stream)) return text;
  const basic = {gold: 93, mint: 92, purple: 95, muted: 37, track: 90, red: 91};
  const depth = stream.getColorDepth?.() ?? 24;
  const code = depth < 8 ? basic[tone] : colorCode(tones[tone], false, depth);
  return "\x1b[" + code + "m" + text + "\x1b[0m";
}
export function clean(v: unknown) {
  return String(v).replace(/\p{C}/gu, (c) =>
    c === "\n" || c === "\t" ? c : "",
  );
}
export function label(v: unknown) {
  return clean(v).replace(/[\n\t]/g, " ");
}
export function status(text: string) {
  stderr.write(text + "\n");
}
export function banner(subtitle: string) {
  const title = "Melitra Multi  v" + version;
  const folder = label(process.cwd());
  const columns = stderr.columns || 80;
  status("");
  if (
    !stderr.isTTY ||
    columns < width + 3 + Math.max(title.length, subtitle.length)
  ) {
    if (stderr.isTTY) bee(enabled(stderr)).forEach(status);
    [title, subtitle, folder].forEach(status);
  } else {
    const details = [title, subtitle];
    if (folder.length <= columns - width - 3) details.push(folder);
    const art = bee(enabled(stderr));
    const offset = Math.floor((art.length - details.length) / 2);
    art.forEach((line, i) =>
      status(line + (details[i - offset] ? "   " + details[i - offset] : "")),
    );
    if (details.length === 2) status(folder);
  }
  status("");
}
const steps = [
  "Sign in to Melitra",
  "Choose your project",
  "Select a Multi and sources",
  "Review your project",
  "Choose a coding assistant",
  "Start multiplayer session with Multis",
];
export function progress(done: number) {
  const bar =
    paint("■".repeat(done), "mint") +
    paint("□".repeat(steps.length - done), "muted");
  status(
    "\nGetting started  " +
      bar +
      "  " +
      done +
      "/" +
      steps.length +
      " complete",
  );
  steps.forEach((step, i) =>
    status(
      "  " +
        (i < done
          ? paint("✓", "mint") + " " + step
          : i === done
            ? paint("› " + step, "gold")
            : paint("○ " + step, "muted")),
    ),
  );
  if (done < steps.length)
    status("Type /menu at any guide prompt to open the main menu.");
}
export function showCredits(data: Record<string, unknown>) {
  status(
    paint("Credits  ", "gold") +
      label(data.used) +
      " used · " +
      label(data.remaining) +
      " left",
  );
  const total = Number(
    data.limit ?? Number(data.used) + Number(data.remaining),
  );
  if (enabled(stderr) && total > 0) {
    const size = Math.max(0, Math.min(50, stderr.columns - 2));
    const used = Math.round(
      (size * Math.max(0, Math.min(total, Number(data.used)))) / total,
    );
    status(
      paint("━".repeat(used), "gold") + paint("━".repeat(size - used), "track"),
    );
  }
}
export async function working<T>(text: string, action: () => Promise<T>) {
  if (!enabled(stderr) || !stdout.isTTY) return action();
  const started = Date.now();
  let previous = 0,
    tick = 0;
  const art = bee(true);
  const timer = setInterval(() => {
    const cols = Math.max(1, stderr.columns - 2);
    const elapsed = Date.now() - started;
    const rows: string[] = [];
    if (cols >= width && stderr.rows >= art.length + 3 && elapsed >= 400) {
      rows.push(...flight(art, cols, tick++));
    }
    const seconds = cols >= 24 ? "  " + Math.floor(elapsed / 1000) + "s" : "";
    const title = text.slice(0, cols - seconds.length);
    const pad = rows.length
      ? Math.max(0, Math.floor((cols - title.length - seconds.length) / 2))
      : 0;
    rows.push(" ".repeat(pad) + paint(title, "gold") + paint(seconds, "muted"));
    if (previous && previous !== rows.length) stderr.write("\r\x1b[J");
    stderr.write(
      "\r" +
        rows.map((row) => "\x1b[2K" + row).join("\r\n") +
        (rows.length > 1 ? "\x1b[" + (rows.length - 1) + "A" : "") +
        "\r",
    );
    previous = rows.length;
  }, 80);
  try {
    return await action();
  } finally {
    clearInterval(timer);
    if (previous) stderr.write("\r\x1b[J");
  }
}
