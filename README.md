# <img src="images/melitra-client.png" alt="Melitra Client — CLI and Python SDK" width="100%">

A **Melitra Multi** brings a person’s judgment into a decision. Use Multis from your terminal, coding assistant, or Python app. Ask ChiefTechnicalMulti for an engineering review, or build a Multi from examples of decisions you’ve made.

**Contents** · [See a Multi](#see-a-multi) · [Quickstart](#quickstart) · [Use Python](#use-python) · [Build a Multi](#build-a-multi) · [Documentation](#documentation) · [Contributing](#contributing) · [License](#license)

## Use a hosted template

Sign in with `melitra login`, then run `melitra list` (or `melitra --list`) to see the published
templates available to your account. Ask one by name with
`melitra templates FounderMulti "Which idea should I test first?"`.
Each answer uses one of your own credits. Local installations also appear in the list.

## See a Multi

Should one thumbs-down change the instructions that every customer gets? In this Studio simulation of a coding agent, the agent proposes updating them immediately. Without a Multi, one rating would change every customer’s answer. The Multi joins the session and flags that risk as a coachable moment.

[![Studio simulation of a coding agent session. The agent plans to let each thumbs-down rewrite the live instructions, and a Multi flags that one rating would change every customer’s answer.](images/studio-simulation-multi.png)](https://melitra.com/studio/#see-multi)

[Play the example in Studio](https://melitra.com/studio/#see-multi)

## Quickstart

**1. Install the client.** Use Python 3.10 or later. On Windows, run these commands in WSL2.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install melitra
melitra
```

<details>
<summary>Install the Studio release from a wheel</summary>

Open **Use a Multi** in Studio and choose **CLI** on the ChiefTechnicalMulti card. The installation guide explains how to verify the signed release using your organization’s verifier and public keys. [Open Studio](https://melitra.com/studio/#use-multi) · [Installation guide](CLI.md#install-and-verify)

</details>

With a saved sign-in, `melitra` opens the main menu. Run `melitra menu` directly or type `/menu` at any guide prompt. Ask one Multi for a single reply. Choose Claude Code or Codex to work in that assistant while Multis advise it. Choose a Melitra session to host the conversation in Melitra and invite Multis or coding assistants with /invite. In the coding team picker, pick one assistant, then enter numbers such as 1,2,4 to select several Multis, or all to select every listed Multi. In a Melitra session, enter /invite ChiefTechnicalMulti, WebDevMulti to invite both together. The menu also offers credits and the guide. The guide lists each step and checks it off as you go. It shows account credits used and left after sign-in and refreshes the balance after your first answer.

**2. Choose a pre-built Multi.** Follow the browser sign-in, choose a Multi by number, then type a question or press Tab to fill in Studio’s suggested prompt. Edit it before pressing Enter to send, or leave the line empty to finish. After the answer, choose Claude Code or Codex to start a multiplayer session in your current folder.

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

The Melitra CLI and Python SDK are licensed under the [Apache License, Version 2.0](LICENSE).
