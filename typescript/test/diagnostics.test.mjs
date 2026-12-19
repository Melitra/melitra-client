import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

test("CLI requests honor the shared device preference on every request", async (t) => {
  const home = mkdtempSync(join(tmpdir(), "melitra-diagnostics-"));
  t.after(() => rmSync(home, { recursive: true, force: true }));
  const previous = process.env.HOME;
  process.env.HOME = home;
  t.after(() => { process.env.HOME = previous; });
  const { builder, invokeSaved, storeGrant } = await import("../dist/access.js");
  const { version } = await import("../dist/version.js");
  const cli = fileURLToPath(new URL("../dist/cli.js", import.meta.url));
  const settings = (...args) => execFileSync(process.execPath, [cli, "settings", ...args], {
    cwd: home, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"],
  });
  const preference = join(home, ".melitra", "settings", "diagnostics");
  const proof = "mbc_" + "s".repeat(43);
  const token = "amp_trial_" + "t".repeat(43);
  const id = "skill_" + "a".repeat(32);
  let headers;
  t.mock.method(globalThis, "fetch", async (_url, options) => {
    headers = options.headers;
    return Response.json({});
  });
  async function check(enabled, signedIn) {
    await invokeSaved({id, name: "test", revision_id: id}, token, "hello", 1000);
    assert.equal(headers.Authorization, "Bearer " + token);
    assert.equal(headers["User-Agent"], enabled ? "Melitra-CLI/" + version : undefined);
    assert.equal(headers["X-Melitra-Caller-Authorization"], enabled && signedIn ? "Bearer " + proof : undefined);
    if (signedIn) {
      await builder("/v1/studio/credits");
      assert.equal(headers.Authorization, "Bearer " + proof);
      assert.equal(headers["User-Agent"], enabled ? "Melitra-CLI/" + version : undefined);
      assert.equal(headers["X-Melitra-Caller-Authorization"], undefined);
    }
  }
  await check(true, false);
  storeGrant(proof, "melitra-desktop-" + "a".repeat(64));
  await check(true, true);
  assert.match(settings("diagnostics", "off"), /CLI diagnostics  off/);
  assert.throws(() => settings("diagnostics", "on", "--project"), /this device/);
  settings("reset");
  settings("reset", "--project");
  await check(false, true);
  writeFileSync(preference, Buffer.from([0xff]));
  await check(false, true);
  settings("diagnostics", "on");
  await check(true, true);
});
