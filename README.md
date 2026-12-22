# <img src="images/melitra-client.png" alt="Melitra Client — CLI, Python and TypeScript SDKs" width="100%">

A **Melitra Multi** brings a person’s judgment into a decision. Use Multis from your terminal, coding assistant, or Python or Node.js app. Ask ChiefTechnicalMulti for an engineering review, or build a Multi from examples of decisions you’ve made.

**Contents** · [See a Multi](#see-a-multi) · [Quickstart](#quickstart) · [TypeScript and Node.js](#typescript-and-nodejs) · [Use Python](#use-python) · [Build a Multi](#build-a-multi) · [Documentation](#documentation) · [Contributing](#contributing) · [License](#license)

## Use a hosted template

Sign in with `melitra login`, then run `melitra list` (or `melitra --list`) to see the published
templates available to your account. Ask one by name with
`melitra templates FounderMulti "Which idea should I test first?"`.
Each answer uses one of your own credits. Local installations also appear in the list.

Try the guided project workflow with `melitra project . --preview-only` in a local checkout. ChiefTechnicalMulti and custom Multis ask five optional source questions. The fourth suggests architecture docs, decisions, and proposals. The fifth accepts a runbook, postmortem, incident review, or local commit SHA. A commit contributes its message and a preview of changed filenames.

## See a Multi

Should one thumbs-down change the instructions that every customer gets? In this Studio simulation of a coding agent, the agent proposes updating them immediately. Without a Multi, one rating would change every customer’s answer. The Multi joins the session and flags that risk as a coachable moment.

[![Studio simulation of a coding agent session. The agent plans to let each thumbs-down rewrite the live instructions, and a Multi flags that one rating would change every customer’s answer.](images/studio-simulation-multi.png)](https://melitra.com/studio/#see-multi)

[Play the example in Studio](https://melitra.com/studio/#see-multi)

## Quickstart

**1. Choose your client.** For Node.js 22.13 or later, follow the [TypeScript install instructions](typescript/README.md#install-and-ask-a-multi) and launch with `npx melitra`. For the Python CLI, run the installer from this checkout on macOS, Linux, or WSL2. It sets up uv, selects or downloads Python 3.10 or later, installs Melitra for your user, and opens Getting Started.

```sh
sh install.sh
```

To try your local CLI changes, run `sh install.sh --local`. It installs this checkout as an editable tool in a separate preview directory and prints the executable path.

<details>
<summary>Install the Studio release from a wheel</summary>

Open **Use a Multi** in Studio and choose **CLI** on the ChiefTechnicalMulti card. The installation guide explains how to verify the signed release using your organization’s verifier and public keys. [Open Studio](https://melitra.com/studio/#use-multi) · [Installation guide](CLI.md#install-and-verify)

</details>

With a saved sign-in, `melitra` opens the main menu. Run `melitra menu` directly or type `/menu` at any guide prompt. Ask one Multi for a single reply. Choose Claude Code or Codex to work in that assistant while Multis advise it. Choose a Melitra session to host the conversation in Melitra and invite Multis or coding assistants with /invite. In the coding team picker, pick one assistant, then enter numbers such as 1,2,4 to select several Multis, or all to select every listed Multi. In a Melitra session, enter /invite ChiefTechnicalMulti, WebDevMulti to invite both together. Run `melitra get-started` to select a local project, review it with a Multi, and hand its feedback to a coding assistant. Choose `a` to Ask without a project. The guide lists each step and checks it off as you go. It shows account credits used and left after sign-in.

In Getting Started, choose Claude Code or Codex to find project sources with your signed-in coding assistant. Enter the review question (or the expertise for a custom build) once. The assistant recommends up to five files with reasons. Press Enter to accept the checked files, toggle a number to remove or restore a suggestion, or paste or drop another checkout file. Discovery uses your assistant account. Melitra asks for approval before submitting sources for credits. Choose manual selection to use the category questions instead.

Getting Started uses an inline input frame for questions, project sources, and the implementation confirmation. Paste a paragraph as one answer and press Enter to submit. During a project review, Amplie flies above the Multi’s name and elapsed time. After approval, the CLI shows the coding assistant and checkout as it hands over the terminal.

In interactive terminal replies, type `w` for Why or `h` for How, then press Enter. An empty Enter continues. Check CLI attribution with `melitra settings` and turn it off across both clients with `melitra settings diagnostics off`.

**2. Bring a project.** Press Enter to use the displayed checkout or choose `p` for another folder. Pick ChiefTechnicalMulti or WebDevMulti and approve the sources for your review. After reading the feedback, you can send it to Claude Code or Codex for implementation. If you have no project, choose `a` to ask a standalone question.

To ask directly later, use the activated terminal. Each question uses one of your own credits.

```sh
melitra templates ChiefTechnicalMulti "I'm designing an agentic AI system for a customer support product. Right now everything is in one big monolith including the orchestrator, model calls, tool use, and evaluation all live in the same service. It works for our 50-user pilot but we're about to scale to 5,000 users. How should I think about breaking this apart?"
```

In Claude Code, type `! melitra templates ChiefTechnicalMulti "Question"` to see the answer in the session.

**3. Choose your coding team.** Add ChiefTechnicalMulti for architecture, WebDevMulti for a prototype, or both. Choosing the team opens Claude Code with a welcome and a suggested food-review task. Type `start` in Claude to try it, or ask your own question. For Codex, press Tab to fill in the task, edit it, then press Enter to launch. Your team stays in the conversation. Each selected Multi can review the assistant’s reply on every shared turn for one credit. Codex may ask you to trust the session hooks in `/hooks`.

To host the conversation in Melitra, run `melitra session` and use `/invite WebDevMulti`, `/invite claude`, or `/invite codex`. Check the roster with `/participants`.

**To connect a privately installed Multi instead**, in the project where you want advice, run the commands below. Connect asks permission to install a user-wide hook. Manual participation makes the hook wait for an invitation in this project.

```sh
melitra settings participation manual --project
melitra connect claude
claude
```

At the Claude Code prompt, try:

> Ask Melitra what we should test before letting a rating change the live instructions. Then look through this project and tell me where that test belongs.

The hook uses your selected installed Multi. The selected Multi receives your submitted prompt, including pasted text. Claude can inspect your project to apply the advice.

<details>
<summary>Preview a request inside Claude Code</summary>

At the Claude Code prompt, type the shell shortcut below. The CLI shows the exact question and response guidance locally, at zero credit cost.

```text
! melitra ask --preview-only "Should ratings change live instructions?"
```

![Melitra CLI output showing the local preview and the prompt the Multi would receive.](images/claude-code-preview.png)

</details>

<details>
<summary>Use Codex, select a Multi, or disconnect</summary>

- **Codex** — Run `melitra connect codex`, approve the hook in `/hooks`, and start a fresh session.
- **Multiple Multis** — Run `melitra settings multi ReleaseReview --project`. Use `melitra configs` to check the active Multi and participation mode.
- **Disconnect** — Run `melitra disconnect claude` or `melitra disconnect codex` to remove the corresponding hook.

[Participation and credits](CLI.md#participation-and-credits)

</details>

## Use Python

Ask an installed Multi from Python under the same local account. The request uses the access you saved with `melitra use access`.

```python
from melitra import multi

answer = multi("ReleaseReview").ask("What should we test before changing the live instructions?")
print(answer.text)
```

For an application with a developer API key, pass `api_key=` explicitly. To script CLI workflows such as building or importing shared access, use `melitra.run`. [SDK reference](docs/sdk.md) · [CLI scripting](CLI.md#scripts-and-callbacks)

## Build a Multi

Start with one decision you made. Give the builder a source that shows the evidence you weighed, answer its interview questions, and try the resulting Multi on a fresh case.

```sh
melitra build
```

The CLI saves your progress to Studio. Run the command again to resume. [Follow the onboarding walkthrough](docs/walkthrough.md#build-a-multi)

## Documentation

| Guide | What’s inside |
| --- | --- |
| [CLI walkthrough](docs/walkthrough.md) | Ask your first question, save a session, and build a Multi from a decision note. |
| [CLI reference](CLI.md) | Installation, assistant hooks, repository context, scripting, and updates. |
| [SDK reference](docs/sdk.md) | Authentication, conversation history, reviews, polling, and API errors. |
| [Developer portal](https://melitra.com/build/) | Hosted API documentation and integration examples. |

<details>
<summary>Develop and test this repository</summary>

Use the [client development guide](https://github.com/Melitra/melitra-client/blob/main/docs/DEVELOP.md) to set up a checkout, run the tests, and build the distributions.

</details>

## Contributing

Bug reports, examples, documentation fixes, and code contributions are welcome. The [contribution guide](https://github.com/Melitra/melitra-client/blob/main/CONTRIBUTING.md) covers local setup, tests, and submitting a pull request. See the [code of conduct](https://github.com/Melitra/melitra-client/blob/main/CODE_OF_CONDUCT.md) and [security reporting guide](https://github.com/Melitra/melitra-client/blob/main/SECURITY.md).

## License

The Melitra CLI, Python and TypeScript SDKs are licensed under the [Apache License, Version 2.0](LICENSE).

## TypeScript and Node.js

The [TypeScript package](typescript/README.md) provides a Node.js SDK and a CLI for hosted templates, shared Multis, and Studio workspaces. Its README covers tarball installation, SDK examples, and the commands available in this port.
