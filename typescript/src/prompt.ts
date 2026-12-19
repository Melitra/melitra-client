import { createInterface, type ReadLineOptions } from "node:readline/promises";
import { stdin, stdout } from "node:process";
import { Transform } from "node:stream";
import { StringDecoder } from "node:string_decoder";

const start = "\x1b[200~",
  end = "\x1b[201~";
// Readline normally submits each pasted newline as a separate answer. Render a
// visible return marker while editing and restore the original newlines on submission.
class PasteInput extends Transform {
  private decoder = new StringDecoder("utf8");
  private pending = "";
  private paste = false;
  setRawMode(value: boolean) {
    stdin.setRawMode?.(value);
    return this;
  }
  _transform(
    chunk: Buffer,
    _encoding: BufferEncoding,
    done: (error?: Error) => void,
  ) {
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
  private forward(text: string) {
    if (this.paste)
      text = text
        .replaceAll("\u2063", "\u2063\u2063")
        .replace(/\r\n|\r|\n/g, "\u2063↵")
        .replace(/\t/g, "\u2063⇥")
        .replace(/[\u0000-\u001f\u007f-\u009f]/g, "");
    if (text) this.push(text);
  }
}
export function promptReader(completer?: ReadLineOptions["completer"]) {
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
  return {
    rl,
    closed,
    question: async (text: string) =>
      (await rl.question(text, { signal: closed.signal }))
        .replace(/\u2063([↵⇥\u2063])/gu, (_, c) =>
          c === "↵" ? "\n" : c === "⇥" ? "\t" : c,
        )
        .trim(),
  };
}
