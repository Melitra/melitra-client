const { createInterface } = require("node:readline/promises");
const { stdin, stdout, stderr } = require("node:process");
const { Transform } = require("node:stream");
const { StringDecoder } = require("node:string_decoder");

const start = "\x1b[200~",
  end = "\x1b[201~";
// Readline normally submits each pasted newline as a separate answer. Render a
// visible return marker while editing and restore the original newlines on submission.
class PasteInput extends Transform {
  decoder = new StringDecoder("utf8");
  pending = "";
  paste = false;
  setRawMode(value) {
    stdin.setRawMode?.(value);
    return this;
  }
  _transform(chunk, _encoding, done) {
    this.pending += this.decoder.write(chunk);
    while (this.pending) {
      const delimiter = this.paste ? end : start;
      const i = this.pending.indexOf(delimiter);
      if (i >= 0) {
        this.forward(this.pending.slice(0, i));
        this.pending = this.pending.slice(i + delimiter.length);
        this.paste = !this.paste;
        continue;
      }
      let keep = Math.min(delimiter.length - 1, this.pending.length);
      while (keep && !delimiter.startsWith(this.pending.slice(-keep))) keep--;
      this.forward(this.pending.slice(0, this.pending.length - keep));
      this.pending = keep ? this.pending.slice(-keep) : "";
      break;
    }
    done();
  }
  forward(text) {
    if (this.paste)
      text = text
        .replaceAll("\u2063", "\u2063\u2063")
        .replace(/\r\n|\r|\n/g, "\u2063↵")
        .replace(/\t/g, "\u2063⇥")
        .replace(/[\u0000-\u001f\u007f-\u009f]/g, "");
    if (text) this.push(text);
  }
}
function promptReader(completer) {
  const bracketed = Boolean(
    stdin.isTTY && stdout.isTTY && process.env.TERM !== "dumb",
  );
  const input = bracketed ? new PasteInput() : stdin;
  const rl = createInterface({
    input,
    output: stdout,
    completer,
    terminal: Boolean(
      stdin.isTTY && stdout.isTTY && process.env.TERM !== "dumb",
    ),
  });
  function resume() {
    if (input instanceof PasteInput) {
      input.setRawMode(true);
      stdin.pipe(input);
      stdout.write("\x1b[?2004h");
    }
  }
  function pause() {
    if (input instanceof PasteInput) {
      stdin.unpipe(input);
      stdin.pause();
      input.setRawMode(false);
      stdout.write("\x1b[?2004l");
    }
  }
  const closed = new AbortController();
  resume();
  rl.on("pause", pause);
  rl.on("resume", resume);
  rl.on("close", () => {
    if (input instanceof PasteInput) {
      stdin.unpipe(input);
      stdin.pause();
      input.destroy();
    }
    closed.abort();
  });
  rl.on("SIGINT", () => rl.close());
  async function question(text, frame) {
    const read = () => rl.question(text, { signal: closed.signal });
    const value = frame && bracketed && stdout.columns >= 32 && stdout.rows >= 6
      ? await framedQuestion(rl, input, frame, closed.signal)
      : await read();
    return value.replace(/\u2063([↵⇥\u2063])/gu, (_, c) =>
      c === "↵" ? "\n" : c === "⇥" ? "\t" : c,
    ).trim();
  }
  return { rl, closed, question };
}

