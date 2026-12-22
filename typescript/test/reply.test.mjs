import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { replyParts } from "../dist/reply.js";

test("Why and How disclosures retain code blocks and leave Next steps visible", () => {
  const parts = replyParts(
    "**Ship it.**\n\n## Why\nEvidence.\n\n**How:** Run tests.\n```md\n## Why\n```\n### Next steps\n- Review.",
  );
  assert.deepEqual(
    parts.map((p) => p.label),
    [null, "Why", "How", null],
  );
  assert.match(parts[2].body, /## Why/);
});
test("reply reader renders Markdown, opens and closes sections, and continues", () => {
  const code = `
    import assert from 'node:assert/strict';
    import {showReply} from './dist/reply.js';
    Object.defineProperty(process.stdin,'isTTY',{value:true});
    Object.defineProperty(process.stdout,'isTTY',{value:true});
    let frame='',n=0;
    process.stdout.write=text=>{frame+=text;return true;};
    await showReply('**Try this.**\\n## Why\\nBecause it works.\\n## How\\n- Run tests.\\n## Next steps\\nShip.',async()=>{
      assert(frame.includes('Try this.') && !frame.includes('**'));
      assert(frame.includes('Ship.'));
      assert.equal(frame.includes('Because it works.'),n===1||n===2);
      assert.equal(frame.includes('• Run tests.'),n>=2);
      assert(frame.includes(n===1||n===2?'▾ Why':'▸ Why'));
      frame=''; return ['w','h','w',''][n++];
    });
    assert.equal(n,4);
  `;
  const child = spawnSync(
    process.execPath,
    ["--input-type=module", "-e", code],
    { encoding: "utf8", env: { ...process.env, TERM: "xterm", NO_COLOR: "1" } },
  );
  assert.equal(child.status, 0, child.stderr);
});
test("WebDevMulti's escaped quoted title renders in bold", () => {
  const title = "Respect prefers-color-scheme as the default";
  const text =
    "**🐝 WebDevMulti** · 💡 **Coachable moment**\n\n" +
    String.raw`\>` +
    "\n\n" +
    String.raw`\> \*\*Respect prefers-color-scheme as the default\*\*`;
  const code = `
    import assert from "node:assert/strict";
    import {showReply,normalizeQuotedTitles} from "./dist/reply.js";
    const text = ${JSON.stringify(text)};
    const fenced = "\u0060\u0060\u0060md\\n" + text + "\\n\u0060\u0060\u0060";
    assert.equal(normalizeQuotedTitles(fenced), fenced);
    Object.defineProperty(process.stdin,"isTTY",{value:true});
    Object.defineProperty(process.stdout,"isTTY",{value:true});
    await showReply(text);
  `;
  const env = { ...process.env, TERM: "xterm" };
  delete env.NO_COLOR;
  const child = spawnSync(
    process.execPath,
    ["--input-type=module", "-e", code],
    { env, encoding: "utf8" },
  );
  assert.equal(child.status, 0, child.stderr);
  assert(child.stdout.includes("│ \x1b[1m" + title + "\x1b[22m"));
  assert(!child.stdout.includes("*"));
});

test("next steps follow notes and repeated disclosures own distinct bodies", () => {
  const parts = replyParts(
    "## One\n**Why:** First reason\n## Two\n- **How to fix:** Other reason\n## Next steps\nVerify.",
    true,
  );
  assert.deepEqual(
    parts.map((p) => p.label),
    [null, "Why", null, "How", "Next steps"],
  );
  assert.equal(parts[4].body, "- Verify.");
  assert.equal(parts[3].body, "Other reason");
});

test("feedback puts open questions before supporting notes", () => {
  const parts = replyParts("## Supporting notes\nContext\n## Questions for you\nWhere?\n## Next steps\nTrace parsing.", true);
  assert.deepEqual(parts.map(p => p.label), ["Questions for you", "Supporting notes", "Next steps"]);
  assert.equal(parts[1].body, "Context");
});
test("a qualified Next step heading closes the reply after the disclosures", () => {
  const parts = replyParts(
    "## What I can say\n\n**Tokens are well structured**\n\n### Why\nThey group color.\n\n### How\nKeep the names.\n\n## Next step this week\n\nShare the landing page component.",
    true,
  );
  assert.deepEqual(parts.map((p) => p.label), [null, "Why", "How", "Next steps"]);
  assert.match(parts[3].body, /Share the landing page component\./);
});
