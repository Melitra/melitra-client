import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import {
  mkdtempSync,
  writeFileSync,
  existsSync,
  readFileSync,
  rmSync,
} from "node:fs";
import { once } from "node:events";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";

const cli = fileURLToPath(new URL("../dist/cli.js", import.meta.url));
const guard =
  'if [ "${MELITRA_SESSION_GUEST:-}" = 1 ]; then echo "{}"; exit 0; fi; ';

for (const host of ["claude", "codex"]) {
  for (const registration of [
    "older",
    "guarded",
    "absent",
    "changed after invite",
  ]) {
    test(
      `${host} invitation with ${registration} hook`,
      { timeout: 10000 },
      async (t) => {
        const home = mkdtempSync(join(tmpdir(), "melitra-invite-"));
        t.after(() => rmSync(home, { recursive: true, force: true }));
        const launch = join(home, "launched");
        writeFileSync(
          join(home, host),
          '#!/bin/sh\ncat >/dev/null\necho "$MELITRA_SESSION_GUEST" > "$LAUNCH"\necho guest-answer\n',
          { mode: 0o700 },
        );
        const preload = join(home, "tty.mjs");
        writeFileSync(
          preload,
          'Object.defineProperty(process.stdin, "isTTY", {value:true});',
        );
        function register(guarded) {
          const command =
            (guarded ? guard : "") + "'/old cli/melitra' hook " + host;
          const handler = {
            type: "command",
            statusMessage: "Checking Melitra Multi participation",
            command,
          };
          writeFileSync(
            join(home, host === "claude" ? "settings.json" : "hooks.json"),
            JSON.stringify({
              hooks: { UserPromptSubmit: [{ hooks: [handler] }] },
            }),
          );
        }
        if (registration !== "absent") register(registration !== "older");
        const child = spawn(
          process.execPath,
          ["--import", preload, cli, "session"],
          {
            env: {
              ...process.env,
              HOME: home,
              CODEX_HOME: home,
              CLAUDE_CONFIG_DIR: home,
              TERM: "dumb",
              NO_COLOR: "1",
              PATH: home + ":" + process.env.PATH,
              LAUNCH: launch,
            },
          },
        );
        t.after(() => child.kill());
        const answers = ["/invite " + host];
        if (registration !== "older") answers.push("yes");
        answers.push("/participants", "Synthetic question", "/end");
        let transcript = "";
        let pending = "";
        child.stderr.on("data", (data) => {
          transcript += data;
        });
        child.stdout.on("data", (data) => {
          transcript += data;
          pending += data;
          if (
            (pending.endsWith("> ") || pending.endsWith("[y/N] ")) &&
            answers.length
          ) {
            pending = "";
            const answer = answers.shift();
            if (
              answer === "Synthetic question" &&
              registration === "changed after invite"
            )
              register(false);
            child.stdin.write(answer + "\n");
          }
        });
        const [code] = await once(child, "close");
        assert.equal(code, 0, transcript);
        assert.deepEqual(answers, [], transcript);
        if (registration === "older") {
          assert.match(
            transcript,
            /Guest invitation blocked.*\/old cli\/melitra/,
          );
          assert.match(transcript, /Use \/invite NAME/);
          assert.doesNotMatch(
            transcript,
            /Share this conversation with|joined\./,
          );
          assert.equal(existsSync(launch), false);
        } else if (registration === "changed after invite") {
          assert.match(transcript, /joined\./);
          assert.match(transcript, /Guest invitation blocked/);
          assert.equal(existsSync(launch), false);
        } else {
          assert.match(transcript, /joined\./);
          assert.match(transcript, /guest-answer/);
          assert.equal(readFileSync(launch, "utf8").trim(), "1");
        }
      },
    );
  }
}
