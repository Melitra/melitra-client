import { version } from "./version.js";
import { stderr, stdout } from "node:process";

// Ready pose shared with src/melitra/amplie.py. Two pixel rows form one terminal row.
const pixels = [
  "        hh       hh",
  "        hh       hh",
  "          d     d",
  "          d     d",
  "         hhhhhhhhh",
  "       hhhhhhhhhhhhh",
  " www  hhhhhhhhhhhhhhh  www",
  "wwwwwhhhhhdddddddhhhhhwwwww",
  " wwwwhhhhdwwwwwwwdhhhhwwww",
  "  wwwhhhdwwdwwwdwwdhhhwww",
  "   wwhhhdwdwdwdwdwdhhhww",
  "     hhhhdwwwwwwwdhhhh",
  "     hhhhhdddddddhhhhh",
  "     hhhhhhhhhhhhhhhhh",
  "      hhhhhhhdhhhhhhh",
  "      hhhhhhdddhhhhhh",
  "       hhhhhhdhhhhhh",
  "        hhhhhhhhhhh",
  "          hhhhhhh",
  "",
];
const colors: Record<string, string> = {
  w: "255;231;162",
  h: "248;175;42",
  d: "137;88;35",
};
const width = Math.max(...pixels.map((row) => row.length));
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
  return enabled(stream)
    ? "\x1b[38;2;" + tones[tone] + "m" + text + "\x1b[0m"
    : text;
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
// Terminal.app and other indexed-color terminals need palette indexes rather
// than the RGB escape sequences used by true-color terminals.
function colorCode(rgb: string, background = false) {
  const depth = stderr.getColorDepth?.() ?? 24;
  const channel = background ? 48 : 38;
  if (depth >= 24) return channel + ";2;" + rgb;
  const [r, g, b] = rgb.split(";").map(Number);
  if (depth >= 8) {
    const levels = [0, 95, 135, 175, 215, 255];
    const nearest = (v: number) =>
      levels.reduce(
        (best, n, i) =>
          Math.abs(n - v) < Math.abs(levels[best] - v) ? i : best,
        0,
      );
    return (
      channel + ";5;" + (16 + 36 * nearest(r) + 6 * nearest(g) + nearest(b))
    );
  }
  const ink = rgb === colors.w ? 97 : rgb === colors.d ? 33 : 93;
  return String(background ? ink + 10 : ink);
}
function bee(color: boolean) {
  const rows: string[] = [];
  for (let y = 0; y < pixels.length; y += 2) {
    let line = "";
    for (let x = 0; x < width; x++) {
      const top = pixels[y][x] ?? " ",
        bottom = pixels[y + 1][x] ?? " ";
      if (!color) {
        const light =
          Number("wh".includes(top)) * 2 + Number("wh".includes(bottom));
        line += [" ", "▄", "▀", "█"][light];
      } else if (top === " " && bottom === " ") line += " ";
      else if (top === " ")
        line += "\x1b[" + colorCode(colors[bottom]) + "m▄\x1b[0m";
      else
        line +=
          "\x1b[" +
          colorCode(colors[top]) +
          (bottom === " " ? "" : ";" + colorCode(colors[bottom], true)) +
          "m▀\x1b[0m";
    }
    rows.push(line);
  }
  return rows;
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
  "Choose a pre-built Multi",
  "Ask your first question",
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
      const travel = Math.min(8, cols - width);
      const left =
        Math.floor((cols - width - travel) / 2) +
        Math.round((travel * (1 - Math.cos((Math.PI * tick++) / 24))) / 2);
      rows.push(...art.map((row) => " ".repeat(left) + row));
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
