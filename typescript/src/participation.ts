// Local skip rules from the Python client. Check before retaining or sharing a host turn.
const credential = new RegExp(
  "-----BEGIN [A-Z ]*PRIVATE KEY-----|\\b(?:bearer|basic)\\s+[a-z0-9._~+/=-]{8,}|\\b(?:amp_(?:trial|live|plugin)_|mbc_|mfc_|mtc_|mlt_|ak_|sk_(?:live|test)_|sk-|gh[pousr]_|github_pat_|xox[baprs]-)[\\w-]{8,}|\\b(?:AKIA|ASIA)[A-Z0-9]{16}\\b|\\beyJ[\\w-]+\\.[\\w-]+\\.[\\w-]+|\\b[\\w-]{0,80}(?:password|passwd|api[_ -]?key|secret|token|authorization)['\\\"]?\\s*(?:[:=]|\\bis\\b)\\s*\\S|://[^\\s/:]+:[^\\s/]+@",
  "i",
);
const opaque_credential = new RegExp(
  "(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])|\\b[a-fA-F0-9]{64}\\b",
  "i",
);
const command = new RegExp(
  "^(?:[/!$]|(?:git|gh|npm|pnpm|yarn|pip|python3?|node|cargo|make|docker|echo|cat|ls|cd|pwd|melitra|curl|bash|sh|zsh)(?:\\s|$))",
  "i",
);
export function mayShare(text: string, names: string[]) {
  if (
    !text.trim() ||
    command.test(text.trim()) ||
    credential.test(text) ||
    opaque_credential.test(text)
  )
    return false;
  const targets = [
    "melitra",
    "multis?",
    "amps?",
    ...names.map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")),
  ].join("|");
  const optout = new RegExp(
    String.raw`\b(?:skip|without|no|disable|mute|ignore|exclude)\s+(?:the\s+|using\s+)?@?(?:${targets})(?![\w-])|\b(?:don['’]t|do not|never)\s+(?:ask|call|consult|use|invoke|involve|send|share|include|contact)\b[^\n]{0,60}(?:${targets})(?![\w-])|\bkeep (?:this|it) (?:local|private)\b|\b(?:don['’]t|do not|never)\s+(?:share|send)\s+(?:this|it)\b`,
    "i",
  );
  return !optout.test(text);
}
