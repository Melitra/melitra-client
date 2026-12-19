import { stdin, stdout } from "node:process";
import { stripVTControlCharacters } from "node:util";
import { clean } from "./terminal.js";
import { promptReader } from "./prompt.js";

// Some Multi replies arrive with the entire quoted title Markdown-escaped.
export function normalizeQuotedTitles(text: string) {
  let fence = "";
  return text
    .split("\n")
    .map((line) => {
      const quote = line.match(/^(\s*)\\?> ?(.*)$/);
      const content = quote?.[2] ?? line;
      const marker = content.match(/^\s*(`{3,}|~{3,})/);
      if (marker) {
        if (!fence) fence = marker[1];
        else if (marker[1].startsWith(fence)) fence = "";
        return line;
      }
      if (fence || !quote) return line;
      // Only restore matched title delimiters; literal stars in code stay literal.
      const title = content.match(/^\\\*\\\*(\S(?:.*?\S)?)\\\*\\\*\s*$/);
      if (title) return quote[1] + "> **" + title[1] + "**";
      if (!content.trim() || /^\*\*.+\*\*\s*$/.test(content))
        return quote[1] + ">" + (content ? " " + content : "");
      return line;
    })
    .join("\n");
}

export function replyParts(answer: string) {
  const parts: { label: string | null; body: string }[] = [];
  let title: string | null = null,
    lines: string[] = [],
    fence = "";
  function flush() {
    if (lines.length || title)
      parts.push({ label: title, body: lines.join("\n").trim() });
    lines = [];
  }
  for (const line of answer.split("\n")) {
    const content = line.replace(/^\s*> ?/, "");
    const marker = content.match(/^\s*(`{3,}|~{3,})/);
    if (marker)
      fence = fence ? (marker[1].startsWith(fence) ? "" : fence) : marker[1];
    const heading =
      !fence &&
      content.match(
        /^\s*(?:#{1,6}\s+)?(?:\*\*|__)?(Why|How)(?:\*\*|__)?(?:\s*[:—–-]\s*(?:\*\*|__)?\s*|\s*$)(.*)$/i,
      );
    if (heading) {
      flush();
      title = heading[1][0].toUpperCase() + heading[1].slice(1).toLowerCase();
      lines = [heading[2]];
    } else if (
      !fence &&
      title &&
      /^(?:---+\s*$|(?:#{1,6}\s+|\*\*|__)?Next steps?\b)/i.test(content)
    ) {
      flush();
      title = null;
      lines = [line];
    } else lines.push(title ? content : line);
  }
  flush();
  return parts;
}

export function terminalReplies() {
  return Boolean(stdin.isTTY && stdout.isTTY && process.env.TERM !== "dumb");
}
export function requestSections(prompt: string) {
  const guide =
    "\n\n[Unless the user requests a different format, lead with a one-line recommendation. Use Markdown headings for Why, How, and Next steps.]";
  return [...prompt].length + guide.length <= 12000 ? prompt + guide : prompt;
}
function markdown(text: string, color: boolean) {
  const emphasis = (value: string, code: number, end: number) =>
    color ? "\x1b[" + code + "m" + value + "\x1b[" + end + "m" : value;
  let fence = "";
  return text
    .split("\n")
    .map((line) => {
      const quoted = line.match(/^\s*> ?(.*)$/);
      const marker = (quoted?.[1] ?? line).match(/^\s*(`{3,}|~{3,})/);
      if (marker) {
        if (!fence) {
          fence = marker[1];
          return "";
        }
        if (marker[1].startsWith(fence)) {
          fence = "";
          return "";
        }
      }
      if (fence) return "    " + line;
      if (quoted) line = quoted[1];
      const heading = line.match(/^\s*#{1,6}\s+(.+?)\s*#*$/);
      let result = heading
        ? heading[1]
        : line.replace(/^(\s*)[-*+]\s+/, "$1• ");
      result = result
        .split(/(`[^`]+`)/g)
        .map((part) =>
          part.startsWith("`") && part.endsWith("`")
            ? emphasis(part.slice(1, -1), 7, 27)
            : part
                .replace(/(\*\*|__)(.+?)\1/g, (_, m, v) => emphasis(v, 1, 22))
                .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, "$1 ($2)"),
        )
        .join("");
      return (
        (quoted ? "│ " : "") + (heading ? emphasis(result, 1, 22) : result)
      );
    })
    .join("\n");
}
export async function showReply(
  value: unknown,
  read?: (prompt: string) => Promise<string>,
) {
  const raw = clean(stripVTControlCharacters(String(value)));
  if (!terminalReplies()) {
    console.log(raw);
    return;
  }
  const answer = normalizeQuotedTitles(raw);
  const parts = replyParts(answer);
  const sections = Array.from(
    new Set(parts.map((p) => p.label).filter((v): v is string => !!v)),
  );
  const color = process.env.NO_COLOR === undefined;
  if (!sections.length) {
    console.log(markdown(answer, color));
    return;
  }
  const open = new Set<string>();
  const reader = read ? undefined : promptReader();
  const question = read ?? reader!.question;
  const controls =
    sections.map((s) => s[0].toLowerCase() + " = " + s).join(" · ") +
    " · Enter to continue ❯ ";
  try {
    for (;;) {
      const body = parts
        .map((p) => {
          if (!p.label) return markdown(p.body, color);
          const expanded = open.has(p.label);
          return (
            (expanded ? "▾ " : "▸ ") +
            p.label +
            (expanded ? "\n" + markdown(p.body, color) : "")
          );
        })
        .filter(Boolean)
        .join("\n\n");
      stdout.write(body + "\n");
      const key = (await question(controls)).toLowerCase();
      if (!key || key === "q") break;
      const section = sections.find((s) =>
        [s.toLowerCase(), s[0].toLowerCase()].includes(key),
      );
      if (section) {
        if (open.has(section)) open.delete(section);
        else open.add(section);
      }
      // Replace the previous reply in place when it fits in the viewport.
      // Longer replies remain accessible in terminal scrollback.
      const cols = Math.max(1, stdout.columns || 80);
      const lines = (stripVTControlCharacters(body) + "\n" + controls + key)
        .split("\n")
        .reduce(
          (sum, line) => sum + Math.max(1, Math.ceil([...line].length / cols)),
          0,
        );
      if (lines < (stdout.rows || 24))
        stdout.write("\x1b[" + lines + "A\r\x1b[J");
    }
  } catch (e) {
    if (!reader?.closed.signal.aborted) throw e;
  } finally {
    reader?.rl.close();
  }
}