// Readline owns the editable buffer and cursor. Draw the hint and lower rail
// around that buffer, removing them before readline processes each keystroke.
async function framedQuestion(rl, input, frame, signal) {
  const width = () => Math.max(1, (stdout.columns || 80) - 1);
  const ink = (text, code) => process.env.NO_COLOR === undefined ? "\x1b[" + code + "m" + text + "\x1b[0m" : text;
  let decorated = false;
  let totalRows = 0;
  function clear() {
    if (!decorated) return;
    stdout.write("\x1b[J");
    decorated = false;
  }
  function decorate() {
    if (done || signal.aborted) return;
    const cursor = rl.getCursorPos();
    const pos = rl.cursor;
    rl.cursor = rl.line.length;
    const end = rl.getCursorPos();
    rl.cursor = pos;
    totalRows = end.rows;
    const down = end.rows - cursor.rows;
    // Reserve space with real newlines so the frame can scroll at the bottom.
    const hint = rl.line || longHint ? "" : ink(Array.from(frame.hint).slice(0, Math.max(0, width() - 3)).join(""), 90);
    const footer = frame.footer.slice(0, Math.max(1, stdout.columns - 1));
    stdout.write(hint + (down ? "\x1b[" + down + "B" : "") +
      "\r\n\x1b[2K" + ink("─".repeat(width()), 90) +
      "\r\n" + footer + "\x1b[" + (down + 2) + "A\r" +
      (cursor.cols ? "\x1b[" + cursor.cols + "C" : ""));
    decorated = true;
  }
  const longHint = Array.from(frame.hint).length > width() - 5;
  if (frame.dock && !longHint && stdout.columns >= 56 && stdout.rows >= 12) {
    // Make room first when the previous output already reached the bottom.
    stdout.write("\n\n\n\x1b[" + (stdout.rows - 3) + ";1H");
  }
  if (longHint) stdout.write(frame.hint + "\n");
  let done = false;
  let pending = false;
  const after = (_, key) => {
    if (key?.name === "return" || key?.name === "enter") { done = true; return; }
    if (!pending) {
      pending = true;
      queueMicrotask(() => { pending = false; decorate(); });
    }
  };
  stdout.write(ink("─".repeat(width()), 90) + "\n");
  const accent = stdout.getColorDepth?.() >= 8 ? "1;38;5;214" : "1;93";
  const answer = rl.question(ink("❯ ", accent), { signal });
  if (frame.initial) rl.write(frame.initial);
  decorate();
  // Clear only decorations below the buffer; readline redraws its text.
  function before(_, key) {
    if (key?.name === "return" || key?.name === "enter") {
      const pos = rl.cursor;
      rl.cursor = rl.line.length;
      totalRows = rl.getCursorPos().rows;
      rl.cursor = pos;
    }
    if (!decorated) return;
    const cursor = rl.getCursorPos();
    const down = Math.max(0, totalRows - cursor.rows);
    if (rl.line) {
      stdout.write("\x1b7" + (down ? "\x1b[" + down + "B" : "") +
        "\x1b[1B\r\x1b[J\x1b8");
      decorated = false;
    } else clear();
  }
  input.prependListener("keypress", before);
  input.on("keypress", after);
  function resize() {
    if (done || signal.aborted) return;
    const up = rl.getCursorPos().rows + 1;
    if (up < stdout.rows) {
      stdout.write("\x1b7\x1b[" + up + "A\r\x1b[2K" + ink("─".repeat(width()), 90) + "\x1b8");
    }
    before();
    decorate();
  }
  stdout.on("resize", resize);
  try {
    return await answer;
  } finally {
    done = true;
    input.off("keypress", before);
    input.off("keypress", after);
    stdout.off("resize", resize);
    if (!signal.aborted && totalRows + 3 < (stdout.rows || 24))
      stdout.write("\x1b[" + (totalRows + 2) + "A\r\x1b[J");
    else stdout.write("\r\x1b[J");
  }
}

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
const colors = {
  w: "255;231;162",
  h: "248;175;42",
  d: "137;88;35",
};
const width = Math.max(...pixels.map((row) => row.length));
// Terminal.app and other indexed-color terminals need palette indexes rather
// than the RGB escape sequences used by true-color terminals.
function colorCode(rgb, background = false, depth = stderr.getColorDepth?.() ?? 24) {
  const channel = background ? 48 : 38;
  if (depth >= 24) return channel + ";2;" + rgb;
  const [r, g, b] = rgb.split(";").map(Number);
  if (depth >= 8) {
    const levels = [0, 95, 135, 175, 215, 255];
    const nearest = (v) =>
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
function bee(color) {
  const rows = [];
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
// The bee starts at the left edge and drifts a few columns right and back,
// so a narrow terminal never shows him stranded in the middle.
function flight(art, cols, tick) {
  const travel = Math.min(8, Math.max(0, cols - width));
  const left = Math.round(travel * (1 - Math.cos(Math.PI * tick / 24)) / 2);
  return art.map(row => " ".repeat(left) + row);
}

// "doing" replaces the default "Waiting for NAME" label, such as "Finding files with Claude Code".
async function waitForReview(name, action, doing = "Waiting for " + name) {
  if (!stderr.isTTY || !stdout.isTTY || process.env.TERM === "dumb") return action();
  const start = Date.now();
  const art = bee(process.env.NO_COLOR === undefined);
  let tick = 0;
  const draw = () => {
    const cols = Math.max(1, (stderr.columns || 80) - 2);
    // One blank row above keeps the wings clear of the line before.
    const rows = cols >= width && stderr.rows >= art.length + 4 ? ["", ...flight(art, cols, tick++)] : [];
    const label = (doing + " · " + Math.floor((Date.now()-start)/1000) + "s").slice(0, cols);
    rows.push(label);
    stderr.write("\r\x1b[J" + rows.join("\r\n") + (rows.length > 1 ? "\x1b[" + (rows.length-1) + "A" : "") + "\r");
  };
  draw();
  const timer = setInterval(draw, 80);
  try { return await action(); }
  finally { clearInterval(timer); stderr.write("\r\x1b[J"); }
}

module.exports = { promptReader, waitForReview, width, bee, colorCode, flight };
