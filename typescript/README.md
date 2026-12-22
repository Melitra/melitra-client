# Melitra Multi for Node.js

This package provides the TypeScript SDK and the `melitra` CLI. It requires Node.js 22.13 or later. Saved CLI credentials use the same private files on macOS and Linux as the Python client.

## Install and ask a Multi

After npm publication, install with `npm install melitra`. During development, install the tarball produced by `npm pack` in this directory. Use `npx melitra` for a project-local installation.

```sh
npx melitra login
npx melitra templates
npx melitra templates ChiefTechnicalMulti "What evidence should we collect before shipping?"
```

A hosted template request spends one of the signed-in caller’s credits. To use a creator’s shared grant, import their plugin and ask the installed Multi.

```sh
npx melitra use access --plugin Reviewer.zip --name Reviewer
npx melitra ask --multi Reviewer "What assumption should we test first?"
```

Try the guided project workflow with `melitra project . --preview-only` in a local checkout. Select sources for ChiefTechnicalMulti, WebDevMulti, or a custom Multi before submitting a review.

## Use the SDK

```typescript
import { multi } from "melitra";

const reviewer = multi("Reviewer", { apiKey: process.env.MELITRA_API_KEY! });
try {
  const reply = await reviewer.ask("Which failure mode should we test?");
  console.log(reply.text);
} finally {
  reviewer.close();
}
```

Use a server-side API key for applications. Omit the options to use a matching locally installed grant. Each instance owns one conversation. Await each turn before starting the next. Set `variant: "vanilla"` with a developer key to send independent prompts. The default HTTP timeout is 420,000 milliseconds. After an interrupted queued request, check `await reviewer.getJob(reviewer.lastJobId!)` if a job ID was recorded.

Developer-key clients also expose `review`, `reviewBatch`, `importReview`, `getReview`, and revision-aware `Report.calibrate`. For Studio authoring, use `bootstrap`, `addArtifact`, `build`, `getBuild`, `approveBuild`, and `getScorecard`. The package includes TypeScript declarations for the methods and Studio records. Methods use camelCase. Returned Studio records retain the API’s field names.

```typescript
import { run } from "melitra";

const catalog = await run("list");
const answer = await run("ask", undefined, "Reviewer", {
  prompt: "Where would you start?",
  onEvent: event => console.error(event.event),
});
```

## Use with React

Install `melitra` with your project's package manager, such as `npm install melitra` or `pnpm add melitra`. Import the SDK in your Node.js backend, such as a Next.js Route Handler running in the Node.js runtime. Your React component calls that endpoint. Keep `MELITRA_API_KEY` on the server and authenticate callers before spending credits on their behalf.

## CLI coverage

Run `npx melitra` in a terminal to open the getting-started guide. Amplie guides you from sign-in through choosing a local checkout and reviewing its sources, then into multiplayer with Claude Code or Codex. After sign-in, `npx melitra` opens the main menu. Choose **1** or run `melitra get-started` to revisit the guide. The reviewing Multi joins automatically. Approve implementation with `y` to send the feedback to the chosen coding assistant. Each selected template can spend one caller credit per shared host turn.

Terminal replies show the recommendation first. At the reply prompt, type **w** or **h** and press Enter to expand or collapse Why or How. Press Enter on an empty prompt to continue.

Use `/participants`, `/invite NAME`, `/save`, and `/end` in a standalone chat. Reopen a saved conversation with `npx melitra session --resume ID`. The Python and Node clients share credentials, session history, project preferences, and named multiplayer groups. Run `npx melitra settings participation off` to disable automatic coding-host reviews.

The CLI also supports workspace discovery, creation, status, scorecards and share links, GitHub issue and pull-request context, explicit commit diffs, local files, credit-budgeted multiplayer questions, and feedback submission. Remaining Python workflows include guided build execution from source processing through evaluation, saved source snapshots, persistent user-wide coding-host connection management, and CLI updates. Run `npx melitra --help` for this package’s commands.

CLI diagnostics are on by default. Melitra API requests from the CLI include the CLI version; shared-grant invocations can also include signed-in caller attribution. Run `melitra settings diagnostics off` to omit both, or `melitra settings diagnostics on` to restore them. Python and TypeScript share this device-wide choice across projects and preference resets.

## Build, test, and pack

```sh
npm ci
npm test
npm pack
```

Install the resulting archive into a separate Node project with `npm install /path/to/melitra-1.0.1.tgz`. The archive includes compiled JavaScript, the CLI, and the SDK declarations. Publication to the public registry is a separate release action.

When inviting Claude Code or Codex, the npm client checks the user-wide hook
installed by the Python CLI. If the invitation reports an older registration,
update the Python CLI at the displayed path and run its `melitra connect claude`
or `melitra connect codex` command again, with the same template selection if
applicable. For Codex, review the updated hook in `/hooks`. Retry the invitation
once the hook is updated. Sessions without a Melitra hook need no setup.
