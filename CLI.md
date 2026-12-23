# Melitra CLI

For the Node.js CLI, see the [TypeScript command and installation guide](typescript/README.md). The Python CLI includes additional commands for source snapshots, persistent host connections, and updates.

Use this guide to install the Melitra CLI, consult a Multi in the terminal, or connect it to a coding agent. To see a command’s options and examples locally, run `melitra help ask` or `melitra help build`.

## Use a hosted template

Run `melitra get-started` to replay the full guide. With a saved sign-in, `melitra` opens the main menu. Run `melitra menu` directly or type `/menu` at any guide prompt. Ask one Multi for a single reply. Choose Claude Code or Codex to work in that assistant while Multis advise it. Choose a Melitra session to host the conversation in Melitra and invite Multis or coding assistants with /invite. In the coding team picker, pick one assistant, then enter numbers such as 1,2,4 to select several Multis, or all to select every listed Multi. In a Melitra session, enter /invite ChiefTechnicalMulti, WebDevMulti to invite both together. The menu also offers credits and the guide. Inside a Melitra chat, use `/ask` for a separate question, `/invite` to bring participants here, or `/open-assistant` to work in Claude Code or Codex with your Multis. Use `/login` to sign in or `/get-started` to revisit the guide. The guide lists each step and checks it off as you go. It shows account credits used and left after sign-in.

After `python -m pip install melitra`, run `melitra` in your terminal. After sign-in, press Enter to use the displayed checkout, choose `p` for another folder, or `a` to Ask without a project. Choose ChiefTechnicalMulti or WebDevMulti, select sources, and confirm the project review. When you receive feedback, choose Claude Code or Codex and answer `Proceed with implementation? [y/N]`. Approving opens the assistant in the checkout with the question and feedback. Before the assistant finishes each shared turn, each selected Multi reviews your message, the assistant’s visible reply, and recent shared conversation. Claude Code shows the recommendation and next steps with Why and How folded. Open the displayed `/multi-replies` command and press the key beside a section to expand or collapse it. Esc returns to chat. When the session plugin is unavailable, the terminal displays the full replies. In Codex, the hook returns the feedback as a status message when the turn ends and supplies it as context on the next shared prompt. Each call costs one credit. Say “keep this local” to skip a turn. In Codex, review the session hooks in `/hooks` if prompted. Browsing is free.

To sign in explicitly, use `melitra login` (or `melitra --login`). To list Multis later, run `melitra list` (or `melitra --list`) to see published templates and the custom Multi revisions you have built. Use the full displayed name, including the revision suffix, for example
`melitra templates "Genius Researcher · 7cb7168b" "What should I prioritize this week?"`. For a pre-built Multi, run
`melitra templates FounderMulti "Which idea should I test first?"`.
Each answer uses one of your own credits. Local installations also appear in the list.

## Free plan

A Free account gets 15 credits for 30 days from sign-up. Studio and the CLI share the same balance. Free covers the four pre-built Multis: ChiefTechnicalMulti, WebDevMulti, StayHumanMulti and FounderMulti. Run `melitra list`, then `melitra templates ChiefTechnicalMulti "What should we test first?"`. Each answer uses one credit.

`melitra credits` adds a Free line with the end date, the days left and the upgrade link:

    Credits  4 used · 11 left
    Free plan · 15 credits · ends 27 Dec 2026 (11 days left) · Upgrade: https://melitra.com/app?upgrade=basic

