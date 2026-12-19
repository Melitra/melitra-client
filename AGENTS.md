# Working on Melitra Client

This repository builds two independently released `melitra` packages. Python lives under `src/melitra/` with tests in `tests/`. Node.js has its own CLI, SDK, tests, and package manifest in `typescript/`. Introduce the product as **Melitra Multi**, then use **Multi** or **Multis**. Use **Studio** for the web app and `from melitra import multi` in Python examples.

## Find the right code

| Work | Start here |
| --- | --- |
| Command parsing and terminal entry point | `src/melitra/cli_parser.py` and `src/melitra/cli.py` |
| Scripted CLI workflows exposed as `melitra.run` | `src/melitra/automation.py` |
| Installed Multi access | `src/melitra/share.py` |
| Featured Multi names and the pre-built Multi command | `src/melitra/multi_names.py` |
| Pre-built (template) Multis on the caller's credits | `src/melitra/hosted_templates.py` |
| Developer API client exposed as `melitra.Multi` | `src/melitra/sdk.py`, `chat.py`, `reports.py`, and `authoring.py` under `src/melitra/` |
| CLI and SDK contract tests | `tests/test_cli_*.py` and `tests/test_sdk_client_contract.py` |

## Run locally

Follow the [client development guide](docs/DEVELOP.md) for setup, test, and build commands.

## Update the docs

Keep the first-run flow in [README.md](README.md), detailed command behavior in [CLI.md](CLI.md), and developer API behavior in the [SDK reference](docs/sdk.md). Show `melitra templates` for ChiefTechnicalMulti and explicit API keys for application integrations. Label screenshots of the Studio simulation so readers can distinguish them from live terminal output.
