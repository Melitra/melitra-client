import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { isAbsolute, join } from "node:path";

type Host = "claude" | "codex";
type Hook = { type?: string; statusMessage?: string; command?: string };
type Config = { hooks?: Record<string, { hooks: Hook[] }[]> };

// Python's "connect" writes this prefix. It exits before starting Python,
// so the registration stays safe if its executable is later downgraded.
const guestGuard =
  'if [ "${MELITRA_SESSION_GUEST:-}" = 1 ]; then echo "{}"; exit 0; fi; ';

export function checkGuestHook(host: Host) {
  const claude = host === "claude";
  const variable = claude ? "CLAUDE_CONFIG_DIR" : "CODEX_HOME";
  const directory =
    process.env[variable] || join(homedir(), claude ? ".claude" : ".codex");
  if (!isAbsolute(directory))
    throw new Error(
      "Set " +
        variable +
        " to an absolute directory before inviting " +
        host +
        ".",
    );
  const path = join(directory, claude ? "settings.json" : "hooks.json");
  let handlers: Hook[];
  try {
    const config: Config = JSON.parse(readFileSync(path, "utf8"));
    const events = claude
      ? ["UserPromptSubmit", "SessionStart"]
      : ["UserPromptSubmit"];
    handlers = events.flatMap((event) =>
      (config.hooks?.[event] ?? []).flatMap((group) => group.hooks),
    );
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") return;
    throw new Error(
      "Could not check the guest hook in " +
        path +
        ". Check the file and retry.",
    );
  }
  for (const hook of handlers) {
    if (
      hook?.type !== "command" ||
      hook.statusMessage !== "Checking Melitra Multi participation"
    )
      continue;
    if (hook.command?.startsWith(guestGuard)) continue;
    // Show the shell-quoted path as connect wrote it. Never execute it here.
    const executable =
      hook.command?.match(/^(.+?) hook (?:claude|codex)(?: |$)/)?.[1] ?? path;
    throw new Error(
      "Guest invitation blocked. The Melitra hook at " +
        executable +
        " has no guest guard. Update the Python CLI and run melitra connect " +
        host +
        " from that installation, then retry.",
    );
  }
}