Building a Multi needs a paid plan. On a Free account, every `melitra build` command stops before any upload or charge, exits with code 3 and points to `melitra templates`. To upgrade, open [melitra.com/app?upgrade=basic](https://melitra.com/app?upgrade=basic).

When the Free allowance runs out, requests stop with the server's message and the upgrade link. Waiting does not help, so the CLI does not suggest a retry.

| Situation | Message |
| --- | --- |
| All 15 credits used (HTTP 429) | `Free credits exhausted. Upgrade to Basic for $25/month at https://melitra.com/app?upgrade=basic` |
| 30 days have passed (HTTP 403) | `Your 30-day Free window has ended. Upgrade to Basic at https://melitra.com/app?upgrade=basic` |
| A Free account asks a Multi other than the four pre-built ones (HTTP 403) | `Building a Multi needs Basic. Free includes the four pre-built Multis only. Upgrade: https://melitra.com/app?upgrade=basic` |

With `--json` or `--events` on `ask`, `list`, `build`, `credits` and `use`, the final error object on stderr carries the same message and an `upgrade_url` field.

## macOS

Open Terminal. Run `python3 --version` and check for Python 3.10 or later. If needed, install Python from [python.org](https://www.python.org/downloads/macos/). Save the CLI wheel in Downloads.

## Linux

Open a terminal and run `python3 --version`. Use Python 3.10 or later. On Ubuntu or Debian, if creating a virtual environment fails because ensurepip is unavailable, run `sudo apt update` and `sudo apt install python3-venv`. Save the wheel in Downloads.

## Windows with WSL2

Open PowerShell as Administrator and run `wsl --install -d Ubuntu`. Restart if prompted. Run `wsl -l -v` and check that Ubuntu shows version 2. If it shows version 1, run `wsl --set-version Ubuntu 2`. Open Ubuntu and finish creating your Linux account. See [Microsoft’s WSL installation guide](https://learn.microsoft.com/en-us/windows/wsl/install) for prerequisites.

In Ubuntu, run `mkdir -p ~/Downloads`. In Windows File Explorer, enter `\\wsl.localhost\Ubuntu\home`, open your Linux user folder, and copy the downloaded wheel into its Downloads folder. Run all remaining commands in Ubuntu. Install python3-venv as described under Linux if needed.

## Install and verify

Obtain the Melitra release verifier, trusted public keys and minimum version from your organization’s independently authenticated software distribution channel. Your administrator installs the verifier at `/etc/melitra/release_verify.py` and the policy at `/etc/melitra/release-keys/`. The verifier uses the system OpenSSL binary. Save the release manifest beside the wheel, then verify and install in your macOS, Linux or Ubuntu WSL2 terminal.

    python3 -m venv ~/.melitra-env
    source ~/.melitra-env/bin/activate
    curl -fsS https://melitra.com/assets/melitra-cli.json -o "$HOME/Downloads/melitra-cli.json"
    python /etc/melitra/release_verify.py "$HOME/Downloads/melitra-cli.json" "$HOME/Downloads/melitra-0.11.0-py3-none-any.whl" --install
    melitra --version
    melitra list

In a new terminal, run `source ~/.melitra-env/bin/activate` again. If browser sign-in prints a link, open it on the same computer. When you see “You’re signed in,” close the tab with ⌘W on Mac or Ctrl+W on Windows or Linux, then return to the terminal.

## Send feedback or logs

After signing in, run `melitra feedback` to type or paste a report. Press Ctrl+D on a new line to send or Ctrl+C to cancel. In a Melitra-hosted chat, enter `/feedback`, paste your report, then press Enter to send or leave it empty to return to chat. You can also send a saved log with `melitra --submit-feedback --log error.log` or pipe a log excerpt to `melitra --submit-feedback`. Review the text for secrets before sending. Support receives the text you supply and your CLI version. Each report can include up to 20,000 characters.

## Start with ChiefTechnicalMulti

ChiefTechnicalMulti is a pre-built Multi. Run `melitra login` once, then `melitra templates` to list the pre-built Multis and `melitra templates ChiefTechnicalMulti "What should we test first?"` for an answer. No plugin or access token is needed. Each question uses your own Melitra credits.

### Ask from inside Claude Code

With the CLI installed as above, type this at the Claude Code prompt.

    ! ~/.melitra-env/bin/melitra templates ChiefTechnicalMulti "What would you cut from this plan?"

The answer prints in the same Claude Code session. Run `melitra login` first if you have not signed in. For multiplayer participation after your first answer, run `melitra connect claude --template ChiefTechnicalMulti` or `melitra connect codex --template ChiefTechnicalMulti`. Confirm the installation and trust the hook in Codex. Start or resume the host and use `@Melitra` followed by your question. The selected pre-built Multi receives the invited prompt and contributes advice using one of your credits. To connect a privately installed Multi, see [Use Melitra inside Claude Code](#use-melitra-inside-claude-code).

## Updates

Run `melitra update --check` to check the latest stable Studio release or `melitra update --install` to install a newer wheel in the current Python environment. The updater checks the independent release signature and minimum version, then passes the signed wheel digest to pip or to uv for a uv tool installation. It uses the existing dependencies. The release manifest and matching wheel must be deployed under melitra.com/assets for these commands to work.

In Getting Started, choose Claude Code or Codex to find project sources with your signed-in coding assistant. Enter the review question (or the expertise for a custom build) once. The assistant recommends up to five files with reasons. Press Enter to accept the checked files, toggle a number to remove or restore a suggestion, or paste or drop another checkout file. Discovery uses your assistant account. Melitra asks for approval before submitting sources for credits. Choose manual selection to use the category questions instead.

For WebDevMulti, name the screen or component in your question. Claude Code or Codex follows its imports and asset references to suggest the design guide or code governing that screen, the icons or images it uses, and any saved UX/UI designer conversation explaining the choices. Each suggestion includes its category and why it belongs. You can proceed with whichever categories exist in the checkout.

Use `melitra update --enable` for a daily update prompt when opening the menu or Getting Started. Enter continues with the current version. Answer y to install and reopen the menu or guide. Disable them with `melitra update --disable`. Update requests contain no conversation, source material or access tokens.

## Use Melitra inside Claude Code

On macOS or Linux, choose one setup command. Substitute `codex` for `claude` to install in Codex.

- Shared ZIP — `melitra connect claude --plugin ReleaseReview.zip`
- Private access — `melitra connect claude --token --name ReleaseReview`, then paste the token at the hidden prompt
- Already installed — `melitra connect claude`

Importing access during setup selects that Multi globally. Project preferences take precedence. Keep the Python environment installed. The host uses its absolute executable path. Run `man melitra` in the activated environment for the manual.

In any project, start your usual session with:

```sh
claude
```

Ask Claude Code a question such as “Should we split this PR?” Melitra checks for relevant work locally and passes the selected Multi’s advice to Claude in that conversation. You can also type “Ask Melitra to review this plan.” The startup hook reports the active Multi and participation mode locally. A qualifying response adds context tokens to Claude's conversation and uses Multi creator credits.

For Codex, run `melitra connect codex` once and approve the hook in `/hooks`.

Choose a preferred Multi if you have several. A single installed Multi is selected automatically. A missing preferred Multi or ambiguous selection skips the call. A saved selection also applies to standalone chat and can be overridden with `melitra session --multi NAME` or `melitra ask --multi NAME`.

Connect explains prompt sharing and asks for confirmation. It installs a user-wide `UserPromptSubmit` hook in [Codex hooks.json](https://learn.chatgpt.com/docs/hooks) or [Claude Code settings.json](https://code.claude.com/docs/en/hooks). Review and trust the new hook in Codex under `/hooks` or Settings > Hooks. Check `/hooks` in Claude Code. Start a fresh session after changes. Run `melitra disconnect codex` or `melitra disconnect claude` to remove the corresponding hook.

### Claude Code plan mode

Run `claude --permission-mode plan` and describe the decision you are considering. The hook receives the submitted prompt and permission mode. The Multi can suggest tradeoffs, risks or questions. Claude retains control of planning and approval. Paste the draft excerpt into “Ask Melitra to review this plan…” for feedback on the draft itself. The integration does not automatically read the plan or approve it.

Multi requests include a suggested reply length based on your latest question. Explicit length and format requests take priority. When the suggestion would exceed the request limit, the CLI sends the full original request without the suggestion.

### Participation and credits

In Claude Code, run `! melitra configs` to see the active Multi, credit cost, and project settings. In a standalone `melitra session` chat, type `/configs` for sharing details and session commands. Both lookups run locally and cost zero credits.

```sh
melitra settings participation always
melitra settings participation manual --project
melitra settings multi ReleaseReview --project
melitra settings participation off --project
melitra settings reset --project
```

- **always** is the default after connection. A local English keyword filter checks every submitted prompt for review, planning, implementation, design and decision requests. It skips routine exchanges, commands, common credential patterns and phrases such as “skip Melitra”. These heuristics can miss sensitive text or misclassify a request.
- **manual** waits for “Ask Melitra”, `@Melitra` or the selected Multi's name with “ask” or “@”.
- **off** disables hook participation. Direct terminal questions remain available.

Project settings apply at the nearest Git root or the current folder outside Git. Preferences live under `~/.melitra/settings`. Project values override global values individually. Reset clears both preferences at the selected scope.

A qualifying prompt, including pasted text, goes to the selected hosted Multi with the host name, reported permission mode and advisory instructions. Claude Code can submit scheduled tasks and cross-session messages through this event too. The hook reads no transcript or project file contents. It gives the host the Multi's advice as context. The host controls its response, file access, commands and edits. In plan mode the hook requests planning feedback only.

Local skips cost zero credits. A hosted request costs the creator one trial credit or two registry credits. A timeout can still incur a charge. The hook skips automatic retries and lets the host continue on errors. For hosts providing turn IDs, it stores hashed turn identifiers and timestamps for duplicate prevention over 24 hours. Events without turn IDs are evaluated independently.

### Review project context

In a connected chat, type `@Melitra --project review the staged checkout changes`. This asks the host to gather a minimal excerpt with its permitted read tools, show the proposed question and excerpt, and request confirmation before running the one-shot CLI. This handoff relies on the host following the instruction and having permission to run Melitra. The hook itself makes no hosted call for this request. You can also inspect your changes locally and pipe selected context to the CLI.

## Start a session

A Multi is an AI agent shaped by a person's expertise and judgment. Use it alongside your coding agent or chat directly in the terminal. For example, ask your coding agent to summarize the tradeoffs in its plan, then paste that summary into a session.

Install a shared ZIP with `melitra use access --plugin ReleaseReview.zip`. If you received a private token instead, run `melitra use access --name ReleaseReview` and paste it at the hidden prompt. Older installs without a display name appear by ID. Repeat the access command with the same token and `--name` to add a name.

```sh
melitra list
melitra session
melitra ask "What should I prioritize?"
melitra ask --multi ReleaseReview "What would you cut?"
melitra examples pilot | melitra ask
git diff --staged | melitra ask --stdin "Review this change"
```

With one installed Multi, selection is automatic. With several, choose from the terminal picker or pass a name or ID with `--multi`. Use an ID for duplicate names in scripts.

With an installed Multi and no saved Studio sign-in, running `melitra` in a terminal starts a fresh session. You can also run `melitra session`. Use `melitra ask "Question"` for a single reply. In terminals with bracketed paste, you can paste several lines into one question, edit them, then press Enter to send. This also works in the first-run question editor. Each follow-up sends the earlier turns in this session to the hosted Multi. History stays in memory until you type `/save`. Use `/clear` to omit previous turns from future requests or `/end` to end the session. If the conversation exceeds 12,000 characters including turn formatting, start fresh or shorten your message.

A quoted question or piped input gets one answer. Use `--stdin` to include piped context alongside a quoted question. Review diffs before sharing them. Standalone chat runs on request and sends the input you supply. It does not scan your folder, edit files or monitor other chats. Each request costs the creator one credit for trial access or two for registry access.

Use `melitra list --json` for names and IDs, `melitra ask --json "Question"` for one JSON reply, or `--events` for progress on stderr. Run `melitra help ask` for examples and `melitra build` to create your own Multi.

### Review a public website

```sh
melitra templates WebDevMulti --website example.org/pricing "Is the upgrade clear on mobile?"
melitra ask --website example.org "What should I change first?" --preview-only
```

The optional flag selects one page explicitly. The hosted service opens it in a signed-out browser and uses a screenshot and page excerpt for the review. You can also paste a domain into WebDevMulti or name a URL in a review question. Preview shows what the CLI would send and costs zero credits.

### Attach a change or project files

```sh
melitra ask --pr https://github.com/owner/repo/pull/42 --file AGENTS.md "Review against our guidelines" --preview-only
melitra ask --commit https://github.com/owner/repo/commit/abcdef1 "What changed?"
melitra ask --diff --file AGENTS.md --file README.md "What did we miss?"
```

Use `melitra ask "Review this design" --file design.png` to send PNG, WebP, PDF, DOC or DOCX files. Repeat `--file` for each selection, up to five binary attachments totaling 4 MiB. Each PNG or WebP image can be at most 3.75 MB. The same file option works with a hosted template, for example `melitra templates ChiefTechnicalMulti "Review this design" --file design.png`. With `ask --preview-only`, the preview shows the name, format and size. SVG, source code, Markdown and plain text are read as UTF-8. To review a public web page or a public GitHub file, include its HTTPS link in the question, for example `melitra ask "Review https://example.org/pricing"`.

Use one change and any number of explicit UTF-8 files within the 12,000-character request limit. The local diff covers staged and unstaged tracked changes. A GitHub URL fetches the patch using the local credentials described below, including for authorized private repositories. GitHub credentials stay local to the GitHub request. The hosted Multi receives the assembled question and material when you send it.

Preview prints the assembled prompt without calling a Multi. Remove `--preview-only` to send. The command rereads the sources, so a PR or working tree can change between calls. Use a full commit SHA for a fixed revision.

### Invite participants to a Melitra session

Start with `melitra session --multi ReleaseReview`. Type these commands at the session prompt.

| Action | Command |
| --- | --- |
| Invite a coding assistant | `/invite claude` or `/invite codex` |
| Invite a published template | `/invite WebDevMulti` |
| Invite another installed Multi | `/invite ReleaseReview` |
| See participants and per-question costs | `/participants` |
| Remove a Multi | `/remove ReleaseReview` |
| End session | `/end` |

You can also start with `melitra session` and invite your first participant. Each participant receives the next question and shared history. Coding assistants join as conversational guests through their locally installed CLIs and receive the other participants’ replies on the current turn. Installed Multis use creator credits, published templates use one of your credits per call, and coding assistants use their provider accounts. Use `/remove NAME` to stop sending new messages to a participant.

### Save and resume a session

Type `/save` to save or update a snapshot, or `/save-as` to create a separate copy. Saved turns are plaintext in `~/.melitra/history.sqlite3` with owner-only file access on POSIX. Clearing or leaving a session keeps saved copies. Resume starts with the first active Multi at save time. If you remove that Multi, your next save creates a new copy. Your next question sends the saved turns with it.

```sh
melitra history list
melitra history show ID
melitra session --resume ID
melitra history delete ID
```

## Use the same evidence for Ask and Builder

```sh
melitra sources preview --pr https://github.com/owner/repo/pull/42 --file AGENTS.md --author me
melitra sources preview --project . --include AGENTS.md --include docs/decisions
melitra sources preview --project . --history --author me --limit 5
melitra sources preview --repo owner/repo --ref main --author me --limit 5 --discover-only
melitra sources preview --repo owner/repo --path AGENTS.md --path frontend --since 2026-01-01
```

A project with no other selection opens a document picker in a terminal. Use repeated `--include` paths for scripts. Local history uses Git user.email for `me`. GitHub.com uses the authenticated GitHub login. Repository discovery lists candidates before loading their patches. Choose a PR or commit URL from that list and preview it explicitly. A repository file is pinned at its revision. A directory selects commit history under that path. PRs include review and discussion text, commit messages, and the patch. The author filter limits review and discussion contributions while retaining change context.

Preview fetches GitHub data when requested and writes local plaintext under `~/.melitra/snapshots`. Review the text and attribution before sharing. Likely credentials can be missed. Snapshots expire after seven days and are removed on access or listing. Use `melitra sources delete ID` for immediate local removal. Local deletion does not remove material already saved in a hosted workspace.

```sh
melitra sources list
melitra sources show ID
melitra sources select ID --keep 1 --lines 2:12-28
melitra ask --snapshot ID "Which concerns remain?" --preview-only
melitra build sources ReleaseReview --snapshot ID
melitra sources sync ID --once
melitra sources sync ID --interval 300
```

Replace ID with the identifier from a preview or selection. Selection creates a new ID. Ask and Builder read pinned content. Sync watches the original selection in the foreground and stages changes under a new ID for local review. Stop with Ctrl-C. Sync never uploads changes.

Builder splits large sources into passages of up to 64,000 bytes and supports ten passages including prior sources. Each new passage costs one processing credit. Use `--json --max-credits N` for a scripted import into an existing workspace. Verify the proposed judgments, source lines and open questions before confirming the interview. Citation checking verifies a matching excerpt. The creator decides whether the inference and attribution are accurate.

Test a separate snapshot with `melitra build vibe ReleaseReview --snapshot ID --prompt "Would you ship?" --json --max-credits 1`. This checks for matching imported revisions and reports possible copied identifiers or text in `possible_disclosures`. Inspect the answer before sharing. This is a heuristic check.

## Vibe check a GitHub change

In `melitra build vibe ReleaseReview`, paste a question with one GitHub pull request or commit URL. Review the patch in your editor, then confirm the one-credit request. The CLI reads GitHub.com credentials from GH_TOKEN, GITHUB_TOKEN or a signed-in gh CLI. Public changes also work anonymously.

```sh
melitra build vibe ReleaseReview --pr https://github.com/owner/repo/pull/42 \
  --prompt "Would you ship this?" --preview-only --json
melitra build vibe ReleaseReview --pr https://github.com/owner/repo/pull/42 \
  --prompt "Would you ship this?" --max-credits 1 --events
```

Replace the sample URL with your own. Use `--commit URL` for a commit. Preview returns the full prompt locally and the paid call fetches the current diff again. For an immutable revision use a full commit SHA. The hosted Multi receives the patch. Vibe check history saves the question, link and answer. GitHub errors stop before invocation. If the patch exceeds the input allowance, paste a smaller excerpt without the URL.

## Try the examples

Run `melitra examples` to see the available templates. Save either example to edit it locally.

```sh
melitra examples interactive > interactive.sh
sh interactive.sh
```

Choose **Build** to teach your own ReleaseReview from a sample decision note. Choose **Ask ChiefTechnicalMulti** to review a pilot scenario, sign in with your Melitra account and confirm the request. It uses one of your own credits.

### Ask ChiefTechnicalMulti from a script

Four of six developers created a key and stopped. Three asked where to paste it. With a day until the pilot, should the team build a wizard? Preview the question with `melitra examples pilot`. Run these commands in the same shell.

```sh
set -eu
melitra examples pilot > pilot.txt
melitra login
melitra templates ChiefTechnicalMulti - < pilot.txt
```

Edit `pilot.txt` to try your own decision. Each run uses one of your own credits. A follow-up can include new evidence, such as “All six developers found the example, but four received a 401. How would that change your plan?”

## Build

Build needs a paid plan. See [Free plan](#free-plan). The first build opens your browser for Melitra sign-in. Choose Melitra compute. Future builds reuse your session and reopen browser sign-in when it expires. Use melitra logout to revoke this Studio sign-in and clear the saved session. If Melitra is unreachable, logout clears this device and reports that server revocation is unconfirmed. Use melitra login to sign in again. Shared use authenticates directly with the creator’s token. Select a workspace by name or create one. Run melitra build again to resume. The CLI saves progress to Studio. To work one step at a time, run the following commands.

    melitra build sources ReleaseReview principles.pdf examples.pdf notes.md
    melitra build interview ReleaseReview
    melitra build vibe ReleaseReview
    melitra build evals ReleaseReview
    melitra build scorecard ReleaseReview
    melitra build install-share ReleaseReview

Add up to ten Build sources. Both CLI packages accept text-based PDFs up to 25 MB and UTF-8 files, with up to 64 KB of extracted text per file. For scanned PDFs, run OCR before importing them as Build sources. The Node CLI queues each source for processing and takes an explicit budget, for example `melitra build sources ReleaseReview first.pdf second.pdf --max-credits 2`. Enter :text at the source prompt to write or paste text directly in your editor. Reopen saved text with melitra build sources ReleaseReview, or enter `/panel` and press 2 in the interview. Select the source and press e to edit the original text. Save and exit the editor, then press s to save the revision. The CLI preserves the earlier artifact, asks before processing updated passages, and returns to interview review. Terminal edits support up to 64 KB and must fit a single extraction passage. Each file must fit a single extraction passage. Use Studio for longer Build sources and repository links. The CLI uploads the selected text to your workspace. The Python build interview shows one numbered question at a time. Use `/answers` to edit a confirmed answer and resume, `/back` for the previous answer, `/edit` for a multiline edit, or `/cancel` to discard this pass. Enter `/panel` in a color terminal for the full review panel. There, Tab cycles between Answers, Sources and Results. Use j/k or arrows to select, Page Up/Down to scroll, e to edit in $VISUAL, $EDITOR or vi, s to save to Studio and q to discard drafts. In vi, use :wq to return. Run melitra build interview ReleaseReview again after submission to revise. Changed answers archive the previous results after confirmation. Rebuilding and rerunning evals use credits. Plain terminals use line prompts. Unsupported answers start blank.

At the scorecard, select a case with the arrow keys or j/k, press Enter to expand or collapse its explanation, then q to continue. Redirected output includes every explanation.

Use melitra credits for the live balance. Each passage costs one credit, synthesis up to one, each vibe check one, drafting five cases one, and each comparison up to three. The CLI checks the balance before hosted calls and saves each completed comparison step. Studio reserves 20 credits for evaluations. Check Studio after an interrupted request before retrying. A qualifying win against Claude can earn five extra credits once per account, subject to the account cap. The terminal shows the award on a matching Melitra receipt. Set NO_COLOR=1 to disable animation.

## Install & Share

Use the Studio link to set the lifetime request limit and download your evaluated trial Multi. Each shared trial request uses one creator credit. All distributed copies share the limit. Anyone with the ZIP or token can invoke the Multi. Revoke the copies in Studio to stop access. The score-only summary can be shared publicly.

    melitra use access --plugin ReleaseReview.zip
    melitra use
    melitra use list
    melitra use request SHARED_ID "Review this decision"

Choose the export option in Install & Share to create a private multi.token from the downloaded ZIP. Distribute the same file privately to your intended users. Recipients run melitra use access < multi.token or paste its contents into the hidden prompt of melitra use access. Keep this file out of version control.

Alternatively run melitra use access SHARED_ID and enter the creator's token at the hidden prompt. Published registry Multi tokens also work and use the registry chat rate of two creator credits. Use a dash for stdin prompts and --json for machine-readable replies. Credentials are stored under ~/.melitra in owner-only files on POSIX systems. Use melitra use forget SHARED_ID to remove a local copy. This leaves other recipients’ grants active. Older installations with broad permissions must first restrict ~/.melitra and its access directory to mode 700 and their credential files to mode 600.

## Scripts and callbacks

Run `melitra login` once in a terminal for creator operations. Script mode never opens a browser or asks a question. Use Melitra compute for hosted builds. A teammate only needs the private token file from Install & Share.

```sh
set -eu
melitra use access --json < multi.token > access.json
multi_id=$(jq -r .id access.json)
printf '%s\n' 'Four of six developers stopped after creating a key. Should we build a wizard before Friday?' |
  melitra use request "$multi_id" - --events > result.json 2> events.jsonl
jq -r .response result.json
```

Use `--json` for one result on stdout. Add or substitute `--events` for flushed JSON lines on stderr. Watch the event field for started, stage, saved, credits, request_started, request_completed, case_completed and completed. A case includes completed, total, case_id and winner. On failure, read the final error object on stderr. Exit codes are 0 for success, 1 for execution errors, 2 for argument parsing (plain usage text), 3 for input or authentication required and 130 for interruption. Keep results and tokens private.

```sh
melitra build create ReleaseReview --json
melitra build sources ReleaseReview notes.md reviews.txt --max-credits 2 --json > draft.json
jq .answers draft.json > answers.json
# Review and edit the suggested answers before continuing.
melitra build interview ReleaseReview --answers answers.json --max-credits 1 --json
melitra build vibe ReleaseReview --prompt 'Four of six developers stopped after creating a key. Should we build a wizard before Friday?' --max-credits 1 --json
melitra build evals ReleaseReview --max-credits 1 --json > cases.json
# Review cases.json before running the comparisons.
melitra build evals ReleaseReview --max-credits 15 --events > score.json 2> progress.jsonl
melitra build status ReleaseReview --json
# Set the request limit and export the plugin ZIP in Studio first.
melitra build install-share ReleaseReview --plugin ReleaseReview.zip --export multi.token --json
```

The build budget defaults to zero per invocation. Shared requests use the creator’s credits and token limit. Check the saved state before retrying a paid step. Build status reports awaiting_sources, awaiting_answers, ready_for_vibe, ready_to_draft, ready_to_evaluate or scorecard_ready.

```python
from melitra import run

def progress(event):
    if event["event"] == "case_completed":
        print(event["completed"], "/", event["total"])

status = run("build", "status", "ReleaseReview")
if status["state"] == "ready_to_evaluate":
    result = run("build", "evals", "ReleaseReview", max_credits=15, on_event=progress)
```

Callbacks run synchronously. Keep them short and handle logging errors inside the callback. The Python API returns a dictionary and raises exceptions on failure.

In a template question, an interactive session, or a positional `ask` prompt,
paste GitHub issue and pull request links directly (plain text or Markdown).
The CLI sends the issue text and available PR patches to the selected Multi.
Private repositories use your existing GitHub CLI login or GitHub token.
Use `melitra ask --preview-only "QUESTION"` to inspect the assembled context.

The [npm client guide](typescript/README.md#cli-coverage) lists the commands available through `npx melitra`.

In an interactive Python or Node terminal, Multi replies render Markdown headings, bold text, and blockquotes. Type **w** or **h** and press Enter to expand or collapse a Why or How section. Press Enter on an empty prompt to continue. Piped output retains the original reply text.

## CLI diagnostics

By default, the CLI identifies its version on requests to the Melitra API so support can diagnose failures in server logs. For shared Multi calls, a saved sign-in can also identify the caller. Diagnostics run silently and add no prompts, answers, or files to the diagnostic data.

Run `melitra settings diagnostics off` to disable this optional attribution across projects on this device. Use `melitra settings` to check the setting and `melitra settings diagnostics on` to enable it again. The service still records operational details such as request ID, action, status, and duration, and processes credentials needed to authorize and bill requests.

## Bring a project to a Multi

Run `melitra project .` from a checkout, or choose **Use Multi with my project** from the main menu. Use `melitra project . --preview-only` to try the picker locally. Both CLI packages use the same wizard. The Python package uses Node.js for this command. The wizard uses the current checkout, including when started in a subdirectory. You can also pass a local checkout path. It suggests sources from tracked filenames.

To get a checkout from GitHub, open the repository, choose **Code**, and copy its clone URL. Substitute that URL in the first command below.

```sh
git clone https://github.com/OWNER/REPO.git my-project
cd my-project
melitra project --preview-only
```

Both CLIs preload the project guide from Melitra before a review. The checkout stays local during this fetch. Only the built-in WebDevMulti asks what look and feel you want (for example, neon cyberpunk or warm and handmade) and who the project is for. Each question includes an example. When Claude Code or Codex finds evidence in a selected file, the CLI shows the filename and suggests an answer you can edit, accept, or skip with `-`. Confirmed answers go to the reviewing Multi and the implementation assistant.

A completed project review prints `melitra project --resume ID`. Run it from any folder on the same device to reopen the feedback and choose an assistant without paying for another project review. Feedback is saved locally in `~/.melitra/project-reviews/ID.json`. You can delete that file when you no longer need the shortcut. Resuming still asks before implementation, and shared Multi turns use the usual credits. At Claude Code’s workspace trust prompt, Enter confirms the highlighted option, which may be **No, exit**.

ChiefTechnicalMulti and custom Multis ask for a project overview, development guide, agent instructions, and architecture docs. Every project review first asks what to review: a page, component, file or folder. A name is fine. The wizard then offers to find sources with Claude Code or Codex, defaulting to whichever is installed. The assistant starts from what you named, follows what it imports, and suggests up to eight files. File paths you enter are sent as given. For WebDevMulti, a link to your running app, such as `http://localhost:3000/pricing`, adds a source listing the rendered page's text, links and their targets, buttons, images and fields in reading order, and becomes the default for the before-and-after comparison. Public links belong in the design system step. WebDevMulti then asks for a design system, visual assets, and optional design decisions: notes such as a designer's Slack thread or handoff that explain why the design looks the way it does. Choose by number or path. Enter accepts the suggested file when a match is available. Type `s` to skip it, or choose another path. Choosing a number, pasting a path or dropping a file and pressing Enter advances directly to the next source. You can enter an absolute path for a separate file, such as an exported design document. The summary shows which sources go into a one-question review or a custom Build and asks before submission. For a project review, the wizard fits the question and source text into 12,000 characters. Like Studio's question box, the review question takes up to 2,000 characters, so put details in the sources. When the text sources are too long to send whole, the wizard offers to have Claude Code or Codex summarize the checkout files. The summary is up to 8,000 characters, and it covers the page's sections in order, visible text, links, layout and responsive rules, with file paths and line numbers. It replaces those files in the review. Enter accepts. Type `n`, or set `MELITRA_SUMMARIZE=0`, to send shortened files instead. If a file needs an excerpt, the wizard lists the shortened files and how many leading characters each sends before you confirm.

Interactive feedback shows the individual notes first, then any questions for you, and Next steps last. Use each numbered disclosure to expand or collapse Why and How. The reviewer remains in the session when you invite Claude Code or Codex. WebDevMulti can review selected files directly from your local checkout. After approving implementation, Melitra names the current branch and its number of uncommitted files, and offers to move the changes to a new `multi/` branch. Uncommitted files move with it. It then asks whether the assistant may share short code excerpts with the Multi when the Multi asks for them. The Multi sees only the last 2,500 characters of each assistant reply. The assistant is told to say first when the feedback has nothing to implement, to check names the feedback proposes against the project, and to skip the comparison when nothing visible changed. Melitra then looks for a local web server running from the checkout. If it finds several, choose one by number. If it cannot find one, start the app and press Enter to retry, or supply its URL. Enter the pages to compare, separated by commas, such as `pricing, /menu/today`, or press Enter for the home page. You can compare up to 10 pages. Melitra captures the full length of each page at desktop (1440 px) and mobile (390 px) widths. It scrolls each page first so images that load on scroll appear. Pages longer than 12,000 px, or 8,191 px at mobile width, are cut off. Keep the app running. The assistant receives the local capture command and the report path. After implementation, it generates a standalone HTML comparison in a temporary folder outside the checkout. The report opens in your browser right away, and the first line of the assistant's reply links it. When the assistant exits, Melitra shows the link again under "◆ BEFORE-AND-AFTER COMPARISON" without opening a second tab. Open the file or drag it into a browser.

The report includes only pages that changed. The report shows one capture at full size. Press Space or click the image to flip between Previous version and With Multi at the same scroll position. Choose a page from the list or press ← and → to move between pages. Press D or M to switch between desktop and mobile. Choose Changes or press C to mark the pixels that changed in pink. The Changes view is skipped when the two captures differ in height or when more than a third of the page changed, because the marks would be unreliable.

To keep unchanged pages identical, the capture stops animations, holds the page clock at a fixed time, and repeats the same random numbers. If a page waits on the clock and never finishes loading, set `MELITRA_COMPARE_FREEZE=0`. Set `MELITRA_COMPARE_DIFF=0` to leave the Changes view out of the report. Captures use a new signed-out browser. When a page shows a sign-in form, Melitra says so. To capture signed-in pages, set `MELITRA_COMPARE_COOKIE` to the page's cookie header, for example `session=abc123`, before running `melitra`. The cookie is sent only to the compared pages and is not saved. If the report is still missing when the assistant exits successfully, Melitra generates and opens it. Enter `s` at the URL prompt to skip screenshots. The coding assistant receives the complete feedback after you confirm implementation.

After saving a new custom Multi’s sources, the Python wizard can resume its existing Build workflow for the interview, preview, evaluations, and install/share steps. You can also resume later with `melitra build resume NAME`. The npm client supports source submission. Continue its build in Studio or with the Python CLI.
