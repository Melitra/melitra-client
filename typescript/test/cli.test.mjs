import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import {
  mkdtempSync,
  rmSync,
  statSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
const cli = fileURLToPath(new URL("../dist/cli.js", import.meta.url));
test("CLI access, discovery, and removal interoperate with private Python credential files", (t) => {
  const folder = mkdtempSync(join(tmpdir(), "melitra-node-test-"));
  t.after(() => rmSync(folder, { recursive: true, force: true }));
  const exec = (args, input) =>
    spawnSync(process.execPath, [cli, ...args], {
      env: { ...process.env, HOME: folder },
      input,
      encoding: "utf8",
    });
  const id = "skill_" + "b".repeat(32);
  const grant = "amp_trial_" + "t".repeat(43);
  assert.equal(
    exec(["use", "access", "--name", "Reviewer", "--json"], id + "." + grant)
      .status,
    0,
  );
  const result = exec(["list", "--events"]);
  assert.equal(result.status, 0);
  assert.deepEqual(JSON.parse(result.stdout).multis, [
    { id, name: "Reviewer", revision_id: id },
  ]);
  assert.deepEqual(
    result.stderr
      .trim()
      .split("\n")
      .map((x) => JSON.parse(x).event),
    ["started", "completed"],
  );
  assert.equal(
    statSync(join(folder, ".melitra", "access", id)).mode & 0o777,
    0o600,
  );
  assert.equal(exec(["use", "forget", id]).status, 0);
  assert.deepEqual(JSON.parse(exec(["--list", "--json"]).stdout).multis, []);
  const external = join(folder, "unrelated");
  writeFileSync(external, grant, { mode: 0o600 });
  symlinkSync(external, join(folder, ".melitra", "access", id));
  assert.notEqual(exec(["use", "access", id], grant).status, 0);
});
test("preview can run before login and never spends credits", () => {
  const result = spawnSync(
    process.execPath,
    [cli, "ask", "Review this", "--website", "https://example.org/plans", "--preview-only", "--json"],
    { encoding: "utf8" },
  );
  assert.equal(result.status, 0, result.stderr);
  assert.equal(JSON.parse(result.stdout).cost, 0);
  assert.match(JSON.parse(result.stdout).prompt, /Review this/);
  assert.equal(JSON.parse(result.stdout).website_url, "https://example.org/plans");
});

test("ask previews binary attachments locally without including the encoded contents", (t) => {
  const folder = mkdtempSync(join(tmpdir(), "melitra-file-"));
  t.after(() => rmSync(folder, {recursive: true, force: true}));
  const path = join(folder, "report.pdf");
  writeFileSync(path, "%PDF-1.5");
  const result = spawnSync(process.execPath, [cli, "ask", "Review", "--file", path, "--preview-only", "--json"], {
    env: {...process.env, HOME: folder}, encoding: "utf8",
  });
  assert.equal(result.status, 0, result.stderr);
  assert.match(JSON.parse(result.stdout).prompt, /report\.pdf.*8 bytes/);
  assert.doesNotMatch(result.stdout, /JVBERi0xLjU=/);
});
