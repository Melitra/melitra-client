import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { randomUUID } from "node:crypto";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

const diagnosticsPath = join(homedir(), ".melitra", "settings", "diagnostics");
export function diagnosticsEnabled() {
  try {
    return /^[\t-\r ]*on[\t-\r ]*$/.test(readFileSync(diagnosticsPath, "latin1"));
  } catch (e) {
    return (e as NodeJS.ErrnoException).code === "ENOENT";
  }
}
export function setDiagnostics(value: "on" | "off") {
  mkdirSync(dirname(diagnosticsPath), { recursive: true, mode: 0o700 });
  const temp = diagnosticsPath + "." + randomUUID();
  writeFileSync(temp, value, { flag: "wx", mode: 0o600 });
  renameSync(temp, diagnosticsPath);
}
