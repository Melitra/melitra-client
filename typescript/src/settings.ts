import { setDiagnostics } from "./diagnostics.js";
import { createHash } from "node:crypto";
import {
  existsSync,
  statSync,
  readFileSync,
  realpathSync,
  mkdirSync,
  writeFileSync,
  renameSync,
  unlinkSync,
} from "node:fs";
import { homedir } from "node:os";
import { join, dirname, resolve, basename } from "node:path";
import { randomUUID } from "node:crypto";
import { missing, select } from "./access.js";
export function projectRoot() {
  const cwd = realpathSync(process.cwd());
  for (let dir = cwd; ; dir = dirname(dir)) {
    const marker = join(dir, ".git");
    if (existsSync(marker)) {
      if (statSync(marker).isFile()) {
        const ref = readFileSync(marker, "utf8").trim();
        if (ref.startsWith("gitdir:")) {
          const gitdir = resolve(dir, ref.slice(7).trim());
          try {
            const common = realpathSync(
              resolve(
                gitdir,
                readFileSync(join(gitdir, "commondir"), "utf8").trim(),
              ),
            );
            if (basename(common) === ".git") return dirname(common);
          } catch (e) {
            if (!missing(e)) throw e;
          }
        }
      }
      return dir;
    }
    if (dir === dirname(dir)) return cwd;
  }
}
function path(project: boolean) {
  const id = project
    ? "project-" + createHash("sha256").update(projectRoot()).digest("hex")
    : "global";
  return join(homedir(), ".melitra", "settings", id + ".json");
}
interface Settings {
  participation?: "off" | "manual" | "always";
  amp?: string;
}
function read(file: string): Settings {
  let data;
  try {
    data = JSON.parse(readFileSync(file, "utf8"));
  } catch (e) {
    if (missing(e)) return {};
    throw e;
  }
  if (
    !data ||
    typeof data !== "object" ||
    !Object.keys(data).length ||
    Object.keys(data).some((k) => k !== "participation" && k !== "amp") ||
    ("participation" in data &&
      !["always", "off", "manual"].includes(data.participation)) ||
    ("amp" in data && !/^(?:amp|multi|skill)_[a-f0-9]{32}$/.test(data.amp))
  )
    throw new Error("Invalid Melitra settings in " + file);
  return data;
}
export function settings() {
  const global = read(path(false)),
    local = read(path(true));
  return {
    participation: local.participation ?? global.participation ?? "always",
    amp: local.amp ?? global.amp,
    participationSource: local.participation
      ? "project"
      : global.participation
        ? "global"
        : "default",
    ampSource: local.amp ? "project" : global.amp ? "global" : "default",
  };
}
export function changeSetting(
  setting: string | undefined,
  value: string | undefined,
  selector: string | undefined,
  project: boolean,
) {
  if (!setting && !selector) return settings();
  if (setting === "diagnostics") {
    if (project || selector || (value !== "on" && value !== "off"))
      throw new Error("Use melitra settings diagnostics on or off for this device.");
    setDiagnostics(value);
    return settings();
  }
  const file = path(project);
  if (setting === "reset") {
    if (value || selector)
      throw new Error("Use settings reset without a value.");
    try {
      unlinkSync(file);
    } catch (e) {
      if (!missing(e)) throw e;
    }
    return settings();
  }
  const data = read(file);
  if (setting === "participation") {
    if (!["always", "manual", "off"].includes(value ?? ""))
      throw new Error("Choose always, manual or off.");
    data.participation = value as Settings["participation"];
  } else if (setting === "multi" || setting === "amp") {
    if (!value || selector) throw new Error("Use settings multi NAME.");
    selector = value;
  } else if (setting) throw new Error("Unknown setting.");
  if (selector) {
    const item = select(selector);
    if (!item) throw new Error("Unknown installed Multi.");
    data.amp = item.id;
  }
  mkdirSync(dirname(file), { recursive: true, mode: 0o700 });
  const temp = file + "." + randomUUID();
  writeFileSync(temp, JSON.stringify(data), { flag: "wx", mode: 0o600 });
  renameSync(temp, file);
  return settings();
}
