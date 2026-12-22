import { stdin, stdout } from "node:process";
import { stripVTControlCharacters } from "node:util";
import { clean, paint } from "./terminal.js";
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

export function replyParts(answer: string, display = false) {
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
        /^\s*(?:[-*+]\s+)?(?:#{1,6}\s+)?(?:\*\*|__)?(Why(?: it matters)?|How(?: to (?:fix|implement)(?: it)?)?|Next steps?)(?:\s+(?:this|for|to)\s+[A-Za-z][\w ]{0,24}?|\s+(?:today|now))?(?:\*\*|__)?(?:\s*[:—–-]\s*(?:\*\*|__)?\s*|\s*$)(.*)$/i,
      );
    const extra = display && !fence && content.match(
      /^\s*(?:#{1,6}\s+)?(?:\*\*|__)?(Questions for you|Design questions|Supporting notes|What I can infer from the case file)(?:\*\*|__)?[:：]?\s*$/i,
    );
    if (extra) {
      flush();
      title = /questions/i.test(extra[1]) ? "Questions for you" : "Supporting notes";
      continue;
    }
    if (heading) {
      flush();
      const next = /^next/i.test(heading[1]);
      title = next
        ? display
          ? "Next steps"
          : null
        : /^why/i.test(heading[1])
          ? "Why"
          : "How";
      lines = [next && !display ? line : heading[2]];
    } else if (
      !fence &&
      title &&
      /^\s*(?:---+\s*$|#{1,6}\s+|(?:\*\*|__).+(?:\*\*|__)\s*$)/i.test(content)
    ) {
      flush();
      title = null;
      lines = [line];
    } else lines.push(title ? content : line);
  }
  flush();
  if (!display) return parts;
  const steps = parts.filter((p) => p.label === "Next steps");
  const questions = parts.filter((p) => p.label === "Questions for you");
  const supporting = parts.filter((p) => p.label === "Supporting notes");
  const notes = parts.filter((p) => !["Questions for you", "Next steps", "Supporting notes"].includes(p.label ?? ""));
  // The feedback reads first, then open questions, supporting notes and Next steps last.
  if (!steps.length) return [...notes, ...questions, ...supporting];
  const list = steps
    .map((p) =>
      /^\s*(?:[-*+]\s|\d+[.)]\s|~~~|`{3})/m.test(p.body)
        ? p.body
        : p.body.replace(/^(\S.*)/gm, "- $1"),
    )
    .join("\n");
  return [
    ...notes, ...questions, ...supporting,
    { label: "Next steps", body: list },
  ];
}

export function terminalReplies() {
  return Boolean(stdin.isTTY && stdout.isTTY && process.env.TERM !== "dumb");
}
export function requestSections(prompt: string) {
  const guide =
    "\n\n[Unless the user requests a different format, lead with a one-line recommendation. Use Markdown headings for Why, How, and Next steps. Group open questions under Questions for you and background under Supporting notes when needed.]";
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
        (quoted ? "│ " : "") +
        (heading ? paint(emphasis(result, 1, 22), "gold", stdout) : result)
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
  const parts = replyParts(answer, true);
  const sections = parts.filter((p) => p.label === "Why" || p.label === "How" || p.label === "Supporting notes");
  const color = process.env.NO_COLOR === undefined;
  const open = new Set<number>();
  const reader = !read && sections.length ? promptReader() : undefined;
  const question = read ?? reader?.question;
  const controls =
    sections.map((s, i) => String(i + 1) + " = " + s.label).join(" · ") +
    " · Enter to continue ❯ ";
  try {
    for (;;) {
      const body = parts
        .map((p) => {
          if (!p.label) return markdown(p.body, color);
          if (p.label === "Next steps" || p.label === "Questions for you")
            return (
              paint(p.label, "mint", stdout) +
              "\n" +
              markdown(p.body, color)
            );
          const index = sections.indexOf(p);
          const expanded = open.has(index);
          return (
            paint(
              (expanded ? "▾ " : "▸ ") + p.label + " [" + (index + 1) + "]",
              "purple",
              stdout,
            ) + (expanded ? "\n" + markdown(p.body, color) : "")
          );
        })
        .filter(Boolean)
        .join("\n\n");
      stdout.write(body + "\n");
      if (!sections.length || !question) break;
      // A divider sets the controls apart from the reply, so they read as instructions.
      const divider = "─".repeat(Math.max(2, Math.min(48, (stdout.columns || 80) - 1)));
      stdout.write("\n" + divider + "\n");
      const key = (await question(controls)).trim().toLowerCase();
      if (!key || key === "q") break;
      const index = sections.findIndex((s, i) =>
        [
          String(i + 1),
          s.label!.toLowerCase(),
          s.label![0].toLowerCase(),
        ].includes(key),
      );
      if (index >= 0) {
        if (open.has(index)) open.delete(index);
        else open.add(index);
      }
      // Replace the previous reply in place when it fits in the viewport.
      // Longer replies remain accessible in terminal scrollback.
      const cols = Math.max(1, stdout.columns || 80);
      const lines = (stripVTControlCharacters(body) + "\n\n" + divider + "\n" + controls + key)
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
