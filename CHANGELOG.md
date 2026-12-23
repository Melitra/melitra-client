# Changelog

All notable changes to the `melitra` package. Versions follow [semantic versioning](https://semver.org/).

## Python 1.4.1 and npm 1.1.1

**Changes**

- In WebDevMulti project reviews, choose a visual aesthetic, such as cyberpunk, and describe your audience. Both questions include examples and let you edit suggestions from your coding assistant.
- When sources exceed the review limit, both CLIs show the size and explain how to summarize or shorten the material before submitting.
- If Claude Code exits at the folder trust prompt, use `melitra project --resume ID` to reopen the saved feedback and continue without paying for another review.
- Both CLIs load project-review instructions from Melitra. The visual aesthetic and audience questions appear only for the built-in WebDevMulti.

**Contributions**

- @corteggiano reviewed and approved the changes to both CLIs.
- @tara-raj implemented the WebDevMulti questions, source-size guidance, and resumable coding-assistant handoff in both CLIs.

## Python 1.4.0 and npm 1.1.0

- Start a project review from your checkout in either the Python or TypeScript CLI. Choose a Multi, describe what you want reviewed, and select files yourself or ask Claude Code or Codex to suggest them.
- Check the sources before approving the paid review. After reading the feedback, choose whether to hand it to your coding assistant for implementation.
- Compare up to 10 pages before and after implementation with WebDevMulti. The portable HTML report shows desktop and mobile captures and highlights changed pixels.
- Keep reviews focused with source summaries and image-size checks before submission.
- Try the review flow offline with the included demo.

**Contributors**

- **@corteggiano** built the multi-page comparison viewer with desktop and mobile captures and changed-pixel highlighting.
- **@corteggiano** improved source discovery, carried the user’s review focus into the Multi’s prompt, added image-size checks, and made CLI tests consistent across terminals.
- **@tara-raj** built the guided project review and coding-assistant handoff for both CLIs and added the offline demo.

## Python 1.3.3 and npm 1.0.1

- Ask WebDevMulti to review a public website with `melitra templates WebDevMulti --website melitra.com "Review the homepage"`. Both CLIs also accept a website in the question. Thank you to @tara-raj for this change. [#22](https://github.com/Melitra/melitra-client/pull/22)
- Session guests can take their turn without a second reply from the user-wide hook. Thank you to @ermias19 for this change. [#19](https://github.com/Melitra/melitra-client/pull/19)
- The npm CLI checks installed hooks before sharing guest turns, including when an older Python hook is installed. Thank you to @tara-raj for this change. [#21](https://github.com/Melitra/melitra-client/pull/21)

## 1.3.2

- Server-side CLI diagnostics are enabled by default. Run `melitra settings diagnostics off` to opt out on this device.

## 1.3.1

- Returning users with a saved sign-in land on the main menu. The first-run guide shows a checklist, tracks credits, and accepts `/menu` at any prompt.
- Ask one Multi, invite several into a Melitra-hosted chat, or open Claude Code or Codex with multiple Multis selected by number.
- Amplie appears in the guide, session banner and loading animation. The Melitra chat prompt shows shortcuts and a status line with the project folder and remaining credits.

## 1.3.0

- Choose a pre-built Multi by its Studio description, then press Tab to edit its suggested prompt. Multiline pastes stay together until you send.
- Continue in Claude Code or Codex with ChiefTechnicalMulti, WebDevMulti, or both. Each selected Multi can review once per shared user turn. In Claude Code, open `/multi-replies` to expand Why and How.
- Invite published Multis and coding assistants into a Melitra-hosted chat with `/invite`. Report a problem from the chat with `/feedback` or from the shell with `melitra feedback`.

[CLI onboarding and multiplayer changes](https://github.com/Melitra/melitra-client/pull/12)

## 1.2.0

- Run `melitra` after a fresh install to sign in, choose a pre-built Multi, and ask your first question. After the answer, invite the same Multi into Claude Code or Codex. [#9](https://github.com/Melitra/melitra-client/pull/9)
- Include a GitHub issue or pull request link in your question to give the Multi context from the linked discussion. [#8](https://github.com/Melitra/melitra-client/pull/8)
- Project-level Multi selection and participation settings now carry over to linked Git worktrees, including project opt-outs. [#4](https://github.com/Melitra/melitra-client/pull/4)
- Python SDK callers can recover an accepted job by ID when polling or result retrieval fails, without submitting the work again. [#5](https://github.com/Melitra/melitra-client/pull/5)

### Contributors

Thank you to @ermias19 for preserving project preferences across worktrees, @Huzaifa9559 for improving SDK job recovery, and @tara-raj for GitHub link support, CLI onboarding, and contributions to job recovery.

## 1.1.0

Support for the Free plan.

- `melitra credits` shows a Free line with the 15-credit allowance, the end date, the days left and the upgrade link. The `credits` event and JSON result add `plan`, `expires_at_ms` and `upgrade_url`.
- When the Free credits run out (HTTP 429) or the 30-day window ends (HTTP 403), the CLI shows the server's Free message with the upgrade link instead of "Request limit reached." Other server text is still replaced by fixed messages. The shown text has control characters removed and is limited to 300 characters.
- When the server refuses a Free account with "Building a Multi needs Basic." (HTTP 403), for example when it asks a Multi other than the pre-built ones, the CLI shows that message with the upgrade link. On a `melitra build` command it shows the paid-plan message below.
- `--json` and `--events` errors include `upgrade_url` for Free limits.
- Every `melitra build` command stops a Free account before any upload or charge, with "Building a Multi needs a paid plan" and a pointer to `melitra templates`. It exits with code 3.
- `melitra list` notes that the pre-built Multis are what Free includes.

## 1.0.0

First release published to PyPI.
